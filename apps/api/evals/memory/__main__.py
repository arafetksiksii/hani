"""Run the memory eval: `uv run python -m evals.memory [--only ID] [--save NAME]`."""

import argparse
import asyncio
import json
import time
from datetime import UTC, datetime
from pathlib import Path

from evals.memory.cases import CASES
from evals.memory.checks import Case, Check, score, summarize
from hani_api.ai.gateway import Gateway, GatewayError, SchemaError, build_clients
from hani_api.ai.routing import ROUTES, Purpose
from hani_api.core.config import get_settings
from hani_api.modules.memory.extraction import MemoryUpdate, propose_update

RESULTS = Path(__file__).parent / "results"
CONCURRENCY = 1  # Groq's free tier caps tokens per minute; one case at a time keeps 429s out of the score.


async def run_case(
    gateway: Gateway, case: Case, limit: asyncio.Semaphore
) -> tuple[Case, list[Check], dict[str, object]]:
    async with limit:
        started = time.perf_counter()
        try:
            update = await propose_update(gateway, case.memory, case.exchange)
        except (GatewayError, SchemaError) as error:
            update = MemoryUpdate(reasoning=f"FAILED: {error}", edits=[])
            checks = [Check("model_call", False, str(error)[:300])]
            return case, checks, {"reasoning": update.reasoning}
        checks, after = score(case, update)
        changed = {p: c for p, c in after.items() if case.memory.get(p) != c}
        return (
            case,
            checks,
            {
                "reasoning": update.reasoning,
                "edits": [e.model_dump() for e in update.edits],
                "changed_files": changed,
                "ms": int((time.perf_counter() - started) * 1000),
            },
        )


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="run one case id")
    parser.add_argument("--save", help="also save results as results/<name>.json")
    parser.add_argument(
        "--repeat", type=int, default=1, help="run the suite N times; models vary"
    )
    args = parser.parse_args()

    settings = get_settings()
    gateway = Gateway(build_clients(settings.groq_api_key, settings.gemini_api_key))
    cases = [c for c in CASES if not args.only or c.id == args.only]
    limit = asyncio.Semaphore(CONCURRENCY)
    started = time.perf_counter()
    # One run can be lucky; the score that counts is the mean over several, with its spread.
    runs = [
        await asyncio.gather(*(run_case(gateway, c, limit) for c in cases))
        for _ in range(args.repeat)
    ]
    results = runs[-1]
    scores = [summarize([(c, ch) for c, ch, _ in run])["score"] for run in runs]
    flaky = sorted(
        {
            c.id
            for c in cases
            if len(
                {
                    all(ch.passed for ch in checks)
                    for run in runs
                    for rc, checks, _ in run
                    if rc.id == c.id
                }
            )
            > 1
        }
    )

    for case, checks, _ in results:
        ok = all(ch.passed for ch in checks)
        print(f"{'PASS' if ok else 'FAIL'}  {case.category:<13} {case.id}")
        for ch in checks:
            if not ch.passed:
                print(f"        x {ch.name} {ch.detail[:160]}")

    summary = summarize([(c, ch) for c, ch, _ in results])
    route = ROUTES[Purpose.EXTRACT_MEMORY][0]
    report = {
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": f"{route.provider}/{route.model}",
        "duration_s": round(time.perf_counter() - started, 1),
        **summary,
        "repeat": args.repeat,
        "run_scores": scores,
        "mean_score": round(sum(scores) / len(scores), 3),  # type: ignore[arg-type]
        "flaky_cases": flaky,
        "cases_detail": [
            {
                "id": c.id,
                "category": c.category,
                "passed": all(ch.passed for ch in checks),
                "checks": [vars(ch) for ch in checks],
                **extra,
            }
            for c, checks, extra in results
        ],
    }
    print(
        f"\nscore {summary['score']}  ({summary['passed']}/{summary['cases']})  "
        f"by category {summary['by_category']}"
    )
    print(f"by check {summary['by_check']}")
    if args.repeat > 1:
        mean = sum(scores) / len(scores)  # type: ignore[arg-type]
        print(f"runs {scores}  mean {mean:.3f}  flaky {flaky}")
    RESULTS.mkdir(exist_ok=True)
    targets = ["latest.json"] + ([f"{args.save}.json"] if args.save else [])
    for name in targets:
        (RESULTS / name).write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )


if __name__ == "__main__":
    asyncio.run(main())
