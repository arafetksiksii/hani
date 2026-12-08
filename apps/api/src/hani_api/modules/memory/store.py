"""Reads and writes memory files; every write leaves a revision."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hani_api.modules.memory.edits import (
    AddLine,
    EditRejected,
    RemoveLine,
    UpdateLine,
    apply_edit,
)
from hani_api.modules.memory.layout import CORE_FILES, LayoutError
from hani_api.modules.memory.models import Author, MemoryFile, MemoryRevision, Source


@dataclass(frozen=True)
class AppliedEdits:
    applied: list[AddLine | UpdateLine | RemoveLine]
    rejected: list[tuple[AddLine | UpdateLine | RemoveLine, str]]


async def read_files(
    session: AsyncSession, user_id: str, paths: Sequence[str] | None = None
) -> dict[str, str]:
    query = select(MemoryFile.path, MemoryFile.content).where(
        MemoryFile.user_id == user_id
    )
    if paths is not None:
        query = query.where(MemoryFile.path.in_(paths))
    rows = await session.execute(query.order_by(MemoryFile.path))
    return {path: content for path, content in rows.tuples()}


async def list_paths(session: AsyncSession, user_id: str) -> list[str]:
    rows = await session.execute(
        select(MemoryFile.path)
        .where(MemoryFile.user_id == user_id)
        .order_by(MemoryFile.path)
    )
    return list(rows.scalars())


async def recall_context(
    session: AsyncSession, user_id: str, topic_paths: Sequence[str] = ()
) -> dict[str, str]:
    """Core files always, plus the topic files a turn is about."""
    return await read_files(session, user_id, [*CORE_FILES, *topic_paths])


async def apply_edits(
    session: AsyncSession,
    user_id: str,
    edits: Sequence[AddLine | UpdateLine | RemoveLine],
    *,
    author: Author,
    source: Source,
    source_id: UUID | None,
    reason: str,
) -> AppliedEdits:
    """Apply what fits, reject what doesn't, and write one revision per changed file."""
    paths = sorted({e.path for e in edits})
    existing = {
        f.path: f
        for f in (
            await session.scalars(
                select(MemoryFile)
                .where(MemoryFile.user_id == user_id, MemoryFile.path.in_(paths))
                .with_for_update()  # two extraction passes on one user must not interleave
            )
        )
    }
    before = {p: (existing[p].content if p in existing else None) for p in paths}
    after = dict(before)
    applied: list[AddLine | UpdateLine | RemoveLine] = []
    rejected: list[tuple[AddLine | UpdateLine | RemoveLine, str]] = []

    for edit in edits:
        try:
            after[edit.path] = apply_edit(after[edit.path], edit)
            applied.append(edit)
        except (EditRejected, LayoutError) as error:
            rejected.append((edit, str(error)))

    for path in paths:
        new = after[path]
        if new is None or new == before[path]:
            continue
        file = existing.get(path)
        if file is None:
            file = MemoryFile(user_id=user_id, path=path, content=new)
            session.add(file)
            await session.flush()
        else:
            file.content = new
        session.add(
            MemoryRevision(
                file_id=file.id,
                user_id=user_id,
                author=author,
                source=source,
                source_id=source_id,
                reason=reason[:500],
                before=before[path] or "",
                after=new,
            )
        )
    return AppliedEdits(applied, rejected)


async def revert(session: AsyncSession, user_id: str, revision_id: UUID) -> None:
    """Undo one revision by writing its `before` back, as a new revision: history is never rewritten."""
    revision = await session.scalar(
        select(MemoryRevision).where(
            MemoryRevision.id == revision_id, MemoryRevision.user_id == user_id
        )
    )
    if revision is None:
        raise LookupError("revision not found")
    file = await session.get(MemoryFile, revision.file_id, with_for_update=True)
    if file is None:
        raise LookupError("file not found")
    session.add(
        MemoryRevision(
            file_id=file.id,
            user_id=user_id,
            author=Author.USER,
            source=Source.MANUAL,
            source_id=revision.id,
            reason=f"Reverted: {revision.reason}"[:500],
            before=file.content,
            after=revision.before,
        )
    )
    file.content = revision.before
