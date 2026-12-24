"""Creating incidents and the limits that protect the free quota."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select

from .app_state import Services
from .db import Environment, Incident, Run, now
from .scenarios import find
from .settings import defence_for


class LimitReached(RuntimeError):
    pass


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


async def create_incident(
    services: Services,
    scenario_id: str,
    engine: str,
    strategy: str = "multi",
    options: dict[str, Any] | None = None,
    visitor: str = "local",
    enforce_limits: bool = True,
) -> tuple[Incident, Run, str]:
    scenario, token = find(scenario_id), secrets.token_urlsafe(32)
    if scenario is None:
        raise ValueError("unknown scenario")
    defence_for(services.settings, options or {})
    settings, visitor_hash = services.settings, digest(visitor)
    async with services.database.session() as session:
        if enforce_limits:
            recent = select(func.count(Run.id)).join(Incident).where(Incident.created_at > now() - timedelta(days=1))
            active = await session.scalar(
                recent.where(Incident.visitor_hash == visitor_hash, Run.status.in_(("queued", "running")))
            )
            if active:
                raise LimitReached("You already have a run in progress. Wait for it to pause or finish.")
            if engine == "llm":
                live = recent.where(Run.engine == "llm")
                if (await session.scalar(live) or 0) >= settings.daily_run_limit:
                    raise LimitReached("Today's live AI runs are used up. Use the rules engine or watch a replay.")
                if (
                    await session.scalar(live.where(Incident.visitor_hash == visitor_hash)) or 0
                ) >= settings.visitor_daily_limit:
                    raise LimitReached(
                        "You have used your live AI runs for today. Use the rules engine or watch a replay."
                    )
            elif (await session.scalar(recent.where(Incident.visitor_hash == visitor_hash)) or 0) >= 40:
                raise LimitReached("You have started many runs today. Please come back tomorrow.")
        environment = Environment(scenario_id=scenario_id)
        session.add(environment)
        await session.flush()
        incident = Incident(
            environment_id=environment.id,
            scenario_id=scenario_id,
            title=scenario.title,
            token_hash=digest(token),
            visitor_hash=visitor_hash,
        )
        session.add(incident)
        await session.flush()
        run = Run(incident_id=incident.id, engine=engine, strategy=strategy, options=options or {})
        session.add(run)
        await session.flush()
    return incident, run, token
