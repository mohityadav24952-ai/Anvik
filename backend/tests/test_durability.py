import asyncio
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select, update

from nidanix.db import Action, EnvironmentEvent, LlmCall, Run, now
from nidanix.operations import plan_hash
from nidanix.store import LeaseLost


class Crash(BaseException):
    """Not an Exception, so no handler in the code can swallow it. It acts like a killed process."""


class CrashOnce:
    def __init__(self, point):
        self.point, self.fired = point, False

    def __call__(self, point):
        if point == self.point and not self.fired:
            self.fired = True
            raise Crash(point)


NODES = ["triage", "supervise", "investigate", "diagnose", "critique", "plan_fix", "approval", "execute", "verify"]
POINTS = [f"{side}:{node}" for node in NODES for side in ("before", "after")] + ["execute:after_effect"]


async def expire_lease(harness, run_id):
    async with harness.services.database.session() as session:
        await session.execute(update(Run).where(Run.id == run_id).values(lease_until=now() - timedelta(seconds=1)))


async def fix_events(harness):
    async with harness.services.database.session() as session:
        rows = await session.scalars(select(EnvironmentEvent))
        return [r for r in rows if r.payload["type"] == "operation"]


@pytest.mark.parametrize("point", POINTS)
async def test_a4_a5_crash_anywhere_resumes_and_fixes_once(open_harness, point):
    crash = CrashOnce(point)
    async with open_harness(probe=crash) as first:
        run_id = await first.start("cfg-timeout")
        with pytest.raises(Crash):
            await first.finish(run_id)
        assert (await first.run(run_id)).status == "running"
        await expire_lease(first, run_id)
    # A completely new set of objects, as after a restart.
    async with open_harness() as second:
        run = await second.finish(run_id)
        assert crash.fired and run.outcome == "resolved"
        assert len(await fix_events(second)) == 1
        keys = [e.key for e in await second.events(run_id)]
        assert len(keys) == len(set(keys))
        async with second.services.database.session() as session:
            assert await session.scalar(select(func.count()).select_from(Action)) == 1
            steps = list(await session.scalars(select(LlmCall.step_key)))
        assert len(steps) == len(set(steps))


@pytest.mark.parametrize("point", ["before:undo", "after:undo"])
async def test_a4_crash_during_undo(open_harness, point):
    crash = CrashOnce(point)
    async with open_harness(probe=crash) as first:
        first.services.workflow._brain._rules._remediator = wrong_then_right()
        run_id = await first.start("cfg-timeout")
        with pytest.raises(Crash):
            await first.finish(run_id)
        await expire_lease(first, run_id)
    async with open_harness() as second:
        run = await second.finish(run_id)
        assert run.outcome == "resolved"
        assert [e.payload["operation"]["type"] for e in await fix_events(second)] == [
            "restart_service",
            "undo",
            "set_config",
        ]


def wrong_then_right():
    def answer(view):
        if not view.failed_fixes:
            return {"operation": {"type": "restart_service", "service": "pricing"}, "reason": "guess", "risk": "low"}
        return {
            "operation": {"type": "set_config", "service": "orders", "key": "pricing_timeout_ms", "value": 800},
            "reason": "restore",
            "risk": "low",
        }

    return answer


async def test_a9_failed_fix_is_undone_then_retried(harness):
    harness.services.workflow._brain._rules._remediator = wrong_then_right()
    run_id = await harness.start("cfg-timeout")
    run = await harness.finish(run_id)
    assert run.outcome == "resolved"
    assert len(run.result["failed_fixes"]) == 1
    assert len(await harness.events(run_id, "undone")) == 1
    assert len(await harness.events(run_id, "approval_requested")) == 2


async def test_a9_escalates_after_last_attempt(harness):
    services = iter(["pricing", "inventory", "storefront"])
    harness.services.workflow._brain._rules._remediator = lambda view: {
        "operation": {"type": "restart_service", "service": next(services)},
        "reason": "guess",
        "risk": "low",
    }
    run = await harness.finish(await harness.start("cfg-timeout"))
    assert run.outcome == "escalated" and not run.result["recovered"]
    assert len(run.result["failed_fixes"]) == 2


