import enum
from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from hani_api.core.models import Base, CreatedMixin, IdMixin, pg_enum


class Author(enum.StrEnum):
    HANI = "hani"
    USER = "user"


class Source(enum.StrEnum):
    CONVERSATION = "conversation"
    QUIZ = "quiz"
    DOCUMENT = "document"
    MANUAL = "manual"
    CONSOLIDATION = "consolidation"


class MemoryFile(IdMixin, CreatedMixin, Base):
    """One Markdown file of a learner's memory; see docs/adr/0001-markdown-memory.md."""

    __tablename__ = "memory_files"
    __table_args__ = (UniqueConstraint("user_id", "path"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    path: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class MemoryRevision(IdMixin, CreatedMixin, Base):
    """One change to a memory file: the git commit of Hani's memory."""

    __tablename__ = "memory_revisions"
    __table_args__ = (Index(None, "file_id", "created_at"),)

    file_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_files.id", ondelete="CASCADE")
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    author: Mapped[Author] = mapped_column(pg_enum(Author, "memory_author"))
    source: Mapped[Source] = mapped_column(pg_enum(Source, "memory_source"))
    # Which conversation, quiz or document caused the change, so every note can be traced back.
    source_id: Mapped[UUID | None]
    reason: Mapped[str] = mapped_column(String(500))
    before: Mapped[str] = mapped_column(Text)
    after: Mapped[str] = mapped_column(Text)
