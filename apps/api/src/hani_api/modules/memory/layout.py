"""The shape of a learner's memory: which files may exist and which sections each one has."""

import re

# Files every learner has; Hani reads them on every turn.
CORE_FILES: dict[str, tuple[str, ...]] = {
    "profile.md": ("About", "Background"),
    "goals.md": ("Goals", "Deadlines"),
    "preferences.md": ("How they like to learn",),
}

# One file per topic, created when the topic first comes up.
TOPIC_FOLDERS: dict[str, tuple[str, ...]] = {
    "subjects": ("Knows", "Struggles", "Next"),
    "mistakes": ("Recurring mistakes",),
    "projects": ("About", "Progress"),
}

MAX_FILE_CHARS = 6000  # Keeps any one file small enough to always fit in a prompt.
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+){0,5}$")


class LayoutError(ValueError):
    """A path or section outside the memory layout."""


def sections_for(path: str) -> tuple[str, ...]:
    if path in CORE_FILES:
        return CORE_FILES[path]
    folder, _, name = path.partition("/")
    if folder in TOPIC_FOLDERS and name.endswith(".md") and _SLUG.match(name[:-3]):
        return TOPIC_FOLDERS[folder]
    raise LayoutError(f"{path} is not a memory file")


def topic_title(path: str) -> str:
    name = path.rsplit("/", 1)[-1].removesuffix(".md")
    return name.replace("-", " ").title()


def empty_file(path: str) -> str:
    """A new file starts with its title and empty sections, so edits always have a place to land."""
    title = topic_title(path)
    return (
        "\n".join(
            [f"# {title}", ""] + [f"## {s}\n" for s in sections_for(path)]
        ).rstrip()
        + "\n"
    )
