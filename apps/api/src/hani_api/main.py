from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from hani_api.core import observability
from hani_api.core.config import get_settings
from hani_api.core.db import get_session
from hani_api.modules.ai_runs.router import router as ops_router
from hani_api.modules.conversations.chat import router as chat_router
from hani_api.modules.memory.router import router as memory_router

settings = get_settings()
observability.setup(settings.environment, settings.sentry_dsn)

app = FastAPI(title="Hani API", version="0.1.0")
app.middleware("http")(observability.track_request)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.web_origins,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)
app.include_router(chat_router)
app.include_router(memory_router)
app.include_router(ops_router)

Session = Annotated[AsyncSession, Depends(get_session)]


@app.get("/health")
async def health() -> dict[str, bool]:
    return {"ok": True}


@app.get("/health/db")
async def health_db(session: Session) -> dict[str, str]:
    version = (await session.execute(text("select version()"))).scalar_one()
    return {"postgres": version.split(",")[0]}
