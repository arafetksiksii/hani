from typing import Annotated

from fastapi import Depends, Header, HTTPException
from sqlalchemy.dialects.postgresql import insert

from hani_api.core.config import get_settings
from hani_api.core.db import SessionLocal
from hani_api.modules.users.models import User


async def current_user(
    x_user_id: Annotated[str, Header(pattern=r"^[A-Za-z0-9_-]{1,64}$")],
) -> str:
    # ponytail: development sign-in by header; a verified sign-in token replaces this before any deploy.
    if get_settings().environment == "production":
        raise HTTPException(401, "Sign in to talk to Hani.")
    async with SessionLocal() as session:
        await session.execute(
            insert(User)
            .values(id=x_user_id, email=f"{x_user_id}@dev.hani")
            .on_conflict_do_nothing()
        )
        await session.commit()
    return x_user_id


CurrentUser = Annotated[str, Depends(current_user)]
