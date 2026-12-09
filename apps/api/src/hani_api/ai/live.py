from functools import lru_cache

from hani_api.ai.gateway import Gateway, build_clients
from hani_api.ai.recorder import record_run
from hani_api.core.config import get_settings


@lru_cache
def get_gateway() -> Gateway:
    """The gateway the running app uses: real providers, every call recorded in ai_runs."""
    settings = get_settings()
    return Gateway(
        build_clients(settings.groq_api_key, settings.gemini_api_key),
        recorder=record_run,
    )
