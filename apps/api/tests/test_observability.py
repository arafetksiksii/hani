import json
import logging

import pytest
from fastapi import HTTPException

from hani_api.core import observability
from hani_api.modules.ai_runs import router as ops


def test_a_log_line_is_json_with_the_request_id() -> None:
    observability.request_id.set("abc123")
    record = logging.LogRecord(
        "hani.chat", logging.INFO, __file__, 1, "reply %s", ("ok",), None
    )
    line = json.loads(observability.JsonFormatter().format(record))
    assert line["request_id"] == "abc123"
    assert line["message"] == "reply ok"


@pytest.mark.parametrize("token", [None, "wrong"])
def test_ops_endpoints_hide_without_the_token(
    monkeypatch: pytest.MonkeyPatch, token: str | None
) -> None:
    monkeypatch.setattr(
        ops, "get_settings", lambda: type("S", (), {"ops_token": "right"})()
    )
    with pytest.raises(HTTPException) as refused:
        ops.require_ops(token)
    assert refused.value.status_code == 404


def test_ops_endpoints_are_closed_when_no_token_is_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        ops, "get_settings", lambda: type("S", (), {"ops_token": None})()
    )
    with pytest.raises(HTTPException):
        ops.require_ops("")
