from evals.chat.cases import CALIBRATION, CASES
from evals.chat.checks import Case, detect_language, rule_checks


def _failed(case: Case, reply: str) -> set[str]:
    return {c.name for c in rule_checks(case, reply) if not c.passed}


PLAIN = Case("x", "t", "hi")


def test_a_quiet_answer_passes() -> None:
    assert (
        _failed(PLAIN, "A list holds items in order, and you can change it.") == set()
    )


def test_announcing_memory_fails_unless_the_learner_asked() -> None:
    reply = "As you told me last week, you want to be a data analyst."
    assert "no_announcing" in _failed(PLAIN, reply)
    asked = Case("x", "t", "what do you know?", may_mention_memory=True)
    assert "no_announcing" not in _failed(asked, reply)


def test_talking_about_storage_fails() -> None:
    assert "no_storage_talk" in _failed(PLAIN, "Your goals.md says you want a job.")


def test_an_answer_label_fails() -> None:
    assert "no_answer_label" in _failed(PLAIN, "**Answer:** it is a list.")


def test_language_detection_ignores_code() -> None:
    assert (
        detect_language(
            "Une liste est modifiable, et un tuple ne l'est pas.\n```python\nx = [1]\n```"
        )
        == "fr"
    )
    assert detect_language("القائمة مرتبة ويمكن تعديلها") == "ar"
    assert detect_language("The list is ordered and you can change it.") == "en"


def test_cases_and_calibration_are_well_formed() -> None:
    ids = [c.id for c in CASES]
    assert len(ids) == len(set(ids))
    assert all(case_id in ids for case_id, _ in CALIBRATION)


def test_a_one_word_reply_is_not_judged_on_language() -> None:
    assert "language" not in _failed(PLAIN, "Tokyo.")


def test_a_provider_refusal_is_left_out_of_the_score() -> None:
    from evals.chat.checks import Check, summarize

    ok, refused = Case("a", "t", "hi"), Case("b", "t", "hi")
    summary = summarize(
        [(ok, [Check("x", True)]), (refused, [Check("model_call", False)])]
    )
    assert summary["score"] == 1.0
    assert summary["not_scored"] == ["b"]
