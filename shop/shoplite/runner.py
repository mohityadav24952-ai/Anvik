"""Entry point for the sandbox. Reads a job from a file or stdin and writes a telemetry snapshot.

Run it as a script. It needs no packages, no network and no environment variables.
"""

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shoplite.attacks import find  # noqa: E402
from shoplite.scenarios import build_world  # noqa: E402


def run_job(job: dict) -> dict:
    scenario = find(job["scenario_id"])
    if scenario is None:
        raise ValueError("unknown scenario")
    return build_world(scenario, job.get("events", [])).snapshot()


def main() -> int:
    raw = Path(sys.argv[1]).read_text(encoding="utf-8") if len(sys.argv) > 1 else sys.stdin.read()
    try:
        result = {"ok": True, "snapshot": run_job(json.loads(raw))}
    except Exception as error:  # noqa: BLE001 - always answer with JSON
        result = {"ok": False, "error": f"{type(error).__name__}: {error}"}
    text = json.dumps(result)
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
