from alembic import context
from sqlalchemy import create_engine, pool

from nidanix.db import Base
from nidanix.settings import get_settings


def include_name(name, type_, parent_names):
    # LangGraph owns its checkpoint tables.
    return type_ != "table" or name in Base.metadata.tables


settings = context.config.attributes.get("settings") or get_settings()
url = settings.sqlalchemy_url.replace("+aiosqlite", "")
arguments = {"prepare_threshold": None} if url.startswith("postgresql") else {}
engine = create_engine(url, poolclass=pool.NullPool, connect_args=arguments)
with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_name=include_name,
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
