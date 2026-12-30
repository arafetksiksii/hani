from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from hani_api.core import registry  # noqa: F401  # every table must be mapped before any session flushes
from hani_api.core.config import get_settings

# Neon's pooler is PgBouncer in transaction mode: a named prepared statement may land on another backend.
PGBOUNCER_CONNECT_ARGS: dict[str, Any] = {
    "statement_cache_size": 0,
    "prepared_statement_cache_size": 0,
    "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
}

# One engine per process; pool_pre_ping survives Neon suspending an idle database.
engine = create_async_engine(
    get_settings().database_url,
    pool_pre_ping=True,
    connect_args=PGBOUNCER_CONNECT_ARGS,
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
