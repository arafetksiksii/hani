"""Imports every module's models so Alembic sees all tables. Add a line here for each new module."""

from hani_api.core.models import Base
from hani_api.modules.ai_runs import models as ai_runs  # noqa: F401
from hani_api.modules.conversations import models as conversations  # noqa: F401
from hani_api.modules.memory import models as memory  # noqa: F401
from hani_api.modules.users import models as users  # noqa: F401

__all__ = ["Base"]
