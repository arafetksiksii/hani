import logging
from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from hani_api.core.db import get_session
from hani_api.modules.conversations.chat import router as chat_router
from hani_api.modules.memory.router import router as memory_router

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)

app = FastAPI(title="Hani API", version="0.1.0")
app.include_router(chat_router)
app.include_router(memory_router)

Session = Annotated[AsyncSession, Depends(get_session)]


@app.get("/health")
async def health() -> dict[str, bool]:
    return {"ok": True}


@app.get("/health/db")
async def health_db(session: Session) -> dict[str, str]:
    version = (await session.execute(text("select version()"))).scalar_one()
    return {"postgres": version.split(",")[0]}
