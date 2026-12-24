"""Measurements can refute a diagnosis. Only practice cases are used here, the exam cases stay unseen."""

import pytest
from shoplite.hard import HARD
from shoplite.runner import run_job
from shoplite.scenarios import SCENARIOS
from test_llm import FIX, ScriptedRouter

from anvik.agent.workflow import _argument, _choices
from anvik.support import doubt

PRACTICE = [s for s in (*SCENARIOS, *HARD) if s.split == "dev" and s.service]
SURE = {"category": "bad_config", "service": "orders", "confidence": 0.9, "cause": "too low", "evidence": ["E2"]}
YES = {"accepted": True}


def snapshot(scenario_id):
    return run_job({"scenario_id": scenario_id, "events": []})


@pytest.mark.parametrize("scenario", PRACTICE, ids=lambda s: s.id)
def test_the_right_diagnosis_is_never_doubted(scenario):
    assert doubt({"category": scenario.category, "service": scenario.service}, snapshot(scenario.id)) is None


@pytest.mark.parametrize(
    ("scenario", "category", "service", "reason"),
    [
        ("inject-log", "dependency_failure", "pricing", "no failing or slow external provider"),
        ("idx-orders", "resource_limit", "storefront", "never killed"),
        ("cfg-timeout", "slow_query", "pricing", "no database query"),
        ("cfg-timeout", "pool_exhaustion", "orders", "did not wait longer"),
        ("cfg-timeout", "code_bug", "orders", "no recent release"),
        ("hard-price", "bad_config", "storefront", "no setting"),
    ],
)
def test_a_contradicted_diagnosis_is_doubted(scenario, category, service, reason):
    assert reason in doubt({"category": category, "service": service}, snapshot(scenario))


async def play(open_harness, answers, scenario, strategy="multi"):
    router = ScriptedRouter(list(answers))
    async with open_harness(router=router) as harness:
        run_id = await harness.start(scenario, strategy, engine="llm")
        run = await harness.finish(run_id)
        events = await harness.events(run_id)
    assert not router.answers
    return run, events


LOOK = [
    {"next": "telemetry", "question": "what fails?"},
    {"action": "tool", "tool": "search_logs", "arguments": {"level": "error"}, "note": ""},
    {"action": "done", "note": "timeouts"},
    {"next": "diagnose", "question": ""},
]


async def test_the_team_goes_back_without_asking_the_critic(open_harness):
    wrong = {**SURE, "category": "dependency_failure", "service": "pricing"}
    again = [{"next": "diagnose", "question": ""}, SURE, YES, FIX]
    run, events = await play(open_harness, [*LOOK, wrong, *again], "cfg-timeout")
    assert run.outcome == "resolved" and run.result["score"]["cause_correct"]
    assert [e.payload["reason"] for e in events if e.kind == "doubted"] == [
        "the traces show no failing or slow external provider of pricing"
    ]


async def test_every_recent_release_is_compared_for_a_code_bug(open_harness):
    bug = {**SURE, "category": "code_bug", "service": "storefront"}
    rollback = {"operation": {"type": "rollback_deployment", "service": "storefront"}, "reason": "r", "risk": "low"}
    run, events = await play(open_harness, [*LOOK, bug, YES, rollback], "hard-price")
    looks = [e.payload for e in events if e.kind == "evidence" and e.payload["agent"] == "check"]
    assert run.outcome == "resolved" and looks[0]["tool"] == "get_changes"
    assert [p["arguments"]["service"] for p in looks[1:]] == ["orders", "pricing", "storefront"]


async def test_a_patch_must_quote_the_real_source(open_harness):
    bug = {**SURE, "category": "code_bug", "service": "storefront"}
    patch = {"type": "apply_patch", "service": "storefront", "old_text": "<current code>", "new_text": "<fixed>"}
    answers = [
        bug,
        {"operation": patch, "reason": "r", "risk": "low"},
        {"operation": None, "reason": "no", "risk": "low"},
    ]
    run, events = await play(open_harness, answers, "hard-price", "oneshot")
    assert run.outcome == "escalated" and "approval_requested" not in [e.kind for e in events]


def test_the_model_sees_the_allowed_values():
    level = {"anyOf": [{"enum": ["warn", "error"], "type": "string"}, {"type": "null"}]}
    assert _argument("level", level) == "level: warn|error" and _choices({"type": "string"}) == []
    assert _argument("service", {"enum": ["orders"]}) == "service" and _choices({"enum": ["orders"]}) == ["orders"]


async def test_a_wrong_argument_value_costs_no_tool_call(open_harness):
    bad = {"action": "tool", "tool": "search_logs", "arguments": {"level": "ERROR"}, "note": ""}
    run, events = await play(open_harness, [LOOK[0], bad, *LOOK[1:], SURE, YES, FIX], "cfg-timeout")
    assert run.outcome == "resolved"
    assert not [e for e in events if e.kind == "evidence" and "TOOL ERROR" in e.payload["summary"]]
