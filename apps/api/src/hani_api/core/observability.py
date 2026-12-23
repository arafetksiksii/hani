"""Logs, request ids and error tracking: enough to follow one learner's request from HTTP to model and back."""

import json
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar

import sentry_sdk
from fastapi import Request, Response

request_id: ContextVar[str] = ContextVar("request_id", default="-")
log = logging.getLogger("hani.http")


class JsonFormatter(logging.Formatter):
    """One JSON object per line, so a log platform can filter by request id, level or logger."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id.get(),
            "message": record.getMessage(),
        }
        if record.exc_info:
            entry["error"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def setup(environment: str, sentry_dsn: str | None) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    if sentry_dsn:
        # Errors only: traces would cost quota and the ai_runs table already times every model call.
        sentry_sdk.init(dsn=sentry_dsn, environment=environment)


async def track_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    # A caller's id is kept so a frontend log and ours can be matched; otherwise we make one.
    rid = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex[:16]
    request_id.set(rid)
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["x-request-id"] = rid
    if request.url.path != "/health":
        log.info(
            "%s %s %d %dms",
            request.method,
            request.url.path,
            response.status_code,
            (time.perf_counter() - started) * 1000,
        )
    return response
