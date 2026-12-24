"""Smart mode: a quick look first, the team only for a reason. Also fixes that solve one of two faults."""

import pytest
from test_llm import FIX, GOOD, ScriptedRouter

from nidanix.scenarios import find

SURE = {"category": "bad_config", "service": "orders", "confidence": 0.9, "cause": "too low", "evidence": ["E3"]}
YES, NO = {"accepted": True}, {"accepted": False, "problem": "read the settings first"}
TEAM = GOOD[:8]  # telemetry, change, then a diagnosis
WRONG = {"operation": {"type": "restart_service", "service": "pricing"}, "reason": "guess", "risk": "low"}
NONE = {"operation": None, "reason": "nothing fits", "risk": "low"}


async def play(open_harness, answers, scenario="cfg-timeout", strategy="smart"):
    router = ScriptedRouter(list(answers))
    async with open_harness(router=router) as harness:
        run_id = await harness.start(scenario, strategy, engine="llm")
        run = await harness.finish(run_id)
        events = await harness.events(run_id)
    assert not router.answers
    return run, events


def reasons(events):
    return [e.payload["reason"] for e in events if e.kind == "team_called"]


async def test_easy_case_never_calls_the_team(open_harness):
    run, events = await play(open_harness, [SURE, YES, FIX])
    assert run.outcome == "resolved" and not reasons(events)
    checks = [e.payload["tool"] for e in events if e.kind == "evidence" and e.payload["agent"] == "check"]
    assert checks == ["get_config"]  # chosen by code before the critic answers


@pytest.mark.parametrize(
    ("answers", "reason"),
    [
        ([{**SURE, "confidence": 0.3}, *TEAM, YES, FIX], "not enough"),
        ([{**SURE, "category": "unknown", "service": None}, *TEAM, YES, FIX], "not enough"),
        ([SURE, NO, *TEAM, FIX], "read the settings first"),
        ([SURE, YES, NONE, *TEAM, YES, FIX], "nothing fits"),
        ([SURE, YES, WRONG, *TEAM, YES, FIX], "did not work"),
    ],
    ids=["low confidence", "unknown", "critic", "no fix", "failed fix"],
)
async def test_team_is_called_once_for_a_recorded_reason(open_harness, answers, reason):
    run, events = await play(open_harness, answers)
    assert run.outcome == "resolved" and run.result["score"]["cause_correct"]
    assert len(reasons(events)) == 1 and reason in reasons(events)[0]


async def test_team_that_finds_no_fix_ends_honestly(open_harness):
    run, events = await play(open_harness, [SURE, YES, NONE, *TEAM, YES, NONE])
    assert run.outcome == "escalated" and len(reasons(events)) == 1


async def test_two_faults_need_two_fixes_and_two_approvals(open_harness):
    scenario = find("hard-double-payment")
    first = {"category": "dependency_failure", "service": "orders", "confidence": 0.9, "cause": "c", "evidence": ["E3"]}
    second = {"category": "slow_query", "service": "inventory", "confidence": 0.9, "cause": "c", "evidence": ["E2"]}
    fixes = [{"operation": fix, "reason": "r", "risk": "low"} for fix in (scenario.fix, scenario.second_fix)]
    run, events = await play(open_harness, [first, fixes[0], second, fixes[1]], scenario.id, "oneshot")
    kinds = [e.kind for e in events]
    assert run.outcome == "resolved" and run.result["score"]["recovered"]
    assert kinds.count("kept") == 1 and kinds.count("approval_requested") == 2 and "undone" not in kinds
    plans = {e.payload["plan_hash"] for e in events if e.kind == "approval_requested"}
    assert len(plans) == 2


async def test_a_kept_fix_survives_when_the_next_ones_fail(open_harness):
    scenario = find("hard-double-payment")
    first = {"category": "dependency_failure", "service": "orders", "confidence": 0.9, "cause": "c", "evidence": ["E3"]}
    fix = {"operation": scenario.fix, "reason": "r", "risk": "low"}
    other = {**WRONG, "operation": {"type": "restart_service", "service": "storefront"}}
    run, events = await play(open_harness, [first, fix, first, WRONG, first, other], scenario.id, "oneshot")
    assert run.outcome == "escalated" and "stays in place" in run.result["summary"]
    assert [e.payload["title"] for e in events if e.kind == "undone"] == ["Restart pricing", "Restart storefront"]