async def test_a6_only_one_worker_gets_a_run(harness):
    await harness.start()
    store = harness.services.store
    claims = await asyncio.gather(*(store.claim(f"w{i}") for i in range(8)))
    assert sum(1 for c in claims if c) == 1


async def test_a6_old_owner_cannot_write_after_takeover(harness):
    run_id = await harness.start()
    store = harness.services.store
    old = await store.claim("old")
    await expire_lease(harness, run_id)
    new = await store.claim("new")
    assert new.fence == old.fence + 1
    with pytest.raises(LeaseLost):
        await store.event(run_id, old.fence, "x", "test", {})
    with pytest.raises(LeaseLost):
        await store.finish(run_id, old.fence, "resolved", {})
    await store.event(run_id, new.fence, "x", "test", {})


async def test_live_lease_is_not_taken(harness):
    await harness.start()
    assert await harness.services.store.claim("a")
    assert await harness.services.store.claim("b") is None


async def test_heartbeat_extends_the_lease(harness):
    run_id = await harness.start()
    claimed = await harness.services.store.claim("a")
    await asyncio.sleep(0.01)
    await harness.services.store.heartbeat(run_id, claimed.fence)
    assert (await harness.run(run_id)).lease_until > claimed.lease_until


async def test_waiting_run_holds_no_lease_and_double_decision_is_refused(harness):
    run_id = await harness.start()
    await harness.services.worker.run_once()
    run = await harness.run(run_id)
    assert run.status == "awaiting_approval" and run.lease_owner is None
    assert await harness.services.worker.run_once() is False
    assert await harness.answer(run_id)
    assert not await harness.answer(run_id, "rejected")


async def test_rejection_changes_nothing(harness):
    run_id = await harness.start()
    run = await harness.finish(run_id, "rejected")
    assert run.outcome == "rejected"
    assert await fix_events(harness) == []


async def test_a8_changed_plan_needs_a_new_approval(harness):
    run_id = await harness.start()
    await harness.services.worker.run_once()
    other = plan_hash(run_id, 1, {"type": "restart_service", "service": "orders"})
    assert not await harness.services.store.decide(run_id, other, "approved", "test")


async def test_environment_event_is_recorded_once_under_concurrency(harness):
    environments = harness.services.environments
    environment_id = await environments.create("cfg-timeout")
    results = await asyncio.gather(
        *(environments.append(environment_id, "same", {"type": "traffic", "windows": 1}) for _ in range(5))
    )
    assert sum(results) == 1
    assert len(await environments.events(environment_id)) == 1


async def test_time_limit_ends_the_run_honestly(open_harness, settings):
    settings.max_run_seconds = 1
    async with open_harness() as harness:

        async def slow(_):
            await asyncio.sleep(30)

        harness.services.environments.snapshot = slow
        run = await harness.finish(await harness.start())
        assert run.outcome == "escalated" and "time limit" in run.result["summary"]


async def test_killed_process_right_after_the_fix(open_harness, settings):
    """Kills a real operating system process between applying the fix and saving that fact."""
    async with open_harness() as harness:
        run_id = await harness.start("cfg-timeout")
        await harness.services.worker.run_once()
        await harness.answer(run_id)
    child = subprocess.Popen(  # noqa: ASYNC220
        [
            sys.executable,
            str(Path(__file__).with_name("kill_worker.py")),
            settings.database_url,
            "execute:after_effect",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert (await asyncio.to_thread(child.stdout.readline)).strip() == "REACHED"
    finally:
        child.kill()
        child.communicate()
    async with open_harness() as harness:
        assert (await harness.run(run_id)).status == "running"
        assert len(await fix_events(harness)) == 1
        await expire_lease(harness, run_id)
        run = await harness.finish(run_id)
        assert run.outcome == "resolved"
        assert len(await fix_events(harness)) == 1
