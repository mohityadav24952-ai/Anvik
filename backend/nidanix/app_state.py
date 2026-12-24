"""Builds and closes every long-lived object in one place."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import aiosqlite
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from .agent.brain import Brain
from .agent.workflow import Workflow
from .db import Database
from .environment import EnvironmentService
from .llm.router import LlmRouter, build_routes
from .rag.search import RunbookSearch
from .sandbox import RoutingSandbox, Sandbox
from .settings import RUNBOOK_DIR, Settings
from .store import RunStore
from .worker import Worker


@dataclass
class Services:
    settings: Settings
    database: Database
    store: RunStore
    environments: EnvironmentService
    router: LlmRouter
    workflow: Workflow
    worker: Worker


@asynccontextmanager
async def _checkpointer(settings: Settings) -> AsyncIterator[Any]:
    if settings.is_postgres:
        async with AsyncConnectionPool(
            settings.psycopg_url,
            min_size=1,
            max_size=3,
            open=False,
            check=AsyncConnectionPool.check_connection,
            kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row},
        ) as pool:
            saver = AsyncPostgresSaver(pool)
            await saver.setup()
            yield saver
    else:
        path = settings.database_url.split("///", 1)[1]
        async with aiosqlite.connect(path, timeout=30) as connection:
            saver = AsyncSqliteSaver(connection)
            await saver.setup()
            yield saver


@asynccontextmanager
async def open_services(
    settings: Settings,
    sandbox: Sandbox | None = None,
    router: LlmRouter | None = None,
    probe: Callable[[str], None] = lambda _: None,
) -> AsyncIterator[Services]:
    database = Database(settings)
    if not settings.is_postgres:
        await database.create_tables()
    router = router or LlmRouter(
        database, build_routes(settings, settings.llm_fast_routes), build_routes(settings, settings.llm_strong_routes)
    )
    try:
        async with _checkpointer(settings) as saver:
            await database.lock_down_public_tables()
            embed = None
            if settings.use_embeddings and settings.gemini_api_key:
                key = settings.gemini_api_key.get_secret_value()

                async def embed(texts: list[str]) -> list[list[float]]:
                    return await router.embed(key, settings.embedding_model, texts)

            runbooks = await RunbookSearch.create(RUNBOOK_DIR, database, embed, settings.embedding_model)
            routing = sandbox or RoutingSandbox(settings)
            store = RunStore(database, settings.lease_seconds)
            environments = EnvironmentService(database, routing)
            brain = Brain(
                store, router if router.available else None, settings.prompt_token_budget, settings.max_run_tokens
            )
            workflow = Workflow(
                settings, store, environments, brain, runbooks, saver, getattr(routing, "patches_allowed", True), probe
            )
            yield Services(settings, database, store, environments, router, workflow, Worker(settings, store, workflow))
    finally:
        await router.close()
        await database.close()
