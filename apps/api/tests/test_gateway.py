"""The gateway's rules, with fake providers: no network, no model."""

from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any, cast

import httpx
import openai
import pytest
from openai import AsyncOpenAI
from pydantic import BaseModel

from hani_api.ai.gateway import Gateway, GatewayError, RunRecord, SchemaError
from hani_api.ai.routing import ProviderName, Purpose, Route

pytestmark = pytest.mark.asyncio

ROUTES = {
    p: (
        Route(ProviderName.GROQ, "big", 0.0, 100),
        Route(ProviderName.GEMINI, "backup", 0.0, 100),
    )
    for p in Purpose
}
MESSAGES = [{"role": "user", "content": "hi"}]


def _error(status: int, retry_after: str | None = None) -> openai.APIStatusError:
    headers = {"retry-after": retry_after} if retry_after else {}
    response = httpx.Response(
        status, headers=headers, request=httpx.Request("POST", "http://x")
    )
    kinds: dict[int, type[openai.APIStatusError]] = {
        429: openai.RateLimitError,
        400: openai.BadRequestError,
        500: openai.InternalServerError,
    }
    return kinds[status]("boom", response=response, body=None)


def _reply(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=SimpleNamespace(prompt_tokens=3, completion_tokens=4),
    )


def _chunk(text: str | None, usage: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(delta=SimpleNamespace(content=text))]
        if text is not None
        else [],
        usage=SimpleNamespace(prompt_tokens=3, completion_tokens=4) if usage else None,
    )


class FakeClient:
    """Plays back a script: each item is a reply, an exception, or a list of stream chunks."""

    def __init__(self, *script: Any) -> None:
        self.script = list(script)
        self.calls: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        if isinstance(step, list):
            return self._stream(step)
        return step

    @staticmethod
    async def _stream(items: list[Any]) -> AsyncIterator[Any]:
        for item in items:
            if isinstance(item, Exception):
                raise item
            yield item


def _gateway(
    groq: FakeClient, gemini: FakeClient | None = None
) -> tuple[Gateway, list[RunRecord]]:
    runs: list[RunRecord] = []

    async def record(run: RunRecord) -> None:
        runs.append(run)

    async def no_sleep(_: float) -> None:
        return None

    clients = {ProviderName.GROQ: groq}
    if gemini:
        clients[ProviderName.GEMINI] = gemini
    return Gateway(
        cast(dict[ProviderName, AsyncOpenAI], clients), ROUTES, record, no_sleep
    ), runs


async def test_retries_a_rate_limit_on_the_same_model() -> None:
    groq = FakeClient(_error(429), _reply("hello"))
    gateway, runs = _gateway(groq)
    assert await gateway.complete(Purpose.CHAT, MESSAGES) == "hello"
    assert [r.ok for r in runs] == [False, True]


async def test_bad_request_is_not_retried_but_falls_over() -> None:
    groq = FakeClient(_error(400))
    gemini = FakeClient(_reply("from backup"))
    gateway, runs = _gateway(groq, gemini)
    assert await gateway.complete(Purpose.CHAT, MESSAGES) == "from backup"
    assert len(groq.calls) == 1
    assert [r.provider for r in runs] == [ProviderName.GROQ, ProviderName.GEMINI]


async def test_raises_when_every_route_fails() -> None:
    gateway, _ = _gateway(FakeClient(_error(500), _error(500), _error(500)))
    with pytest.raises(GatewayError):
        await gateway.complete(Purpose.CHAT, MESSAGES)


class Fact(BaseModel):
    subject: str
    confidence: float


async def test_structured_output_repairs_invalid_json_once() -> None:
    groq = FakeClient(
        _reply('{"subject": "python"}'),
        _reply('{"subject": "python", "confidence": 0.9}'),
    )
    gateway, _ = _gateway(groq)
    fact = await gateway.structured(Purpose.EXTRACT_MEMORY, MESSAGES, Fact)
    assert fact == Fact(subject="python", confidence=0.9)
    repair = groq.calls[1]["messages"][-1]["content"]
    assert "does not match the schema" in repair


async def test_structured_output_gives_up_after_the_repair_turn() -> None:
    gateway, _ = _gateway(FakeClient(_reply("{}"), _reply("{}")))
    with pytest.raises(SchemaError):
        await gateway.structured(Purpose.EXTRACT_MEMORY, MESSAGES, Fact)


async def test_stream_falls_over_before_the_first_token() -> None:
    groq = FakeClient([_error(500)])
    gemini = FakeClient([_chunk("Hel"), _chunk("lo"), _chunk(None, usage=True)])
    gateway, runs = _gateway(groq, gemini)
    text = "".join([t async for t in gateway.stream(Purpose.CHAT, MESSAGES)])
    assert text == "Hello"
    assert runs[-1].ok and runs[-1].output_tokens == 4


async def test_stream_never_switches_model_after_text_was_sent() -> None:
    groq = FakeClient([_chunk("Half an"), _error(500)])
    gemini = FakeClient([_chunk("other answer")])
    gateway, _ = _gateway(groq, gemini)
    received: list[str] = []
    with pytest.raises(openai.InternalServerError):
        async for token in gateway.stream(Purpose.CHAT, MESSAGES):
            received.append(token)
    assert received == ["Half an"]
    assert gemini.calls == []


async def test_a_bug_in_our_code_is_not_hidden_by_failover() -> None:
    groq = FakeClient(TypeError("our bug"))
    gemini = FakeClient(_reply("should not be used"))
    gateway, _ = _gateway(groq, gemini)
    with pytest.raises(TypeError):
        await gateway.complete(Purpose.CHAT, MESSAGES)
    assert gemini.calls == []


def _schema_400() -> openai.BadRequestError:
    response = httpx.Response(400, request=httpx.Request("POST", "http://x"))
    return openai.BadRequestError(
        "Error code: 400 - Failed to validate JSON", response=response, body=None
    )


async def test_provider_side_json_rejection_gets_a_repair_turn() -> None:
    groq = FakeClient(_schema_400(), _reply('{"subject": "python", "confidence": 1}'))
    gateway, _ = _gateway(groq)
    fact = await gateway.structured(Purpose.EXTRACT_MEMORY, MESSAGES, Fact)
    assert fact.subject == "python"
    assert "not valid JSON" in groq.calls[1]["messages"][-1]["content"]


async def test_a_spent_quota_falls_over_at_once_instead_of_retrying() -> None:
    groq = FakeClient(_error(429, retry_after="140"))
    gemini = FakeClient(_reply("from backup"))
    gateway, _ = _gateway(groq, gemini)
    assert await gateway.complete(Purpose.CHAT, MESSAGES) == "from backup"
    assert len(groq.calls) == 1
