import enum

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from hani_api.core.models import Base, CreatedMixin, IdMixin, pg_enum


class RunStatus(enum.StrEnum):
    OK = "ok"
    ERROR = "error"


class AiRun(IdMixin, CreatedMixin, Base):
    """One model call: what it was for, which model answered, how long and how many tokens."""

    __tablename__ = "ai_runs"
    __table_args__ = (Index(None, "user_id", "created_at"),)

    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    purpose: Mapped[str] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(120))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int] = mapped_column(Integer)
    status: Mapped[RunStatus] = mapped_column(pg_enum(RunStatus, "ai_run_status"))
    error: Mapped[str | None] = mapped_column(Text)
