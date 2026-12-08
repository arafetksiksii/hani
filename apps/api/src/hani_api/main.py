from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from hani_api.core.db import get_session

app = FastAPI(title="Hani API", version="0.1.0")

Session = Annotated[AsyncSession, Depends(get_session)]


@app.get("/health")
async def health() -> dict[str, bool]:
    return {"ok": True}


@app.get("/health/db")
async def health_db(session: Session) -> dict[str, str]:
    version = (await session.execute(text("select version()"))).scalar_one()
    return {"postgres": version.split(",")[0]}
