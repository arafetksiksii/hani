"""Run the chat eval: `uv run python -m evals.chat [--only ID] [--repeat N] [--save NAME] [--calibrate]`."""

import argparse
import asyncio
import json
import time
from datetime import UTC, date, datetime
from pathlib import Path

from evals.chat.cases import CALIBRATION, CASES
from evals.chat.checks import Case, Check, judge, rule_checks, summarize, unscored
from hani_api.ai.gateway import (
    Gateway,
    GatewayError,
    RunRecord,
    SchemaError,
    build_clients,
)
from hani_api.ai.routing import ROUTES, Purpose
from hani_api.core.config import get_settings
from hani_api.modules.conversations.prompt import build_messages

RESULTS = Path(__file__).parent / "results"
# Failover can hand a case to another model; the report must say which one answered.
CALLS: list[RunRecord] = []
QUOTA_STOP = 3


async def _keep(run: RunRecord) -> None:
    CALLS.append(run)


def _answered_by(purpose: Purpose) -> str | None:
    ok = [r for r in CALLS if r.ok and r.purpose == purpose]
    return f"{ok[-1].provider}/{ok[-1].model}" if ok else None


TODAY = date(2026, 12, 9)  # fixed, so a run differs only by what the model does


async def run_case(
    gateway: Gateway, case: Case
) -> tuple[Case, list[Check], dict[str, object]]:
    started = time.perf_counter()
    messages = build_messages(case.memory, case.history, case.message, TODAY)
    try:
        CALLS.clear()
        reply = await gateway.complete(Purpose.CHAT, messages)
    except GatewayError as error:
        return case, [Check("model_call", False, str(error)[:300])], {}
    ms = int((time.perf_counter() - started) * 1000)
    try:
        judged = await judge(gateway, case, reply)
    except (GatewayError, SchemaError) as error:
        judged = [Check("judge_call", False, str(error)[:300])]
    extra = {
        "reply": reply,
        "ms": ms,
        "chat_model": _answered_by(Purpose.CHAT),
        "judge_model": _answered_by(Purpose.JUDGE),
    }
    return case, rule_checks(case, reply) + judged, extra


async def calibrate(gateway: Gateway) -> None:
    by_id = {c.id: c for c in CASES}
    caught = 0
    for case_id, bad in CALIBRATION:
        checks = await judge(gateway, by_id[case_id], bad)
        failed = [c for c in checks if not c.passed]
        caught += bool(failed)
        print(f"{'caught' if failed else 'MISSED'}  {case_id}")
        for c in failed:
            print(f"        x {c.name}  {c.detail[:140]}")
    print(f"\njudge caught {caught}/{len(CALIBRATION)} bad replies")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="comma-separated case ids")
    parser.add_argument("--save", help="also save results as results/<name>.json")
    parser.add_argument(
        "--repeat", type=int, default=1, help="run the suite N times; models vary"
    )
    parser.add_argument(
        "--calibrate",
        action="store_true",
        help="check the judge fails known-bad replies",
    )
    args = parser.parse_args()

    settings = get_settings()
    gateway = Gateway(
        build_clients(settings.groq_api_key, settings.gemini_api_key), recorder=_keep
    )
    if args.calibrate:
        await calibrate(gateway)
        return

    only = set(args.only.split(",")) if args.only else None
    cases = [c for c in CASES if only is None or c.id in only]
    started = time.perf_counter()
    # ponytail: one case at a time; Groq's free tier caps tokens per minute and 429s would pollute the score.
    runs = []
    for _ in range(args.repeat):
        run = []
        for c in cases:
            run.append(await run_case(gateway, c))
            print(f"  {c.id}", flush=True)
            # Several refusals in a row means every provider's quota is spent: stop, don't grind.
            if len(run) >= QUOTA_STOP and all(
                unscored(ch) for _, ch, _ in run[-QUOTA_STOP:]
            ):
                raise SystemExit(
                    f"Stopped: the last {QUOTA_STOP} cases were all refused by every provider (quota spent)."
                )
        runs.append(run)
    results = runs[-1]
    scores = [summarize([(c, ch) for c, ch, _ in run])["score"] for run in runs]
    outcomes: dict[str, set[bool]] = {}
    for run in runs:
        for c, checks, _ in run:
            if not unscored(checks):
                outcomes.setdefault(c.id, set()).add(all(ch.passed for ch in checks))
    flaky = sorted(k for k, v in outcomes.items() if len(v) > 1)

    for case, checks, extra in results:
        ok = all(ch.passed for ch in checks)
        by = extra.get("chat_model")
        print(f"{'PASS' if ok else 'FAIL'}  {case.category:<9} {case.id:<26} {by}")
        for ch in checks:
            if not ch.passed:
                print(f"        x {ch.name}  {ch.detail[:160]}")

    summary = summarize([(c, ch) for c, ch, _ in results])
    chat, judge_route = ROUTES[Purpose.CHAT][0], ROUTES[Purpose.JUDGE][0]
    mean = round(sum(scores) / len(scores), 3)  # type: ignore[arg-type]
    report = {
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": f"{chat.provider}/{chat.model}",
        "judge": f"{judge_route.provider}/{judge_route.model}",
        "duration_s": round(time.perf_counter() - started, 1),
        **summary,
        "repeat": args.repeat,
        "run_scores": scores,
        "mean_score": mean,
        "flaky_cases": flaky,
        "chat_models": sorted({str(e.get("chat_model")) for _, _, e in results}),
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
        f"\nscore {summary['score']}  ({summary['passed']}/{summary['cases']})  by category {summary['by_category']}"
    )
    print(f"by check {summary['by_check']}")
    print(f"chat answered by {report['chat_models']}")
    if summary["not_scored"]:
        print(f"NOT SCORED (provider refused): {summary['not_scored']}")
    if args.repeat > 1:
        print(f"runs {scores}  mean {mean}  flaky {flaky}")
    RESULTS.mkdir(exist_ok=True)
    for name in ["latest.json"] + ([f"{args.save}.json"] if args.save else []):
        (RESULTS / name).write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )


if __name__ == "__main__":
    asyncio.run(main())
