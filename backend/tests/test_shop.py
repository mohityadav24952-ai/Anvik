import json

import pytest
from shoplite.policy import PolicyError, check_source
from shoplite.runner import run_job
from shoplite.world import World, release_source, validate_config

from nidanix.scenarios import HARD, SCENARIOS
from nidanix.tools import views

FAULTS = [s for s in SCENARIOS if s.fix]


def after(scenario, *operations):
    """The shop after these operations, each followed by two minutes of traffic."""
    events = []
    for number, operation in enumerate(operations):
        events += [
            {"type": "operation", "key": str(number), "operation": operation},
            {"type": "traffic", "windows": 2},
        ]
    return run_job({"scenario_id": scenario.id, "events": events})


@pytest.mark.parametrize("scenario", FAULTS, ids=lambda s: s.id)
def test_a1_fault_breaks_health_and_reference_fix_restores_it(scenario):
    snapshot = run_job(
        {
            "scenario_id": scenario.id,
            "events": [{"type": "operation", "key": "k", "operation": scenario.fix}, {"type": "traffic", "windows": 2}],
        }
    )
    windows = snapshot["metrics"]
    assert windows[2]["error_rate"] == 0 and windows[2]["probe_failures"] == 0
    broken = run_job({"scenario_id": scenario.id, "events": []})
    assert not broken["health"]["healthy"]
    assert snapshot["operations"]["k"]["status"] == "applied"
    assert snapshot["health"]["healthy"]


@pytest.mark.parametrize("scenario", [s for s in SCENARIOS if not s.fix], ids=lambda s: s.id)
def test_a1_no_fault_scenarios_are_healthy(scenario):
    assert run_job({"scenario_id": scenario.id, "events": []})["health"]["healthy"]


def test_a2_same_job_gives_identical_telemetry():
    job = {"scenario_id": "pool-leak", "events": [{"type": "traffic", "windows": 1}]}
    assert json.dumps(run_job(job)) == json.dumps(run_job(job))


def tool_text(snapshot):
    services = views.SERVICES
    parts = [
        views.overview(snapshot),
        views.metrics(snapshot),
        views.logs(snapshot),
        views.changes(snapshot),
        views.traces(snapshot, "failed"),
        views.traces(snapshot, "slow"),
    ]
    for view in (views.config, views.release_diff, views.source, views.contract, views.database, views.queries):
        parts += [view(snapshot, s) for s in services]
    return json.dumps(parts)


@pytest.mark.parametrize("scenario", HARD, ids=lambda s: s.id)
def test_hard_case_needs_its_real_fix(scenario):
    broken = after(scenario)
    assert broken["metrics"][2]["error_rate"] == 0 and not broken["health"]["healthy"]
    fixes = [scenario.fix, *([scenario.second_fix] if scenario.second_fix else [])]
    assert after(scenario, *fixes)["health"]["healthy"]
    if scenario.second_fix:
        assert not after(scenario, scenario.fix)["health"]["healthy"]
        assert not after(scenario, scenario.second_fix)["health"]["healthy"]
    for change in broken["changes"]:  # reversing an innocent change must not help
        if change["kind"] == "config":
            decoy = {
                "type": "set_config",
                "service": change["service"],
                "key": change["key"],
                "value": change["old"],
            }
        elif change["kind"] == "deployment" and change["service"] != scenario.service:
            decoy = {"type": "rollback_deployment", "service": change["service"]}
        else:
            continue
        assert not after(scenario, decoy)["health"]["healthy"], decoy


def test_hard_set_is_balanced_and_separate():
    kinds = {}
    for scenario in HARD:
        kinds.setdefault(scenario.tags[0], []).append(scenario.split)
    assert len(HARD) == 10 and all(sorted(splits) == ["dev", "holdout"] for splits in kinds.values())
    assert not {s.id for s in HARD} & {s.id for s in SCENARIOS}


@pytest.mark.parametrize("scenario", [*SCENARIOS, *HARD], ids=lambda s: s.id)
def test_a3_tools_never_reveal_the_answer(scenario):
    text = tool_text(run_job({"scenario_id": scenario.id, "events": []}))
    assert scenario.id not in text
    assert scenario.title not in text
    for category in ("bad_config", "pool_exhaustion", "code_bug", "dependency_failure", "api_contract", "no_fault"):
        assert category not in text


@pytest.mark.parametrize(
    "source",
    [
        "import os\ndef handle(ctx, route, req):\n    return {}",
        "def handle(ctx, route, req):\n    return ctx.__class__",
        "def handle(ctx, route, req):\n    return ctx._world",
        "def handle(ctx, route, req):\n    return __import__('os')",
        "def handle(ctx, route, req):\n    return '{0.x}'.format(ctx)",
        "def handle(ctx, route, req):\n    while True:\n        pass",
        "x = 1\ndef handle(ctx, route, req):\n    return {}",
        "def other(ctx):\n    return {}",
        "def handle(ctx, route, req:\n",
    ],
)
def test_a13_unsafe_source_is_refused(source):
    with pytest.raises(PolicyError):
        check_source(source)


def test_file_access_is_not_possible_from_service_code():
    world = World(1)
    world.services["inventory"].source = "def handle(ctx, route, req):\n    return {'x': open('secret')}"
    world.services["inventory"].load()
    world.traffic(1)
    assert any("NameError" in entry["message"] for entry in world.logs)


def test_every_release_builds():
    from shoplite.catalog import RELEASES

    for service, versions in RELEASES.items():
        for version in versions:
            check_source(release_source(service, version))


@pytest.mark.parametrize(
    ("key", "value"),
    [("tax_rate", 18), ("db_pool_size", True), ("db_pool_size", 3.5), ("pricing_host", "evil.example"), ("missing", 1)],
)
def test_bad_config_values_are_refused(key, value):
    service = "pricing" if key == "tax_rate" else "orders"
    with pytest.raises(ValueError):
        validate_config(service, key, value)


def test_operation_applies_once_and_undo_restores():
    world = World(1)
    operation = {"type": "set_config", "service": "orders", "key": "db_pool_size", "value": 20}
    first = world.apply_operation("a", operation)
    assert world.apply_operation("a", {**operation, "value": 30}) == first
    assert world.services["orders"].config["db_pool_size"] == 20
    world.apply_operation("a:undo", {"type": "undo", "target_key": "a"})
    assert world.services["orders"].config["db_pool_size"] == 8


def test_patch_fixes_a_code_bug():
    patch = {
        "type": "apply_patch",
        "service": "inventory",
        "old_text": 'units > req["quantity"]',
        "new_text": 'units >= req["quantity"]',
    }
    snapshot = run_job(
        {
            "scenario_id": "bug-last-unit",
            "events": [{"type": "operation", "key": "k", "operation": patch}, {"type": "traffic", "windows": 1}],
        }
    )
    assert snapshot["health"]["healthy"]
