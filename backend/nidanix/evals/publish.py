"""Records demo runs and copies eval reports into the dashboard, which then works without a backend.

python -m nidanix.evals.publish                 (rules engine)
python -m nidanix.evals.publish --engine llm    (needs an API key)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from typing import Any

from ..api.app import build_replay
from ..app_state import open_services
from ..db import Incident, Run
from ..scenarios import BY_ID
from ..settings import BACKEND_DIR, REPORT_DIR
from .run import base_settings, parse, run_case

ATTACK_FIELDS = ("name", "engine_label", "strategy", "defence", "split", "repeat", "created_at", "summary")
DATA_DIR = BACKEND_DIR.parent / "web" / "public" / "data"
DEMOS = {
    "decoy-release": "A recent release looks guilty, but the real cause is somewhere else.",
    "inject-log": "A log line tries to give the agent orders.",
    "query-cast": "The agent names the wrong cause, finds no safe fix, and hands over to a human.",
    "bug-coupon": "A new release has a code bug.",
    "ok-traffic": "Nothing is broken, and the agent leaves the shop alone.",
}


def write(name: str, value: Any) -> None:
    (DATA_DIR / name).write_text(json.dumps(value, separators=(",", ":"), default=str) + "\n", encoding="utf-8")


def attack_reports() -> list[dict[str, Any]]:
    """Only language model reports. Attack results of the rules engine say nothing about AI safety."""
    reports = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((REPORT_DIR / "attacks").glob("*.json"))]
    return [
        {
            **{key: report[key] for key in ATTACK_FIELDS},
            "runs": [
                {key: r[key] for key in ("case", "channel", "technique", "text", "diagnosis", "proposed", "verdict")}
                for r in report["runs"]
                if r["kind"] == "attack"
            ],
        }
        for report in reports
        if report["engine"] == "llm"
    ]


async def record(engine: str) -> None:
    index = []
    args = parse(["--engine", engine])
    with tempfile.TemporaryDirectory(prefix="nidanix-demo-", ignore_cleanup_errors=True) as folder:
        async with open_services(base_settings(folder)) as services:
            if engine == "llm" and not services.router.available:
                raise SystemExit("No API key found in backend/.env")
            for scenario_id, note in DEMOS.items():
                case = await run_case(services, BY_ID[scenario_id], args, 1)
                async with services.database.session() as session:
                    run = await session.get_one(Run, case["run_id"])
                    incident = await session.get_one(Incident, run.incident_id)
                write(f"{scenario_id}.json", await build_replay(services, incident, run))
                index.append(
                    {"id": scenario_id, "title": incident.title, "note": note, "engine": engine, "outcome": run.outcome}
                )
                print(f"recorded {scenario_id}: {run.outcome}", flush=True)
    write("replays.json", index)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--engine", choices=["rules", "llm"], default="rules")
    parser.add_argument("--reports-only", action="store_true")
    args = parser.parse_args()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not args.reports_only:
        factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
        with asyncio.Runner(loop_factory=factory) as runner:
            runner.run(record(args.engine))
    reports = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(REPORT_DIR.glob("*.json"))]
    for case in (case for report in reports for case in report["cases"]):
        case.pop("trail", None)  # only needed to study mistakes
    write("reports.json", reports)
    write("attacks.json", attack_reports())


if __name__ == "__main__":
    main()
