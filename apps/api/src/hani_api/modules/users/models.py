from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from hani_api.core.models import Base, CreatedMixin


class User(CreatedMixin, Base):
    """A learner. The id is the subject of the sign-in token, so the API never stores passwords."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    # Some providers leave email out of the token; the id alone identifies the learner.
    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    display_name: Mapped[str | None] = mapped_column(String(120))
