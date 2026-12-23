"""Every model call in Hani goes through this module: routing, retries, failover, structured output, logging."""

import asyncio
import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TypeVar

import openai
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam
from pydantic import BaseModel, ValidationError

from hani_api.ai.routing import ROUTES, ProviderName, Purpose, Route

T = TypeVar("T", bound=BaseModel)
Messages = Sequence[ChatCompletionMessageParam]

MAX_ATTEMPTS = 3
BASE_DELAY_S = 1.0
MAX_DELAY_S = 20.0


@dataclass(frozen=True)
class RunRecord:
    purpose: Purpose
    provider: ProviderName
    model: str
    latency_ms: int
    ok: bool
    user_id: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    error: str | None = None


Recorder = Callable[[RunRecord], Awaitable[None]]


async def _ignore(_: RunRecord) -> None:
    return None


class GatewayError(Exception):
    """Every candidate model for a purpose failed."""


class SchemaError(Exception):
    """The model kept returning output that does not match the requested schema."""


def _retry_after(error: Exception) -> float | None:
    if isinstance(error, openai.APIStatusError):
        hint = error.response.headers.get("retry-after")
        if hint and hint.replace(".", "", 1).isdigit():
            return float(hint)
    return None


def _retryable(error: Exception) -> bool:
    # A provider asking for a longer wait than we allow (a spent daily quota) won't recover in time:
    # retrying only burns the learner's seconds, so fall over to the next model at once.
    wait = _retry_after(error)
    if wait is not None and wait > MAX_DELAY_S:
        return False
    # Rate limits, timeouts and provider outages pass; a bad request will fail the same way again.
    if isinstance(error, openai.RateLimitError | openai.APIConnectionError):
        return True
    return isinstance(error, openai.APIStatusError) and error.status_code >= 500


def _delay(error: Exception, attempt: int) -> float:
    wait = _retry_after(error)
    if wait is not None:
        return min(wait, MAX_DELAY_S)
    return min(BASE_DELAY_S * 2**attempt, MAX_DELAY_S)


def _extra(
    route: Route, response_format: dict[str, object] | None
) -> dict[str, object]:
    extra: dict[str, object] = {}
    if response_format:
        extra["response_format"] = response_format
    if route.reasoning_effort:
        extra["reasoning_effort"] = route.reasoning_effort
    return extra


def _schema_rejected(error: openai.BadRequestError) -> bool:
    """Providers that enforce JSON schemas themselves return 400 when the model's output breaks them."""
    text = str(error).lower()
    return "json_validate_failed" in text or "failed to validate json" in text


