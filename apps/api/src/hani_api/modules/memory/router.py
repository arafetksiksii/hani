"""The learner's view of Hani's memory: read it, correct it, see every change, undo any of them."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from hani_api.core.db import SessionLocal
from hani_api.modules.memory.edits import Edit
from hani_api.modules.memory.layout import topic_title
from hani_api.modules.memory.models import Author, MemoryFile, MemoryRevision, Source
from hani_api.modules.memory.store import apply_edits, revert
from hani_api.modules.users.auth import CurrentUser

router = APIRouter(prefix="/memory", tags=["memory"])

HISTORY_LIMIT = 100


class FileOut(BaseModel):
    path: str
    title: str
    content: str
    updated_at: datetime


class RevisionOut(BaseModel):
    id: UUID
    path: str
    author: Author
    source: Source
    reason: str
    before: str
    after: str
    created_at: datetime


class EditsIn(BaseModel):
    edits: list[Edit] = Field(min_length=1, max_length=20)
    reason: str = Field(default="Edited by the learner", max_length=500)


class EditsOut(BaseModel):
    applied: int
    rejected: list[str]


@router.get("")
async def list_files(user_id: CurrentUser) -> list[FileOut]:
    async with SessionLocal() as session:
        rows = await session.scalars(
            select(MemoryFile)
            .where(MemoryFile.user_id == user_id)
            .order_by(MemoryFile.path)
        )
        return [
            FileOut(
                path=f.path,
                title=topic_title(f.path),
                content=f.content,
                updated_at=f.updated_at,
            )
            for f in rows
        ]


@router.post("/edits")
async def edit_memory(body: EditsIn, user_id: CurrentUser) -> EditsOut:
    """The same checked edits Hani makes, authored by the learner."""
    async with SessionLocal() as session:
        result = await apply_edits(
            session,
            user_id,
            body.edits,
            author=Author.USER,
            source=Source.MANUAL,
            source_id=None,
            reason=body.reason,
        )
        await session.commit()
    return EditsOut(
        applied=len(result.applied),
        rejected=[f"{edit.op} {edit.path}: {why}" for edit, why in result.rejected],
    )


@router.get("/revisions")
async def list_revisions(user_id: CurrentUser) -> list[RevisionOut]:
    async with SessionLocal() as session:
        rows = await session.execute(
            select(MemoryRevision, MemoryFile.path)
            .join(MemoryFile, MemoryFile.id == MemoryRevision.file_id)
            .where(MemoryRevision.user_id == user_id)
            .order_by(MemoryRevision.created_at.desc())
            .limit(HISTORY_LIMIT)
        )
        return [
            RevisionOut(
                id=r.id,
                path=path,
                author=r.author,
                source=r.source,
                reason=r.reason,
                before=r.before,
                after=r.after,
                created_at=r.created_at,
            )
            for r, path in rows.tuples()
        ]


@router.post("/revisions/{revision_id}/revert", status_code=204)
async def revert_revision(revision_id: UUID, user_id: CurrentUser) -> None:
    async with SessionLocal() as session:
        try:
            await revert(session, user_id, revision_id)
        except LookupError as error:
            raise HTTPException(404, "No such change.") from error
        await session.commit()
