from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from hani_api.core import registry  # noqa: F401  # every table must be mapped before any session flushes
from hani_api.core.config import get_settings

# One engine per process; pool_pre_ping survives Neon suspending an idle database.
engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
