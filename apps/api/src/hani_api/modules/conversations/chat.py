"""Talking to Hani: a turn streams over SSE, then memory extraction runs once the learner has the reply."""

import logging
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import openai
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.sse import EventSourceResponse, ServerSentEvent
from openai.types.chat import ChatCompletionMessageParam
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from hani_api.ai.gateway import Gateway, GatewayError
from hani_api.ai.live import get_gateway
from hani_api.ai.routing import Purpose
from hani_api.core.db import SessionLocal
from hani_api.modules.conversations.models import Conversation, Message, Role
from hani_api.modules.conversations.prompt import HISTORY_MESSAGES, build_messages
from hani_api.modules.memory.extraction import extract_and_remember
from hani_api.modules.memory.store import read_files
from hani_api.modules.users.auth import CurrentUser

log = logging.getLogger("hani.chat")
router = APIRouter(prefix="/conversations", tags=["chat"])

TITLE_CHARS = 80


class NewMessage(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


async def owned_conversation(conversation_id: UUID, user_id: CurrentUser) -> UUID:
    async with SessionLocal() as session:
        found = await session.scalar(
            select(Conversation.id).where(
                Conversation.id == conversation_id, Conversation.user_id == user_id
            )
        )
    if found is None:
        raise HTTPException(404, "No such conversation.")
    return found


OwnedConversation = Annotated[UUID, Depends(owned_conversation)]
GatewayDep = Annotated[Gateway, Depends(get_gateway)]


@router.post("", status_code=201)
async def create_conversation(user_id: CurrentUser) -> dict[str, UUID]:
    async with SessionLocal() as session:
        conversation = Conversation(user_id=user_id)
        session.add(conversation)
        await session.commit()
    return {"id": conversation.id}


async def _start_turn(
    user_id: str, conversation_id: UUID, text: str
) -> list[ChatCompletionMessageParam]:
    """Read history and memory, store the learner's message. The session closes before the model runs."""
    async with SessionLocal() as session:
        rows = await session.execute(
            select(Message.role, Message.content)
            .where(
                Message.conversation_id == conversation_id, Message.user_id == user_id
            )
            .order_by(Message.created_at.desc())
            .limit(HISTORY_MESSAGES)
        )
        history = list(reversed(rows.tuples().all()))
        files = await read_files(session, user_id)
        # A retry after a failed reply resends the same unanswered message: keep the one stored.
        if history and history[-1] == (Role.USER, text):
            history.pop()
        else:
            session.add(
                Message(
                    conversation_id=conversation_id,
                    user_id=user_id,
                    role=Role.USER,
                    content=text,
                )
            )
        await session.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id, Conversation.user_id == user_id)
            .values(
                updated_at=func.now(),
                title=func.coalesce(Conversation.title, text[:TITLE_CHARS]),
            )
        )
        await session.commit()
    return build_messages(files, history, text, datetime.now(UTC).date())


async def _save_reply(user_id: str, conversation_id: UUID, reply: str) -> UUID:
    async with SessionLocal() as session:
        message = Message(
            conversation_id=conversation_id,
            user_id=user_id,
            role=Role.ASSISTANT,
            content=reply,
        )
        session.add(message)
        await session.commit()
    return message.id


async def remember(
    gateway: Gateway, user_id: str, conversation_id: UUID, text: str, reply: str
) -> None:
    """Runs after the response is sent, so a slow or failed extraction never reaches the learner."""
    started = time.perf_counter()
    try:
        async with SessionLocal() as session:
            update_, result = await extract_and_remember(
                session,
                gateway,
                user_id,
                [("user", text), ("assistant", reply)],
                conversation_id,
            )
            await session.commit()
    except Exception:
        # Background work has no caller to raise to; the log is where it surfaces.
        log.exception(
            "[chat] memory extraction failed for conversation %s", conversation_id
        )
        return
    log.info(
        "[chat] memory: %d applied, %d rejected in %.1fs (%s)",
        len(result.applied),
        len(result.rejected),
        time.perf_counter() - started,
        update_.reasoning,
    )
    for edit, reason in result.rejected:
        log.warning(
            "[chat] memory edit rejected: %s (%s)", edit.model_dump_json(), reason
        )


@router.post("/{conversation_id}/messages", response_class=EventSourceResponse)
async def send_message(
    conversation_id: OwnedConversation,
    body: NewMessage,
    user_id: CurrentUser,
    gateway: GatewayDep,
    background: BackgroundTasks,
) -> AsyncIterator[ServerSentEvent]:
    """Events: `token` (text), then `done` ({message_id}) or `error` ({message})."""
    started = time.perf_counter()
    messages = await _start_turn(user_id, conversation_id, body.text)
    parts: list[str] = []
    try:
        async for text in gateway.stream(Purpose.CHAT, messages, user_id=user_id):
            parts.append(text)
            yield ServerSentEvent(event="token", data=text)
    except (GatewayError, openai.OpenAIError):
        # ponytail: a reply cut off mid-stream is dropped, not saved; keep partials if learners need them.
        log.exception("[chat] reply failed for conversation %s", conversation_id)
        yield ServerSentEvent(
            event="error",
            data={"message": "Hani could not answer just now. Try again in a moment."},
        )
        return
    reply = "".join(parts)
    message_id = await _save_reply(user_id, conversation_id, reply)
    background.add_task(remember, gateway, user_id, conversation_id, body.text, reply)
    log.info(
        "[chat] reply %s: %d chars in %.1fs",
        message_id,
        len(reply),
        time.perf_counter() - started,
    )
    yield ServerSentEvent(event="done", data={"message_id": str(message_id)})


class ConversationOut(BaseModel):
    id: UUID
    title: str | None
    updated_at: datetime


class MessageOut(BaseModel):
    id: UUID
    role: Role
    content: str
    created_at: datetime


LIST_LIMIT = 50


@router.get("")
async def list_conversations(user_id: CurrentUser) -> list[ConversationOut]:
    async with SessionLocal() as session:
        rows = await session.scalars(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
            .limit(LIST_LIMIT)
        )
        return [ConversationOut.model_validate(c, from_attributes=True) for c in rows]


@router.get("/{conversation_id}/messages")
async def list_messages(
    conversation_id: OwnedConversation, user_id: CurrentUser
) -> list[MessageOut]:
    async with SessionLocal() as session:
        rows = await session.scalars(
            select(Message)
            .where(
                Message.conversation_id == conversation_id, Message.user_id == user_id
            )
            .order_by(Message.created_at)
        )
        return [MessageOut.model_validate(m, from_attributes=True) for m in rows]


@router.delete("/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: OwnedConversation, user_id: CurrentUser
) -> None:
    # Messages cascade; what memory learned from them stays until the learner edits it.
    async with SessionLocal() as session:
        conversation = await session.get(Conversation, conversation_id)
        if conversation is not None and conversation.user_id == user_id:
            await session.delete(conversation)
            await session.commit()
