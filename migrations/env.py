"""Alembic environment.

Skeleton: ``target_metadata`` sẽ được nối vào ``rag.db.models.Base.metadata``
khi tầng DB được implement. Hiện tại upgrade/downgrade vẫn chạy được với
các migration viết tay.
"""

from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

load_dotenv()

# Ưu tiên env, fallback về alembic.ini.
database_url = os.getenv("RAG__DATABASE__URL") or config.get_main_option("sqlalchemy.url")
if database_url:
    config.set_main_option("sqlalchemy.url", database_url)

# TODO: from rag.db.models import Base; target_metadata = Base.metadata
target_metadata = None


def run_migrations_offline() -> None:
    """Chạy migration ở chế độ offline (sinh SQL)."""
    url = config.get_main_option("sqlalchemy.url")
    if not url:
        raise RuntimeError(
            "Chưa cấu hình database URL. Đặt RAG__DATABASE__URL hoặc sqlalchemy.url."
        )

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    if not config.get_main_option("sqlalchemy.url"):
        raise RuntimeError(
            "Chưa cấu hình database URL. Đặt RAG__DATABASE__URL hoặc sqlalchemy.url."
        )

    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
