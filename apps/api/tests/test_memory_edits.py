import pytest

from hani_api.modules.memory.edits import (
    AddLine,
    EditRejected,
    RemoveLine,
    UpdateLine,
    apply_edit,
)
from hani_api.modules.memory.layout import LayoutError, empty_file

PY = "subjects/python.md"


def test_a_new_file_starts_from_its_template() -> None:
    assert empty_file(PY) == "# Python\n\n## Knows\n\n## Struggles\n\n## Next\n"


def test_add_lands_under_the_right_section() -> None:
    content = apply_edit(
        None, AddLine(op="add", path=PY, section="Struggles", line="Decorators")
    )
    content = apply_edit(
        content, AddLine(op="add", path=PY, section="Knows", line="List comprehensions")
    )
    assert content == (
        "# Python\n\n## Knows\n- List comprehensions\n\n## Struggles\n- Decorators\n\n## Next\n"
    )


def test_update_and_remove_change_exactly_one_line() -> None:
    content = apply_edit(
        None, AddLine(op="add", path=PY, section="Struggles", line="Decorators")
    )
    content = apply_edit(
        content,
        UpdateLine(
            op="update", path=PY, old="Decorators", new="Decorators with arguments"
        ),
    )
    assert "- Decorators with arguments" in content
    content = apply_edit(
        content, RemoveLine(op="remove", path=PY, old="- Decorators with arguments")
    )
    assert "Decorators" not in content


def test_an_invented_line_is_rejected() -> None:
    with pytest.raises(EditRejected, match="line not found"):
        apply_edit(
            None,
            UpdateLine(op="update", path=PY, old="Generators", new="Knows generators"),
        )


def test_a_duplicate_fact_is_rejected() -> None:
    content = apply_edit(
        None, AddLine(op="add", path=PY, section="Knows", line="Loops")
    )
    with pytest.raises(EditRejected, match="already remembered"):
        apply_edit(content, AddLine(op="add", path=PY, section="Knows", line="- Loops"))


def test_an_unknown_section_is_rejected() -> None:
    with pytest.raises(EditRejected, match="no section"):
        apply_edit(None, AddLine(op="add", path=PY, section="Hobbies", line="Chess"))


@pytest.mark.parametrize(
    "path", ["secrets.md", "subjects/../profile.md", "subjects/Python.md", "notes/x.md"]
)
def test_paths_outside_the_layout_are_rejected(path: str) -> None:
    with pytest.raises(LayoutError):
        apply_edit(None, AddLine(op="add", path=path, section="Knows", line="x y"))
