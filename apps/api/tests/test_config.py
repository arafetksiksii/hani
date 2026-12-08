from hani_api.core.config import Settings


def test_neon_url_is_converted_for_asyncpg() -> None:
    settings = Settings(
        database_url="postgresql://u:p@host/db?sslmode=require&channel_binding=require"
    )
    assert settings.database_url == "postgresql+asyncpg://u:p@host/db?ssl=require"


def test_local_url_without_ssl_stays_plain() -> None:
    settings = Settings(database_url="postgresql://u:p@localhost:5432/hani")
    assert settings.database_url == "postgresql+asyncpg://u:p@localhost:5432/hani"
