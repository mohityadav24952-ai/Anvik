import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from shoplite.runner import run_job
from sqlalchemy import NullPool, create_engine

from nidanix import scenarios  # noqa: F401 - makes the shop importable
from nidanix.app_state import open_services
from nidanix.db import Base, Run
from nidanix.incidents import create_incident
from nidanix.settings import Settings

_CACHE: dict[str, dict] = {}


class FastSandbox:
    """Runs the same shop code in this process. The real process sandbox has its own tests."""

    patches_allowed = True

    def __init__(self):
        self.jobs = []

    async def run(self, job):
        self.jobs.append(job)
        key = json.dumps(job, sort_keys=True)
        if key not in _CACHE:
            _CACHE[key] = run_job(job)
        return _CACHE[key]


class Harness:
    def __init__(self, services):
        self.services = services

    async def start(self, scenario="cfg-timeout", strategy="multi", engine="rules", **options):
        _, run, self.token = await create_incident(
            self.services, scenario, engine, strategy, options, enforce_limits=False
        )
        return run.id

    async def run(self, run_id):
        async with self.services.database.session() as session:
            return await session.get_one(Run, run_id)

    async def events(self, run_id, kind=None):
        rows = await self.services.store.events(run_id, limit=1000)
        return [e for e in rows if kind in (None, e.kind)]

    async def answer(self, run_id, decision="approved"):
        plan = (await self.events(run_id, "approval_requested"))[-1].payload["plan_hash"]
        return await self.services.store.decide(run_id, plan, decision, "test")

    async def finish(self, run_id, decision="approved"):
        for _ in range(12):
            await self.services.worker.run_once()
            run = await self.run(run_id)
            if run.status == "awaiting_approval":
                await self.answer(run_id, decision)
            elif run.status == "finished":
                return run
        raise AssertionError(f"run did not finish: {run.status}")


POSTGRES = os.environ.get("TEST_DATABASE_URL")  # points at a disposable server; tests create their own databases


if sys.platform == "win32" and POSTGRES:
    # psycopg cannot use the default Windows event loop.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture(scope="session")
def postgres_url(worker_id):
    name = f"nidanix_test_{worker_id}"
    with psycopg.connect(POSTGRES, autocommit=True) as connection:
        connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        connection.execute(f'CREATE DATABASE "{name}"')
    parts = urlsplit(POSTGRES)
    return urlunsplit(parts._replace(path=f"/{name}"))


@pytest.fixture
def database_url(request, tmp_path):
    if not POSTGRES:
        return f"sqlite+aiosqlite:///{(tmp_path / 't.db').as_posix()}"
    url = request.getfixturevalue("postgres_url")
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute("DROP SCHEMA public CASCADE")
        connection.execute("CREATE SCHEMA public")
    engine = create_engine("postgresql+psycopg://" + url.split("://", 1)[1], poolclass=NullPool)
    Base.metadata.create_all(engine)
    engine.dispose()
    return url


@pytest.fixture
def settings(database_url):
    # A key on this computer must never change a test or cost real quota.
    keys = {"groq_api_key": None, "gemini_api_key": None, "openrouter_api_key": None}
    return Settings(_env_file=None, app_env="test", database_url=database_url, run_worker=False, **keys)


@pytest.fixture
def open_harness(settings):
    @asynccontextmanager
    async def opener(**kwargs):
        kwargs.setdefault("sandbox", FastSandbox())
        async with open_services(settings, **kwargs) as services:
            yield Harness(services)

    return opener


@pytest.fixture
async def harness(open_harness):
    async with open_harness() as value:
        yield value
