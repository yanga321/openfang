"""Alembic environment configuration.

This env uses a synchronous engine (Alembic does not fully support async yet
for ``run_migrations_online``) but still reads the ``DATABASE_URL`` from our
Pydantic settings and normalises it so SQLite / Postgres both work with the
same migration scripts.
"""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# Make the project's src package importable
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.database.models import Base  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Allow the DATABASE_URL env var to override the INI default, normalising
# the async-style driver prefixes so we can use the sync engine for migrations.
_db_url = os.environ.get("DATABASE_URL", config.get_main_option("sqlalchemy.url"))
if _db_url and _db_url.startswith("sqlite+aiosqlite"):
    _db_url = _db_url.replace("sqlite+aiosqlite", "sqlite", 1)
if _db_url and _db_url.startswith("postgresql+asyncpg"):
    _db_url = _db_url.replace("postgresql+asyncpg", "postgresql+psycopg2", 1)

config.set_main_option("sqlalchemy.url", _db_url or "sqlite:///./data/omega.db")

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
