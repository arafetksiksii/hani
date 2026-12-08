import logging

from hani_api.ai.gateway import RunRecord
from hani_api.core.db import SessionLocal
from hani_api.modules.ai_runs.models import AiRun, RunStatus

log = logging.getLogger("hani.ai")


async def record_run(run: RunRecord) -> None:
    """Writes in its own session so a logged call survives the caller's transaction rolling back."""
    try:
        async with SessionLocal() as session:
            session.add(
                AiRun(
                    user_id=run.user_id,
                    purpose=run.purpose,
                    provider=run.provider,
                    model=run.model,
                    input_tokens=run.input_tokens,
                    output_tokens=run.output_tokens,
                    latency_ms=run.latency_ms,
                    status=RunStatus.OK if run.ok else RunStatus.ERROR,
                    error=run.error,
                )
            )
            await session.commit()
    except Exception:
        # Losing one log row must never fail the learner's request.
        log.exception("[ai] could not record run for %s", run.purpose)
