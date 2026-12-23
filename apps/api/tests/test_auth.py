import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from hani_api.modules.users.auth import InvalidToken, verify_token

ISSUER = "https://id.example.com"
AUDIENCE = "hani-api"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _token(key: rsa.RSAPrivateKey = KEY, **overrides: object) -> str:
    claims: dict[str, object] = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "user_123",
        "email": "sami@example.com",
        "exp": int(time.time()) + 300,
    }
    claims.update(overrides)
    return jwt.encode(
        {k: v for k, v in claims.items() if v is not None}, key, algorithm="RS256"
    )


def _verify(token: str) -> object:
    return verify_token(token, KEY.public_key(), issuer=ISSUER, audience=AUDIENCE)


def test_a_valid_token_gives_the_subject_and_email() -> None:
    identity = _verify(_token())
    assert identity.user_id == "user_123"  # type: ignore[attr-defined]
    assert identity.email == "sami@example.com"  # type: ignore[attr-defined]


def test_a_token_without_email_still_signs_in() -> None:
    assert _verify(_token(email=None)).email is None  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "token",
    [
        _token(OTHER_KEY),  # signed by someone else
        _token(exp=int(time.time()) - 120),  # expired, beyond the leeway
        _token(iss="https://evil.example.com"),
        _token(aud="another-app"),
        _token(sub=None),
        _token(sub="x" * 65),  # cannot be a user id
        jwt.encode(
            {"iss": ISSUER, "aud": AUDIENCE, "sub": "u", "exp": int(time.time()) + 60},
            "secret",
            algorithm="HS256",
        ),
        jwt.encode(
            {"iss": ISSUER, "aud": AUDIENCE, "sub": "u", "exp": int(time.time()) + 60},
            None,
            algorithm="none",
        ),
    ],
    ids=[
        "wrong-key",
        "expired",
        "wrong-issuer",
        "wrong-audience",
        "no-subject",
        "long-subject",
        "shared-secret",
        "unsigned",
    ],
)
def test_a_bad_token_is_refused(token: str) -> None:
    with pytest.raises(InvalidToken):
        _verify(token)
