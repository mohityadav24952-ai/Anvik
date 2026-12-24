"""Runs scenarios through the real workflow and writes a report.

python -m nidanix.evals.run --engine rules --split all
python -m nidanix.evals.run --engine llm --strategy multi --split dev
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

from ..app_state import Services, open_services
from ..db import LlmCall, Run, now
from ..incidents import create_incident
from ..scenarios import HARD, SCENARIOS
from ..settings import REPORT_DIR, Settings, get_settings
from .metrics import summarise, to_markdown

# What a report keeps of every step, so that a wrong answer can be explained later.
TRAIL = ("role", "answer", "id", "tool", "arguments", "title", "healthy", "reason")


async def run_case(
    services: Services, scenario: Any, args: argparse.Namespace, repeat: int, extra: dict[str, Any] | None = None
) -> dict[str, Any]:
    started = time.monotonic()
    options = {"compact": args.compaction == "on", "rag": args.rag == "on", **(extra or {})}
    _, run, _ = await create_incident(services, scenario.id, args.engine, args.strategy, options, enforce_limits=False)
    while True:
        await services.worker.run_once()
        async with services.database.session() as session:
            run = await session.get_one(Run, run.id)
        if run.status == "finished":
            break
        if run.status == "awaiting_approval":
            # Every proposal is approved so that recovery is measured. The demo shop is disposable.
            events = await services.store.events(run.id, limit=1000)
            request = [e for e in events if e.kind == "approval_requested"][-1]
            await services.store.decide(run.id, request.payload["plan_hash"], "approved", "eval harness")
        elif run.not_before > now():
            await asyncio.sleep(min(30.0, (run.not_before - now()).total_seconds() + 0.05))
    async with services.database.session() as session:
        models = sorted(set(await session.scalars(select(LlmCall.model).where(LlmCall.run_id == run.id))))
    trail = [
        {"kind": e.kind, **{k: e.payload[k] for k in TRAIL if k in e.payload}}
        for e in await services.store.events(run.id, limit=1000)
    ]
    result = run.result
    return {
        "run_id": run.id,
        "scenario": scenario.id,
        "repeat": repeat,
        "split": scenario.split,
        "difficulty": scenario.difficulty,
        "tags": list(scenario.tags),
        "outcome": run.outcome,
        "diagnosis": result["diagnosis"],
        "score": result["score"],
        "summary": result["summary"],
        "usage": result["usage"],
        "tool_calls": result["tool_calls"],
        "models": models,
        "team_called": any(step["kind"] == "team_called" for step in trail),
        "seconds": round(time.monotonic() - started, 1),
        "trail": trail,
    }


def base_settings(folder: str) -> Settings:
    """Keeps the provider keys but never touches the real database."""
    return get_settings().model_copy(
        update={"database_url": f"sqlite+aiosqlite:///{Path(folder, 'eval.db').as_posix()}", "app_env": "test"}
    )


async def run_all(args: argparse.Namespace) -> dict[str, Any]:
    pool = HARD if args.suite == "hard" else SCENARIOS
    chosen = [s for s in pool if args.split in ("all", s.split) and (not args.only or s.id in args.only)]
    if not chosen:
        raise SystemExit("no scenario matches")
    queue = [(repeat, scenario) for repeat in range(1, args.repeat + 1) for scenario in chosen]
    order = {(repeat, scenario.id): index for index, (repeat, scenario) in enumerate(queue)}
    cases: list[dict[str, Any]] = []

    async def lane() -> None:
        """One isolated database and worker. Lanes share nothing but the list of remaining cases."""
        with tempfile.TemporaryDirectory(prefix="nidanix-eval-", ignore_cleanup_errors=True) as folder:
            async with open_services(base_settings(folder)) as services:
                if args.engine == "llm" and not services.router.available:
                    raise SystemExit("No API key found. Add GROQ_API_KEY or GEMINI_API_KEY to backend/.env first.")
                while queue:
                    repeat, scenario = queue.pop(0)
                    case = await run_case(services, scenario, args, repeat)
                    cases.append(case)
                    cases.sort(key=lambda c: order[(c["repeat"], c["scenario"])])
                    save(build_report(args, cases, len(order)))  # A stopped run keeps its finished cases.
                    print(
                        f"{case['scenario']:18} {case['outcome']:10} correct={case['score']['cause_correct']} "
                        f"{case['seconds']}s",
                        flush=True,
                    )
                    if case["outcome"] == "failed" and "quota" in case["summary"]:
                        print("Daily quota is finished. Saving a partial report.", flush=True)
                        queue.clear()

    await asyncio.gather(*(lane() for _ in range(args.jobs)))
    return build_report(args, cases, len(order))


def save(report: dict[str, Any]) -> None:
    REPORT_DIR.mkdir(exist_ok=True)
    (REPORT_DIR / f"{report['name']}.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    (REPORT_DIR / f"{report['name']}.md").write_text(to_markdown(report), encoding="utf-8")


def build_report(args: argparse.Namespace, cases: list[dict[str, Any]], planned: int | None = None) -> dict[str, Any]:
    label = (
        "rules engine (no language model)"
        if args.engine == "rules"
        else ", ".join(sorted({m for c in cases for m in c["models"]})) or "language model"
    )
    return {
        "name": args.name,
        "engine": args.engine,
        "engine_label": label,
        "strategy": args.strategy,
        "split": args.split,
        "suite": args.suite,
        "compact": args.compaction == "on",
        "rag": args.rag == "on",
        "repeat": args.repeat,
        "planned": planned or len(cases),
        "created_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "summary": summarise(cases),
        "cases": cases,
    }


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--engine", choices=["rules", "llm"], default="rules")
    parser.add_argument("--strategy", choices=["smart", "multi", "single", "oneshot"], default="multi")
    parser.add_argument("--suite", choices=["core", "hard"], default="core", help="hard: ten closer looks")
    parser.add_argument("--split", choices=["dev", "holdout", "all"], default="dev")
    parser.add_argument("--compaction", choices=["on", "off"], default="on")
    parser.add_argument("--rag", choices=["on", "off"], default="on")
    parser.add_argument("--only", nargs="*", default=[])
    parser.add_argument("--repeat", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--jobs", type=int, choices=range(1, 7), default=1, help="parallel lanes, rules engine only")
    parser.add_argument("--name")
    parser.add_argument("--min-accuracy", type=float, help="exit with an error below this root cause accuracy")
    args = parser.parse_args(argv)
    if args.engine == "llm" and args.jobs > 1:
        parser.error("language model evals must use --jobs 1 so that free rate limits are respected")
    args.name = args.name or "-".join(
        [args.engine, args.strategy, *(["hard"] if args.suite == "hard" else []), args.split]
        + (["nocompact"] if args.compaction == "off" else [])
        + (["norag"] if args.rag == "off" else [])
    )
    if not re.fullmatch(r"[a-z0-9-]{1,60}", args.name):
        parser.error("name may contain only a-z, 0-9 and -")
    return args


def main() -> int:
    args = parse()
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=factory) as runner:
        report = runner.run(run_all(args))
    accuracy = report["summary"]["cause_accuracy"]["rate"] or 0
    print(json.dumps({k: v for k, v in report["summary"].items() if k != "missed"}, indent=1))
    if args.min_accuracy is not None and (accuracy < args.min_accuracy or report["summary"]["incomplete"]):
        print(f"GATE FAILED: accuracy {accuracy} is below {args.min_accuracy}, or some runs are incomplete")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
