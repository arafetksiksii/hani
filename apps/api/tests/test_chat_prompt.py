from datetime import date

from hani_api.modules.conversations.models import Role
from hani_api.modules.conversations.prompt import (
    HISTORY_MESSAGES,
    build_messages,
    select_memory,
)
from hani_api.modules.memory.layout import empty_file

TODAY = date(2026, 12, 9)
GOALS = "# Goals\n\n## Goals\n- Become a data analyst\n"


def _system(files: dict[str, str]) -> str:
    return str(build_messages(files, [], "hi", TODAY)[0]["content"])


def test_memory_is_fenced_inside_the_system_message() -> None:
    system = _system({"goals.md": GOALS})
    assert "<learner_memory>\n# Goals" in system
    assert "Become a data analyst" in system
    assert "Wednesday 09 December 2026" in system


def test_a_learner_with_no_memory_is_told_apart() -> None:
    system = _system({"profile.md": empty_file("profile.md")})
    assert "<learner_memory>" not in system
    assert "no memory of this learner yet" in system


def test_core_files_survive_the_budget_and_topics_fill_what_is_left() -> None:
    big = "# X\n\n## Knows\n- " + "x" * 500 + "\n"
    files = {"goals.md": GOALS, "subjects/a.md": big, "subjects/b.md": big}
    shown = "# Subject: " + big[2:]
    kept = select_memory(files, budget=len(GOALS) + len(shown))
    assert kept == [GOALS, shown]


def test_a_topic_file_says_what_kind_it_is() -> None:
    project = "# Lecture Bot\n\n## About\n- Telegram bot\n"
    system = _system({"projects/lecture-bot.md": project})
    assert "# Their project: Lecture Bot" in system
    assert "projects/" not in system


def test_only_recent_history_is_sent_and_the_new_message_comes_last() -> None:
    history = [
        (Role.USER if i % 2 == 0 else Role.ASSISTANT, f"m{i}") for i in range(30)
    ]
    messages = build_messages({}, history, "now", TODAY)
    assert len(messages) == 1 + HISTORY_MESSAGES + 1
    assert messages[1] == {"role": "user", "content": "m10"}
    assert messages[-2] == {"role": "assistant", "content": "m29"}
    assert messages[-1] == {"role": "user", "content": "now"}