def _describe(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"[:500]


class Gateway:
    def __init__(
        self,
        clients: Mapping[ProviderName, AsyncOpenAI],
        routes: Mapping[Purpose, Sequence[Route]] = ROUTES,
        recorder: Recorder = _ignore,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._clients = clients
        self._routes = routes
        self._record = recorder
        self._sleep = sleep

    def _candidates(self, purpose: Purpose) -> list[Route]:
        candidates = [r for r in self._routes[purpose] if r.provider in self._clients]
        if not candidates:
            raise GatewayError(f"No configured provider for {purpose}")
        return candidates

    async def _create(
        self,
        route: Route,
        messages: Messages,
        purpose: Purpose,
        user_id: str | None,
        response_format: dict[str, object] | None = None,
    ) -> str:
        """One route, retried on transient errors; every attempt is recorded."""
        client = self._clients[route.provider]
        for attempt in range(MAX_ATTEMPTS):
            started = time.perf_counter()
            try:
                response = await client.chat.completions.create(
                    model=route.model,
                    messages=list(messages),
                    temperature=route.temperature,
                    max_completion_tokens=route.max_tokens,
                    # Provider-specific fields go in the body as-is; the SDK's typed overloads don't model them.
                    extra_body=_extra(route, response_format),
                )
            except openai.OpenAIError as error:
                await self._record(
                    RunRecord(
                        purpose,
                        route.provider,
                        route.model,
                        int((time.perf_counter() - started) * 1000),
                        ok=False,
                        user_id=user_id,
                        error=_describe(error),
                    )
                )
                if not _retryable(error) or attempt == MAX_ATTEMPTS - 1:
                    raise
                await self._sleep(_delay(error, attempt))
                continue
            usage = response.usage
            await self._record(
                RunRecord(
                    purpose,
                    route.provider,
                    route.model,
                    int((time.perf_counter() - started) * 1000),
                    ok=True,
                    user_id=user_id,
                    input_tokens=usage.prompt_tokens if usage else None,
                    output_tokens=usage.completion_tokens if usage else None,
                )
            )
            return response.choices[0].message.content or ""
        raise AssertionError("unreachable")

    async def complete(
        self, purpose: Purpose, messages: Messages, *, user_id: str | None = None
    ) -> str:
        errors: list[str] = []
        for route in self._candidates(purpose):
            try:
                return await self._create(route, messages, purpose, user_id)
            except openai.OpenAIError as error:
                errors.append(f"{route.provider}/{route.model}: {_describe(error)}")
        raise GatewayError("; ".join(errors))

    async def structured(
        self,
        purpose: Purpose,
        messages: Messages,
        schema: type[T],
        *,
        user_id: str | None = None,
    ) -> T:
        """Ask for JSON matching `schema`; one repair turn per route before moving on."""
        response_format: dict[str, object] = {
            "type": "json_schema",
            "json_schema": {
                "name": schema.__name__,
                "schema": schema.model_json_schema(),
            },
        }
        errors: list[str] = []
        for route in self._candidates(purpose):
            turn: list[ChatCompletionMessageParam] = list(messages)
            for _ in range(2):
                try:
                    raw = await self._create(
                        route, turn, purpose, user_id, response_format
                    )
                except openai.BadRequestError as error:
                    errors.append(f"{route.provider}/{route.model}: {_describe(error)}")
                    if not _schema_rejected(error):
                        break
                    # The provider checked the JSON and refused it: a model slip, so ask again.
                    turn += [
                        {
                            "role": "user",
                            "content": "Your last reply was not valid JSON for the schema. "
                            "Reply again with JSON that matches it exactly.",
                        }
                    ]
                    continue
                except openai.OpenAIError as error:
                    errors.append(f"{route.provider}/{route.model}: {_describe(error)}")
                    break
                try:
                    return schema.model_validate_json(raw)
                except ValidationError as invalid:
                    # Showing the model its own mistake fixes most schema slips in one turn.
                    turn += [
                        {"role": "assistant", "content": raw},
                        {
                            "role": "user",
                            "content": "That JSON does not match the schema: "
                            f"{json.dumps(invalid.errors(include_url=False), default=str)[:1500]}"
                            " Reply with corrected JSON only.",
                        },
                    ]
                    errors.append(f"{route.provider}/{route.model}: invalid JSON")
        raise SchemaError("; ".join(errors))

    async def stream(
        self, purpose: Purpose, messages: Messages, *, user_id: str | None = None
    ) -> AsyncIterator[str]:
        """Stream text. Failover happens only before the first token: two models never share one answer."""
        errors: list[str] = []
        for route in self._candidates(purpose):
            client = self._clients[route.provider]
            started = time.perf_counter()
            try:
                chunks = await client.chat.completions.create(
                    model=route.model,
                    messages=list(messages),
                    temperature=route.temperature,
                    max_completion_tokens=route.max_tokens,
                    stream=True,
                    stream_options={"include_usage": True},
                    extra_body=_extra(route, None),
                )
                iterator = aiter(chunks)
                first = await self._next_text(iterator)
            except openai.OpenAIError as error:
                errors.append(f"{route.provider}/{route.model}: {_describe(error)}")
                await self._record(
                    RunRecord(
                        purpose,
                        route.provider,
                        route.model,
                        int((time.perf_counter() - started) * 1000),
                        ok=False,
                        user_id=user_id,
                        error=_describe(error),
                    )
                )
                continue

            usage_in: int | None = None
            usage_out: int | None = None
            try:
                if first:
                    yield first
                async for chunk in iterator:
                    if chunk.usage:
                        usage_in, usage_out = (
                            chunk.usage.prompt_tokens,
                            chunk.usage.completion_tokens,
                        )
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
            except openai.OpenAIError as error:
                await self._record(
                    RunRecord(
                        purpose,
                        route.provider,
                        route.model,
                        int((time.perf_counter() - started) * 1000),
                        ok=False,
                        user_id=user_id,
                        error=_describe(error),
                    )
                )
                raise
            await self._record(
                RunRecord(
                    purpose,
                    route.provider,
                    route.model,
                    int((time.perf_counter() - started) * 1000),
                    ok=True,
                    user_id=user_id,
                    input_tokens=usage_in,
                    output_tokens=usage_out,
                )
            )
            return
        raise GatewayError("; ".join(errors))

    @staticmethod
    async def _next_text(iterator: AsyncIterator[object]) -> str:
        """Read until the first non-empty text chunk, so a provider that fails late in setup still fails over."""
        async for chunk in iterator:
            choices = getattr(chunk, "choices", None)
            if choices and choices[0].delta.content:
                return str(choices[0].delta.content)
        return ""


def build_clients(
    groq_api_key: str | None, gemini_api_key: str | None
) -> dict[ProviderName, AsyncOpenAI]:
    """Both providers speak the OpenAI wire format, so one SDK covers them; retries are ours, not the SDK's."""
    clients: dict[ProviderName, AsyncOpenAI] = {}
    if groq_api_key:
        clients[ProviderName.GROQ] = AsyncOpenAI(
            api_key=groq_api_key,
            base_url="https://api.groq.com/openai/v1",
            max_retries=0,
            timeout=60,
        )
    if gemini_api_key:
        clients[ProviderName.GEMINI] = AsyncOpenAI(
            api_key=gemini_api_key,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            max_retries=0,
            timeout=60,
        )
    return clients
