import psycopg
import pytest
from alembic import command
from alembic.config import Config
from conftest import POSTGRES
from sqlalchemy import text

from nidanix.settings import BACKEND_DIR


def test_migrations_match_the_models(settings):
    if POSTGRES:
        with psycopg.connect(settings.psycopg_url, autocommit=True) as connection:
            connection.execute("DROP SCHEMA public CASCADE")
            connection.execute("CREATE SCHEMA public")
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["settings"] = settings
    command.upgrade(config, "head")
    command.check(config)
    command.downgrade(config, "base")


@pytest.mark.skipif(not POSTGRES, reason="needs TEST_DATABASE_URL")
async def test_every_table_is_closed_to_the_public_http_api(harness):
    async with harness.services.database.session() as session:
        rows = (
            await session.execute(text("SELECT tablename, rowsecurity FROM pg_tables WHERE schemaname='public'"))
        ).all()
    assert {"runs", "checkpoints"} <= {r.tablename for r in rows}
    assert all(r.rowsecurity for r in rows)
