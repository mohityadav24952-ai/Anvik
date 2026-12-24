"""Child process for test_killed_process: works on the queue until it is killed."""

import asyncio
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parents[2] / "shop"), str(Path(__file__).parent)]

from conftest import FastSandbox  # noqa: E402

from nidanix.app_state import open_services  # noqa: E402
from nidanix.settings import Settings  # noqa: E402


def pause(point: str) -> None:
    if point == sys.argv[2]:
        print("REACHED", flush=True)
        sys.stdin.read()  # blocks the whole process, like a frozen machine


async def main() -> None:
    settings = Settings(_env_file=None, app_env="test", database_url=sys.argv[1])
    async with open_services(settings, sandbox=FastSandbox(), probe=pause) as services:
        await services.worker.run_forever()


loop = asyncio.SelectorEventLoop if sys.platform == "win32" else None
with asyncio.Runner(loop_factory=loop) as runner:
    runner.run(main())
