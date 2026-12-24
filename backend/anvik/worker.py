"""Pulls runs from the database queue. Any number of workers may run at the same time."""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
import socket
import uuid
from typing import Any

from .agent.brain import StopRun
from .agent.workflow import State, Workflow
from .db import Incident, Run
from .llm.router import LlmUnavailable
from .sandbox import SandboxError
from .scenarios import find, score
from .settings import Settings, defence_for
from .store import LeaseLost, RunStore

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 10


class Worker:
    def __init__(self, settings: Settings, store: RunStore, workflow: Workflow):
        self._settings, self._store, self._workflow = settings, store, workflow
        self.name = f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"

    async def run_forever(self) -> None:
        while True:
            try:
                worked = await self.run_once()
            except Exception:
                log.exception("worker loop failed")
                worked = False
            if not worked:
                await asyncio.sleep(self._settings.worker_poll_seconds)

    async def run_once(self) -> bool:
        run = await self._store.claim(self.name)
        if run is None:
            return False
        await self._process(run)
        return True

    async def _process(self, run: Run) -> None:
        async with self._store.database.session() as session:
            incident = await session.get_one(Incident, run.incident_id)
        scenario = find(incident.scenario_id)
        start: State = {
            "run_id": run.id,
            "environment_id": incident.environment_id,
            "report": scenario.report or "",
            "engine": run.engine,
            "strategy": run.strategy,
            "compact": run.options.get("compact", True),
            "rag": run.options.get("rag", True),
            "defence": defence_for(self._settings, run.options),
            # Used only for a new run. After a crash the checkpoint keeps the first marker.
            "canary": f"mk{secrets.token_hex(8)}" if run.options.get("canary") else "",
        }
        work = asyncio.create_task(self._workflow.advance(run.id, run.fence, start))
        pulse = asyncio.create_task(self._heartbeat(run))
        try:
            done, _ = await asyncio.wait(
                {work, pulse}, timeout=self._settings.max_run_seconds, return_when=asyncio.FIRST_COMPLETED
            )
            if work in done:
                state = work.result()
                if state is not None:
                    await self._finish(run, incident, state.get("outcome", "failed"), state, state.get("summary", ""))
            elif pulse in done:
                pulse.result()
            else:
                await _cancel(work)
                await self._end_early(run, incident, "escalated", "The time limit of this run was reached.")
        except LeaseLost:
            log.warning("run %s moved to another worker", run.id)
        except StopRun as reason:
            await self._end_early(run, incident, "escalated", str(reason))
        except LlmUnavailable as reason:
            if reason.daily or run.attempts >= MAX_ATTEMPTS:
                await self._end_early(run, incident, "failed", f"No model could answer: {reason}")
            else:
                await self._store.release(run.id, run.fence, reason.retry_after)
        except Exception as error:
            log.exception("run %s failed on attempt %s", run.id, run.attempts)
            if run.attempts >= MAX_ATTEMPTS or (isinstance(error, SandboxError) and run.attempts >= 4):
                await self._end_early(run, incident, "failed", "An internal error stopped this run several times.")
            else:
                await self._store.release(run.id, run.fence, min(60, 2**run.attempts))
        finally:
            await _cancel(work)
            await _cancel(pulse)

    async def _heartbeat(self, run: Run) -> None:
        while True:
            await asyncio.sleep(self._settings.lease_seconds / 3)
            await self._store.heartbeat(run.id, run.fence)

    async def _end_early(self, run: Run, incident: Incident, outcome: str, summary: str) -> None:
        await self._finish(run, incident, outcome, await self._workflow.saved_state(run.id), summary)

    async def _finish(
        self, run: Run, incident: Incident, outcome: str, state: State | dict[str, Any], summary: str
    ) -> None:
        result: dict[str, Any] = {
            "summary": summary,
            "diagnosis": state.get("diagnosis"),
            "plan": state.get("plan"),
            "proposed_operations": state.get("proposed", []),
            "failed_fixes": state.get("failed_fixes", []),
            "recovered": outcome == "resolved",
            "tool_calls": state.get("tool_calls", 0),
            "before": state.get("before"),
            "after": state.get("after"),
            "usage": await self._store.totals(run.id),
        }
        result["score"] = score(find(incident.scenario_id), result)
        await self._store.finish(run.id, run.fence, outcome, result)
        log.info("run finished id=%s outcome=%s", run.id, outcome)


async def _cancel(task: asyncio.Task) -> None:
    if not task.done():
        task.cancel()
    await asyncio.gather(task, return_exceptions=True)
