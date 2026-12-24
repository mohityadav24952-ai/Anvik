"""Checks a real app once. It only reads.

python -m nidanix.watch --hours 24
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Any

from ..db import Database
from ..llm.router import LlmRouter, build_routes
from ..settings import BACKEND_DIR, get_settings
from .check import check_app, to_markdown

FOLDER = BACKEND_DIR / "watch-reports"  # ignored by git, because it can hold log text


async def _run(hours: int) -> dict[str, Any]:
    settings = get_settings()
    database = Database(settings)
    if not settings.is_postgres:
        await database.create_tables()
    fast, strong = (build_routes(settings, r) for r in (settings.llm_fast_routes, settings.llm_strong_routes))
    router = LlmRouter(database, fast, strong)
    try:
        return await check_app(settings, router, hours)
    finally:
        await router.close()
        await database.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=int, default=24, choices=range(1, 169), metavar="1-168")
    hours = parser.parse_args().hours
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        report = asyncio.run(_run(hours))
    except ValueError as problem:
        print(problem)
        return 1
    FOLDER.mkdir(exist_ok=True)
    name = report["checked_at"][:19].replace(":", "-")
    (FOLDER / f"{name}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(to_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
