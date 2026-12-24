"""Offers the read-only tools to any MCP client over stdio.

Example: python -m nidanix.tools.serve --scenario idx-stock
"""

import argparse

from ..rag.search import RunbookSearch, load_runbooks
from ..sandbox import SubprocessSandbox
from ..scenarios import BY_ID
from ..settings import RUNBOOK_DIR
from .servers import build_observe_server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, choices=sorted(BY_ID))
    scenario, cache, sandbox = parser.parse_args().scenario, {}, SubprocessSandbox(90)

    async def snapshot() -> dict:
        if not cache:
            cache.update(await sandbox.run({"scenario_id": scenario, "events": []}))
        return cache

    build_observe_server(snapshot, RunbookSearch(load_runbooks(RUNBOOK_DIR))).run()


if __name__ == "__main__":
    main()
