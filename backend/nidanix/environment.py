"""Durable demo environments. State is an append-only event list; telemetry is rebuilt from it."""

from __future__ import annotations

import json
from collections import OrderedDict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from .db import Database, Environment, EnvironmentEvent
from .sandbox import Sandbox


class EnvironmentService:
    def __init__(self, database: Database, sandbox: Sandbox):
        self._database, self._sandbox = database, sandbox
        self._cache: OrderedDict[str, dict[str, Any]] = OrderedDict()

    async def create(self, scenario_id: str) -> str:
        async with self._database.session() as session:
            environment = Environment(scenario_id=scenario_id)
            session.add(environment)
            await session.flush()
            return environment.id

    async def append(self, environment_id: str, key: str, payload: dict[str, Any]) -> bool:
        """Add an event once. Returns False when this key was already recorded."""
        for _ in range(5):
            try:
                async with self._database.session() as session:
                    exists = await session.scalar(
                        select(EnvironmentEvent.id).where(
                            EnvironmentEvent.environment_id == environment_id, EnvironmentEvent.key == key
                        )
                    )
                    if exists is not None:
                        return False
                    last = await session.scalar(
                        select(func.max(EnvironmentEvent.seq)).where(EnvironmentEvent.environment_id == environment_id)
                    )
                    session.add(
                        EnvironmentEvent(environment_id=environment_id, seq=(last or 0) + 1, key=key, payload=payload)
                    )
                return True
            except IntegrityError:
                continue
        raise RuntimeError("could not append environment event")

    async def events(self, environment_id: str) -> list[EnvironmentEvent]:
        async with self._database.session() as session:
            return list(
                await session.scalars(
                    select(EnvironmentEvent)
                    .where(EnvironmentEvent.environment_id == environment_id)
                    .order_by(EnvironmentEvent.seq)
                )
            )

    async def snapshot(self, environment_id: str) -> dict[str, Any]:
        """Telemetry is a pure function of scenario and events, so equal jobs share one cached result."""
        events = await self.events(environment_id)
        async with self._database.session() as session:
            environment = await session.get_one(Environment, environment_id)
        job = {"scenario_id": environment.scenario_id, "events": [event.payload for event in events]}
        cache_key = json.dumps(job, sort_keys=True)
        if cache_key in self._cache:
            self._cache.move_to_end(cache_key)
            return self._cache[cache_key]
        result = await self._sandbox.run(job)
        self._cache[cache_key] = result
        while len(self._cache) > 6:
            self._cache.popitem(last=False)
        return result

    async def operate(self, environment_id: str, key: str, operation: dict[str, Any]) -> dict[str, Any]:
        await self.append(environment_id, key, {"type": "operation", "key": key, "operation": operation})
        return (await self.snapshot(environment_id))["operations"][key]

    async def advance(self, environment_id: str, key: str, windows: int = 2) -> dict[str, Any]:
        await self.append(environment_id, key, {"type": "traffic", "windows": windows})
        return await self.snapshot(environment_id)
