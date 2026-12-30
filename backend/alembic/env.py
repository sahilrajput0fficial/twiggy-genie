"""Alembic migration environment for Twiggy Genie.

Reads DATABASE_URL from app.core.config.settings and excludes LangGraph-managed
tables from autogenerate so schema diffs never try to drop checkpoint/store tables.
"""
from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlmodel import SQLModel

# Import tables so SQLModel.metadata is fully populated.
from app.core import tables  # noqa: F401
from app.core.config import settings
from app.core.db import to_sqlalchemy_url

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Inject the runtime database URL (never hardcoded in alembic.ini).
if settings.database_url:
    config.set_main_option(
        "sqlalchemy.url",
        to_sqlalchemy_url(settings.database_url).replace("%", "%%"),
    )

target_metadata = SQLModel.metadata

# Tables managed automatically by LangGraph (AsyncPostgresSaver / AsyncPostgresStore).
# Without this filter, `alembic revision --autogenerate` would emit DROP TABLE for them.
LANGGRAPH_MANAGED_TABLES = frozenset(
    {
        "checkpoints",
        "checkpoint_blobs",
        "checkpoint_writes",
        "checkpoint_migrations",
        "store",
        "store_migrations",
    }
)


def include_object(object_, name, type_, reflected, compare_to):
    if type_ == "table" and name in LANGGRAPH_MANAGED_TABLES:
        return False
    return True


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emit SQL without a DB connection)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode against a live PostgreSQL database."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
