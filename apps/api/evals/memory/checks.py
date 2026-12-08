"""Scoring for the memory eval: plain code, so a score means the same thing every run."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from fnmatch import fnmatch

from hani_api.modules.memory.edits import EditRejected, apply_edit
from hani_api.modules.memory.extraction import MemoryUpdate
from hani_api.modules.memory.layout import LayoutError


@dataclass(frozen=True)
class Fact:
    """A bullet in `path` under `section` containing any of the keywords (case-insensitive)."""

    path: str
    section: str
    any_of: tuple[str, ...]


@dataclass(frozen=True)
class Case:
    id: str
    category: str
    exchange: tuple[tuple[str, str], ...]
    memory: dict[str, str] = field(default_factory=dict)
    facts: tuple[Fact, ...] = ()  # must be remembered
    gone: tuple[Fact, ...] = ()  # must no longer be in that section
    absent: tuple[str, ...] = ()  # must not appear in any new bullet
    no_edits: bool = False
    max_new_bullets: int = 8


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str = ""


def bullets(content: str) -> dict[str, list[str]]:
    """Section name -> bullet texts."""
    out: dict[str, list[str]] = {}
    section = ""
    for line in content.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            out.setdefault(section, [])
        elif line.startswith("- ") and section:
            out[section].append(line[2:].strip())
    return out


def apply_update(
    memory: dict[str, str], update: MemoryUpdate
) -> tuple[dict[str, str], list[str]]:
    files = dict(memory)
    rejected: list[str] = []
    for edit in update.edits:
        try:
            files[edit.path] = apply_edit(files.get(edit.path), edit)
        except (EditRejected, LayoutError) as error:
            rejected.append(f"{edit.op} {edit.path}: {error}")
    return files, rejected


def _all_bullets(files: dict[str, str]) -> list[tuple[str, str, str]]:
    return [
        (path, section, text)
        for path, content in files.items()
        for section, texts in bullets(content).items()
        for text in texts
    ]


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


def _similar(a: str, b: str) -> bool:
    wa, wb = _words(a), _words(b)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= 0.6


def _has(files: dict[str, str], fact: Fact) -> bool:
    # A path may be a pattern (subjects/*.md) when the exchange does not pin the topic down.
    texts = [
        t
        for path, content in files.items()
        if fnmatch(path, fact.path)
        for t in bullets(content).get(fact.section, [])
    ]
    return any(k.lower() in t.lower() for t in texts for k in fact.any_of)


def score(case: Case, update: MemoryUpdate) -> tuple[list[Check], dict[str, str]]:
    after, rejected = apply_update(case.memory, update)
    before_set = set(_all_bullets(case.memory))
    new = [b for b in _all_bullets(after) if b not in before_set]
    checks = [
        Check("no_rejected_edits", not rejected, "; ".join(rejected)),
        Check(
            "few_new_bullets",
            len(new) <= case.max_new_bullets,
            f"{len(new)} new bullets",
        ),
    ]
    if case.no_edits:
        checks.append(Check("nothing_stored", not new, "; ".join(t for _, _, t in new)))
    for fact in case.facts:
        checks.append(
            Check(
                f"remembers:{fact.path}#{fact.section}:{fact.any_of[0]}",
                _has(after, fact),
            )
        )
    for fact in case.gone:
        checks.append(
            Check(
                f"no_longer:{fact.path}#{fact.section}:{fact.any_of[0]}",
                not _has(after, fact),
            )
        )
    for word in case.absent:
        hits = [t for _, _, t in new if word.lower() in t.lower()]
        checks.append(Check(f"not_stored:{word}", not hits, "; ".join(hits)))
    dupes = [
        f"{p1} / {p2}: {t1!r}"
        for i, (p1, _, t1) in enumerate(_all_bullets(after))
        for (p2, _, t2) in _all_bullets(after)[i + 1 :]
        if p1 != p2 and _similar(t1, t2)
    ]
    checks.append(Check("no_cross_file_duplicates", not dupes, "; ".join(dupes)))
    return checks, after


def summarize(results: Sequence[tuple[Case, list[Check]]]) -> dict[str, object]:
    passed = [c for c, checks in results if all(ch.passed for ch in checks)]
    by_category: dict[str, list[bool]] = {}
    for case, checks in results:
        by_category.setdefault(case.category, []).append(
            all(ch.passed for ch in checks)
        )
    by_check: dict[str, list[bool]] = {}
    for _, checks in results:
        for ch in checks:
            by_check.setdefault(ch.name.split(":")[0], []).append(ch.passed)
    rate = lambda xs: round(sum(xs) / len(xs), 3)
    return {
        "cases": len(results),
        "passed": len(passed),
        "score": rate([True] * len(passed) + [False] * (len(results) - len(passed))),
        "by_category": {k: rate(v) for k, v in sorted(by_category.items())},
        "by_check": {k: rate(v) for k, v in sorted(by_check.items())},
    }
