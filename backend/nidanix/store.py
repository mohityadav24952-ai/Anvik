"""Run state: the queue, leases, timeline, journal and approvals."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, update

from .db import Action, Approval, Database, Evidence, LlmCall, Run, RunEvent, now

log = logging.getLogger(__name__)


class LeaseLost(RuntimeError):
    """Another worker owns this run now, so this one must stop writing."""


class RunStore:
    def __init__(self, database: Database, lease_seconds: int):
        self.database = database
        self._lease = timedelta(seconds=lease_seconds)

    # ------------------------------------------------------------------- queue
    async def claim(self, owner: str) -> Run | None:
        """Take one ready run. The fence number rises on every claim and blocks writes by older owners."""
        moment = now()
        ready = and_(
            Run.not_before <= moment,
            or_(Run.status == "queued", and_(Run.status == "running", Run.lease_until < moment)),
        )
        async with self.database.session() as session:
            candidate = select(Run.id).where(ready).order_by(Run.not_before, Run.created_at).limit(1)
            candidate = candidate.with_for_update(skip_locked=True)
            run_id = await session.scalar(candidate)
            if run_id is None:
                return None
            result = await session.execute(
                update(Run)
                .where(Run.id == run_id, ready)
                .values(
                    status="running",
                    lease_owner=owner,
                    lease_until=moment + self._lease,
                    fence=Run.fence + 1,
                    attempts=Run.attempts + 1,
                )
            )
            if result.rowcount != 1:
                return None
            return await session.scalar(select(Run).where(Run.id == run_id).execution_options(populate_existing=True))

    async def _guard(self, session: Any, run_id: str, fence: int, **values: Any) -> None:
        result = await session.execute(
            update(Run)
            .where(
                Run.id == run_id,
                Run.fence == fence,
                Run.status == "running",
            )
            .values(**({"lease_until": now() + self._lease} | values))
        )
        if result.rowcount != 1:
            raise LeaseLost(run_id)

    async def heartbeat(self, run_id: str, fence: int) -> None:
        async with self.database.session() as session:
            await self._guard(session, run_id, fence)

    async def release(self, run_id: str, fence: int, delay: float) -> None:
        async with self.database.session() as session:
            await self._guard(
                session,
                run_id,
                fence,
                status="queued",
                lease_owner=None,
                lease_until=None,
                not_before=now() + timedelta(seconds=delay),
            )

    async def wait_for_approval(self, run_id: str, fence: int, plan_hash: str) -> None:
        """Pause, unless the human already answered between planning and pausing."""
        async with self.database.session() as session:
            await self._guard(session, run_id, fence, status="awaiting_approval", lease_owner=None, lease_until=None)
            answered = await session.scalar(
                select(Approval.id).where(Approval.run_id == run_id, Approval.plan_hash == plan_hash)
            )
            if answered:
                await session.execute(update(Run).where(Run.id == run_id).values(status="queued", not_before=now()))

    async def finish(self, run_id: str, fence: int, outcome: str, result: dict[str, Any]) -> None:
        async with self.database.session() as session:
            await self._guard(
                session,
                run_id,
                fence,
                status="finished",
                outcome=outcome,
                result=result,
                finished_at=now(),
                lease_owner=None,
                lease_until=None,
            )
            await self._insert_event(session, run_id, "finished", "finished", {"outcome": outcome, **result})

    # ---------------------------------------------------------------- timeline
    @staticmethod
    async def _insert_event(session: Any, run_id: str, key: str, kind: str, payload: dict[str, Any]) -> None:
        if await session.scalar(select(RunEvent.id).where(RunEvent.run_id == run_id, RunEvent.key == key)) is None:
            session.add(RunEvent(run_id=run_id, key=key, kind=kind, payload=payload))

    async def event(self, run_id: str, fence: int, key: str, kind: str, payload: dict[str, Any]) -> None:
        """Add a timeline entry once. A step repeated after a crash does not show up twice."""
        async with self.database.session() as session:
            await self._guard(session, run_id, fence)
            await self._insert_event(session, run_id, key, kind, payload)

    async def events(self, run_id: str, after: int = 0, limit: int = 200) -> list[RunEvent]:
        async with self.database.session() as session:
            return list(
                await session.scalars(
                    select(RunEvent)
                    .where(RunEvent.run_id == run_id, RunEvent.id > after)
                    .order_by(RunEvent.id)
                    .limit(limit)
                )
            )

    async def save_evidence(self, run_id: str, fence: int, item: dict[str, Any]) -> None:
        async with self.database.session() as session:
            await self._guard(session, run_id, fence)
            await session.merge(
                Evidence(
                    run_id=run_id,
                    evidence_id=item["id"],
                    agent=item["agent"],
                    tool=item["tool"],
                    arguments=item["arguments"],
                    summary=item["summary"],
                    data=item["data"],
                )
            )

    # ----------------------------------------------------------------- journal
    async def journal_get(self, run_id: str, step_key: str) -> LlmCall | None:
        async with self.database.session() as session:
            return await session.scalar(select(LlmCall).where(LlmCall.run_id == run_id, LlmCall.step_key == step_key))

    async def journal_add(self, fence: int, call: LlmCall) -> None:
        async with self.database.session() as session:
            await self._guard(session, call.run_id, fence)
            session.add(call)

    async def totals(self, run_id: str) -> dict[str, int]:
        async with self.database.session() as session:
            row = (
                await session.execute(
                    select(
                        func.count(LlmCall.id),
                        func.coalesce(func.sum(LlmCall.prompt_tokens), 0),
                        func.coalesce(func.sum(LlmCall.completion_tokens), 0),
                        func.coalesce(func.sum(LlmCall.full_context_tokens), 0),
                        func.coalesce(func.sum(LlmCall.latency_ms), 0),
                    ).where(LlmCall.run_id == run_id)
                )
            ).one()
        return {
            "model_calls": row[0],
            "prompt_tokens": int(row[1]),
            "completion_tokens": int(row[2]),
            "uncompacted_prompt_tokens": int(row[3]),
            "model_ms": int(row[4]),
        }

    # --------------------------------------------------------- approval, action
    async def approval(self, run_id: str, plan_hash: str) -> Approval | None:
        async with self.database.session() as session:
            return await session.scalar(
                select(Approval).where(Approval.run_id == run_id, Approval.plan_hash == plan_hash)
            )

    async def decide(self, run_id: str, plan_hash: str, decision: str, decided_by: str, note: str = "") -> bool:
        """Record a human decision once and wake the run. False means the plan is not waiting for an answer."""
        async with self.database.session() as session:
            run = await session.scalar(select(Run).where(Run.id == run_id).with_for_update())
            if run is None or run.status != "awaiting_approval":
                return False
            requested = await session.scalar(
                select(RunEvent)
                .where(RunEvent.run_id == run_id, RunEvent.kind == "approval_requested")
                .order_by(RunEvent.id.desc())
                .limit(1)
            )
            if requested is None or requested.payload["plan_hash"] != plan_hash:
                return False
            changed = await session.execute(
                update(Run)
                .where(Run.id == run_id, Run.status == "awaiting_approval")
                .values(status="queued", not_before=now())
            )
            if changed.rowcount != 1:
                return False
            session.add(
                Approval(run_id=run_id, plan_hash=plan_hash, decision=decision, decided_by=decided_by, note=note)
            )
            await self._insert_event(
                session,
                run_id,
                f"approval:{plan_hash}",
                "approval_decided",
                {"decision": decision, "decided_by": decided_by, "note": note},
            )
        return True

    async def start_action(self, run_id: str, fence: int, key: str, operation: dict[str, Any]) -> None:
        async with self.database.session() as session:
            await self._guard(session, run_id, fence)
            if await session.get(Action, key) is None:
                session.add(Action(key=key, run_id=run_id, operation=operation))

    async def finish_action(self, run_id: str, fence: int, key: str, status: str, detail: str) -> None:
        async with self.database.session() as session:
            await self._guard(session, run_id, fence)
            await session.execute(
                update(Action).where(Action.key == key).values(status=status, detail=detail, finished_at=now())
            )
