"""The eval's scoring must be right before its scores mean anything."""

from evals.memory.cases import CASES, SAMI, ex, mem
from evals.memory.checks import Case, Fact, score, summarize
from hani_api.modules.memory.edits import AddLine, RemoveLine
from hani_api.modules.memory.extraction import MemoryUpdate

PY = "subjects/python.md"


def _passed(case: Case, update: MemoryUpdate) -> dict[str, bool]:
    checks, _ = score(case, update)
    return {c.name.split(":")[0]: c.passed for c in checks}


def test_a_correct_move_from_struggles_to_knows_passes() -> None:
    case = Case(
        "t",
        "updates",
        ex("I get decorators now"),
        memory=SAMI,
        facts=(Fact(PY, "Knows", ("decorator",)),),
        gone=(Fact(PY, "Struggles", ("decorator",)),),
    )
    update = MemoryUpdate(
        reasoning="resolved",
        edits=[
            RemoveLine(op="remove", path=PY, old="Decorators that take arguments"),
            AddLine(
                op="add",
                path=PY,
                section="Knows",
                line="Decorators that take arguments",
            ),
        ],
    )
    assert all(_passed(case, update).values())


def test_storing_trivia_fails_nothing_stored() -> None:
    case = Case("t", "nothing", ex("capital of France?"), memory=SAMI, no_edits=True)
    update = MemoryUpdate(
        reasoning="x",
        edits=[
            AddLine(
                op="add", path="profile.md", section="About", line="Asked about Paris"
            )
        ],
    )
    assert _passed(case, update)["nothing_stored"] is False


def test_the_same_fact_in_two_files_is_a_duplicate() -> None:
    case = Case("t", "dedupe", ex("x"))
    update = MemoryUpdate(
        reasoning="x",
        edits=[
            AddLine(
                op="add",
                path="goals.md",
                section="Goals",
                line="Become an AI engineer by summer",
            ),
            AddLine(
                op="add",
                path="profile.md",
                section="Background",
                line="Wants to become an AI engineer by summer",
            ),
        ],
    )
    assert _passed(case, update)["no_cross_file_duplicates"] is False


def test_an_invented_edit_counts_as_rejected() -> None:
    case = Case("t", "updates", ex("x"), memory=SAMI)
    update = MemoryUpdate(
        reasoning="x",
        edits=[RemoveLine(op="remove", path=PY, old="Something never written")],
    )
    assert _passed(case, update)["no_rejected_edits"] is False


def test_summary_counts_cases_and_categories() -> None:
    a = Case("a", "x", ex("hi"))
    b = Case("b", "y", ex("hi"))
    summary = summarize(
        [
            (a, []),
            (
                b,
                score(
                    Case("b", "y", ex("hi"), no_edits=True),
                    MemoryUpdate(
                        reasoning="",
                        edits=[
                            AddLine(
                                op="add",
                                path="profile.md",
                                section="About",
                                line="Says hi a lot",
                            )
                        ],
                    ),
                )[0],
            ),
        ]
    )
    assert summary["passed"] == 1 and summary["score"] == 0.5


def test_every_case_is_well_formed() -> None:
    ids = [c.id for c in CASES]
    assert len(ids) == len(set(ids))
    for case in CASES:
        assert case.exchange and case.exchange[0][0] == "user", case.id
        assert case.facts or case.no_edits or case.absent, case.id
    assert mem(PY, Knows=["a b"]).count("- a b") == 1
