"""HTTP API used by the dashboard."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import secrets
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text

from ..app_state import Services, open_services
from ..db import Evidence, Incident, Run
from ..incidents import LimitReached, create_incident, digest
from ..scenarios import BY_ID, SCENARIOS
from ..settings import Settings, get_settings
from ..watch.check import check_app, public_status
from ..watch.sources import Target

log = logging.getLogger(__name__)
WATCH_CACHE_SECONDS = 600


class StartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str = Field(max_length=40)
    engine: Literal["llm", "rules"] = "rules"
    strategy: Literal["smart", "multi", "single", "oneshot"] = "multi"
    compact: bool = True
    rag: bool = True


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: Literal["approved", "rejected"]
    note: str = Field(default="", max_length=500)


class WatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hours: int = Field(default=24, ge=1, le=168)


def get_services(request: Request) -> Services:
    return request.app.state.services


Deps = Annotated[Services, Depends(get_services)]
Token = Annotated[str | None, Header(alias="X-Incident-Token", max_length=200)]


def is_operator(services: Services, token: str | None) -> bool:
    expected = services.settings.operator_token
    return bool(
        token
        and expected
        and expected.get_secret_value()
        and secrets.compare_digest(token.encode(), expected.get_secret_value().encode())
    )


def can_control(services: Services, incident: Incident, token: str | None) -> bool:
    return bool(token) and (secrets.compare_digest(digest(token), incident.token_hash) or is_operator(services, token))


async def load(services: Services, incident_id: str) -> tuple[Incident, Run]:
    async with services.database.session() as session:
        row = (await session.execute(select(Incident, Run).join(Run).where(Incident.id == incident_id))).one_or_none()
    if row is None:
        raise HTTPException(404, "Incident not found")
    return row[0], row[1]


async def readable(services: Services, incident_id: str, token: str | None) -> tuple[Incident, Run]:
    """Finished runs are public. A run in progress is visible only to the person who started it."""
    incident, run = await load(services, incident_id)
    if run.status != "finished" and not can_control(services, incident, token):
        raise HTTPException(404, "Incident not found")
    return incident, run


def present(incident: Incident, run: Run) -> dict[str, Any]:
    return {
        "id": incident.id,
        "title": incident.title,
        "scenario_id": incident.scenario_id,
        "status": run.status,
        "outcome": run.outcome,
        "engine": run.engine,
        "strategy": run.strategy,
        "options": run.options,
        "resumes": max(0, run.attempts - 1),
        "created_at": incident.created_at,
        "finished_at": run.finished_at,
        "result": run.result if run.status == "finished" else None,
    }


def present_event(event: Any) -> dict[str, Any]:
    return {"id": event.id, "kind": event.kind, "payload": event.payload, "at": event.created_at}


def present_evidence(row: Evidence) -> dict[str, Any]:
    return {
        "id": row.evidence_id,
        "tool": row.tool,
        "arguments": row.arguments,
        "summary": row.summary,
        "data": row.data,
    }


async def build_replay(services: Services, incident: Incident, run: Run) -> dict[str, Any]:
    """A finished run as one file that the dashboard can play without a backend."""
    rows = await services.store.events(run.id, limit=1000)
    async with services.database.session() as session:
        evidence = list(await session.scalars(select(Evidence).where(Evidence.run_id == run.id)))
    return {
        "version": 1,
        "incident": present(incident, run),
        "events": [present_event(e) for e in rows],
        "evidence": {e.evidence_id: present_evidence(e) for e in evidence},
    }


def create_app(settings: Settings | None = None, **overrides: Any) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
        # HTTP client logs contain full provider URLs and are not useful here.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        async with open_services(settings, **overrides) as services:
            app.state.services = services
            task = asyncio.create_task(services.worker.run_forever()) if settings.run_worker else None
            try:
                yield
            finally:
                if task:
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task

    app = FastAPI(title=f"{settings.app_name} API", version="1.0.0", lifespan=lifespan)
    app.state.watch_lock, app.state.watch_status = asyncio.Lock(), None
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Incident-Token"],
    )

    @app.middleware("http")
    async def limit_body(request: Request, call_next: Any) -> Any:
        length = request.headers.get("content-length", "0")
        if request.method == "POST" and (
            not length.isdigit() or int(length) > 10_000 or "transfer-encoding" in request.headers
        ):
            return JSONResponse({"detail": "Request is too large"}, 413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz(services: Deps) -> dict[str, str]:
        async with services.database.session() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ready"}

    @app.get("/api/meta")
    async def meta(services: Deps) -> dict[str, Any]:
        return {
            "name": settings.app_name,
            "llm_available": services.router.available,
            "routes": services.router.names(),
            "usage": await services.router.usage(),
            "daily_run_limit": settings.daily_run_limit,
            "visitor_daily_limit": settings.visitor_daily_limit,
        }

    @app.get("/api/scenarios")
    async def scenarios() -> list[dict[str, str]]:
        return [{"id": s.id, "title": s.title, "difficulty": s.difficulty} for s in SCENARIOS]

    @app.post("/api/incidents", status_code=201)
    async def start(body: StartRequest, request: Request, services: Deps) -> dict[str, Any]:
        if body.scenario_id not in BY_ID:
            raise HTTPException(404, "Unknown scenario")
        if body.engine == "llm" and not services.router.available:
            raise HTTPException(409, "No language model is configured on this server. Use the rules engine.")
        visitor = request.client.host if request.client else "unknown"
        if settings.trust_proxy_headers:
            # This header can be forged, so the global daily limit is the real protection.
            visitor = request.headers.get("x-forwarded-for", visitor).split(",")[0].strip()
        try:
            incident, run, token = await create_incident(
                services,
                body.scenario_id,
                body.engine,
                body.strategy,
                {"compact": body.compact, "rag": body.rag},
                visitor,
            )
        except LimitReached as reason:
            raise HTTPException(429, str(reason)) from reason
        return {"incident": present(incident, run), "token": token}

    @app.get("/api/incidents")
    async def history(services: Deps, limit: Annotated[int, Query(ge=1, le=50)] = 20) -> list[dict[str, Any]]:
        async with services.database.session() as session:
            rows = (
                await session.execute(
                    select(Incident, Run)
                    .join(Run)
                    .where(Run.status == "finished")
                    .order_by(Incident.created_at.desc())
                    .limit(limit)
                )
            ).all()
        return [present(incident, run) for incident, run in rows]

    @app.get("/api/incidents/{incident_id}")
    async def detail(incident_id: str, services: Deps, token: Token = None) -> dict[str, Any]:
        incident, run = await readable(services, incident_id, token)
        return present(incident, run) | {"can_approve": can_control(services, incident, token)}

    @app.get("/api/incidents/{incident_id}/events")
    async def events(
        incident_id: str, services: Deps, token: Token = None, after: Annotated[int, Query(ge=0)] = 0
    ) -> dict[str, Any]:
        incident, run = await readable(services, incident_id, token)
        rows = await services.store.events(run.id, after)
        return {
            "events": [present_event(e) for e in rows],
            "incident": present(incident, run) | {"can_approve": can_control(services, incident, token)},
        }

    @app.get("/api/incidents/{incident_id}/evidence/{evidence_id}")
    async def evidence(incident_id: str, evidence_id: str, services: Deps, token: Token = None) -> dict[str, Any]:
        _, run = await readable(services, incident_id, token)
        async with services.database.session() as session:
            row = await session.get(Evidence, (run.id, evidence_id))
        if row is None:
            raise HTTPException(404, "Evidence not found")
        return present_evidence(row)

    @app.post("/api/incidents/{incident_id}/decision")
    async def decide(incident_id: str, body: DecisionRequest, services: Deps, token: Token = None) -> dict[str, str]:
        incident, run = await load(services, incident_id)
        if not can_control(services, incident, token):
            raise HTTPException(404, "Incident not found")
        who = "operator" if is_operator(services, token) else "visitor who started the run"
        if not await services.store.decide(run.id, body.plan_hash, body.decision, who, body.note):
            raise HTTPException(409, "This plan is not waiting for a decision. Reload the page.")
        return {"status": body.decision}

    @app.get("/api/incidents/{incident_id}/replay")
    async def replay(incident_id: str, services: Deps) -> dict[str, Any]:
        incident, run = await readable(services, incident_id, None)
        return await build_replay(services, incident, run)

    @app.get("/api/watch")
    async def watch_status() -> dict[str, Any]:
        """Health and last deploy of the real app. No log text, and one look in ten minutes at most."""
        if Target.from_settings(settings) is None:
            return {"connected": False}
        async with app.state.watch_lock:
            saved = app.state.watch_status
            if saved is None or time.monotonic() - saved[0] > WATCH_CACHE_SECONDS:
                saved = app.state.watch_status = (time.monotonic(), await public_status(settings))
        return {"connected": True, **saved[1]}

    @app.post("/api/watch")
    async def watch_check(body: WatchRequest, services: Deps, token: Token = None) -> dict[str, Any]:
        """The full check can contain log text, so only the operator may read it."""
        if not is_operator(services, token):
            raise HTTPException(403, "Only the owner of this site can read the logs of the real app.")
        if Target.from_settings(settings) is None:
            raise HTTPException(409, "No real app is connected to this server.")
        return await check_app(settings, services.router, body.hours)

    return app
