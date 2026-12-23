"""Who is calling: a sign-in token from the identity provider, checked against its public keys.

Hani never sees a password. In development only, `X-User-Id` stands in for a token.
"""

import asyncio
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy.dialects.postgresql import insert

from hani_api.core.config import get_settings
from hani_api.core.db import SessionLocal
from hani_api.modules.users.models import User

# Asymmetric only: a shared-secret token could be forged by anyone who holds the secret.
ALGORITHMS = ["RS256", "ES256"]
LEEWAY_S = 30  # clocks on two machines never agree exactly
SIGN_IN = "Sign in to talk to Hani."


@dataclass(frozen=True)
class Identity:
    user_id: str
    email: str | None


class InvalidToken(Exception):
    pass


def verify_token(
    token: str, key: object, *, issuer: str, audience: str | None
) -> Identity:
    """Pure check of one token against one public key; raises InvalidToken with the reason."""
    try:
        claims = jwt.decode(
            token,
            key,  # type: ignore[arg-type]  # a PyJWK key or a cryptography public key
            algorithms=ALGORITHMS,
            issuer=issuer,
            audience=audience,
            leeway=LEEWAY_S,
            options={
                "require": ["exp", "iss", "sub"],
                "verify_aud": audience is not None,
            },
        )
    except jwt.PyJWTError as error:
        raise InvalidToken(str(error)) from error
    subject = str(claims["sub"])
    if not 0 < len(subject) <= 64:
        raise InvalidToken("subject does not fit a user id")
    email = claims.get("email")
    return Identity(subject, email if isinstance(email, str) else None)


@lru_cache
def _jwks(url: str) -> jwt.PyJWKClient:
    # Keys are cached in memory and refetched when a token names a key id we have not seen.
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=3600)


async def _identity_from_token(token: str) -> Identity:
    settings = get_settings()
    if not settings.auth_issuer:
        raise HTTPException(503, "Sign-in is not configured.")
    jwks_url = (
        settings.auth_jwks_url
        or f"{settings.auth_issuer.rstrip('/')}/.well-known/jwks.json"
    )
    try:
        # PyJWKClient fetches over blocking HTTP; keep it off the event loop.
        key = await asyncio.to_thread(_jwks(jwks_url).get_signing_key_from_jwt, token)
        return verify_token(
            token, key.key, issuer=settings.auth_issuer, audience=settings.auth_audience
        )
    except (InvalidToken, jwt.PyJWTError) as error:
        raise HTTPException(
            401, SIGN_IN, headers={"WWW-Authenticate": "Bearer"}
        ) from error


async def current_user(
    authorization: Annotated[str | None, Header()] = None,
    x_user_id: Annotated[str | None, Header(pattern=r"^[A-Za-z0-9_-]{1,64}$")] = None,
) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        identity = await _identity_from_token(authorization[7:].strip())
    elif x_user_id and get_settings().environment == "development":
        identity = Identity(x_user_id, None)
    else:
        raise HTTPException(401, SIGN_IN, headers={"WWW-Authenticate": "Bearer"})
    # First sight of a user creates them; the provider owns the account, we only keep its id.
    async with SessionLocal() as session:
        await session.execute(
            insert(User)
            .values(id=identity.user_id, email=identity.email)
            .on_conflict_do_nothing(index_elements=[User.id])
        )
        await session.commit()
    return identity.user_id


CurrentUser = Annotated[str, Depends(current_user)]
