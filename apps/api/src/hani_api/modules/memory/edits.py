"""Memory changes as small, checked operations; see docs/adr/0002-memory-edits.md."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from hani_api.modules.memory.layout import MAX_FILE_CHARS, empty_file, sections_for

Line = Annotated[str, Field(min_length=2, max_length=300)]


class AddLine(BaseModel):
    op: Literal["add"]
    path: str
    section: str
    line: Line


class UpdateLine(BaseModel):
    op: Literal["update"]
    path: str
    old: Line
    new: Line


class RemoveLine(BaseModel):
    op: Literal["remove"]
    path: str
    old: Line


Edit = Annotated[AddLine | UpdateLine | RemoveLine, Field(discriminator="op")]


class EditRejected(ValueError):
    """The edit does not fit the file as it is; nothing was changed."""


def _bullet(text: str) -> str:
    text = text.strip().removeprefix("- ").strip()
    return f"- {text}"


def _find(lines: list[str], target: str) -> int:
    wanted = _bullet(target)
    matches = [i for i, line in enumerate(lines) if line.strip() == wanted]
    if not matches:
        # The model may only change what is really there; a missing line means it misremembered.
        raise EditRejected(f"line not found: {wanted!r}")
    return matches[0]


def apply_edit(content: str | None, edit: AddLine | UpdateLine | RemoveLine) -> str:
    """Return the new file content, or raise EditRejected. Pure: no database, no model."""
    sections = sections_for(edit.path)
    lines = (content or empty_file(edit.path)).splitlines()

    match edit:
        case AddLine():
            if edit.section not in sections:
                raise EditRejected(f"{edit.path} has no section {edit.section!r}")
            bullet = _bullet(edit.line)
            if any(line.strip() == bullet for line in lines):
                raise EditRejected(f"already remembered: {bullet!r}")
            header = lines.index(f"## {edit.section}")
            end = header + 1
            while end < len(lines) and not lines[end].startswith("## "):
                end += 1
            # Insert after the last bullet of the section, before any blank lines that separate sections.
            insert_at = end
            while insert_at > header + 1 and not lines[insert_at - 1].strip():
                insert_at -= 1
            lines.insert(insert_at, bullet)
        case UpdateLine():
            lines[_find(lines, edit.old)] = _bullet(edit.new)
        case RemoveLine():
            del lines[_find(lines, edit.old)]

    result = "\n".join(lines).rstrip() + "\n"
    if len(result) > MAX_FILE_CHARS:
        raise EditRejected(
            f"{edit.path} would exceed {MAX_FILE_CHARS} characters; consolidate first"
        )
    return result
