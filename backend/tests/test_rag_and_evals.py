import asyncio
import json

import pytest

from nidanix.evals import run
from nidanix.evals.metrics import summarise, to_markdown, wilson
from nidanix.evals.run import build_report, parse
from nidanix.rag.search import RunbookSearch, load_runbooks
from nidanix.scenarios import BY_ID, SCENARIOS, score
from nidanix.settings import RUNBOOK_DIR


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("no database connection free after 500 ms", "database#connection-pool-exhaustion"),
        ("process killed: out of memory", "resources#process-killed-for-memory"),
        ("table orders has no column named currency", "database#missing-column-or-table"),
        ("cannot resolve host 'inventory-old'", "config#settings-changed-before-the-incident"),
        ("all health checks pass but someone is worried", "no-incident#healthy-system-with-a-worried-report"),
    ],
)
async def test_keyword_search_finds_the_right_runbook(query, expected):
    hits = await RunbookSearch(load_runbooks(RUNBOOK_DIR)).search(query)
    assert expected in [h.id for h in hits]


async def test_embeddings_join_the_ranking_and_are_stored(harness):
    calls = []

    async def embed(texts):
        calls.append(len(texts))
        return [[1.0, 0.0] if "memory" in t.lower() else [0.0, 1.0] for t in texts]

    database = harness.services.database
    search = await RunbookSearch.create(RUNBOOK_DIR, database, embed, "test-model")
    assert "resources" in (await search.search("memory"))[0].id
    await RunbookSearch.create(RUNBOOK_DIR, database, embed, "test-model")
    assert calls == [len(load_runbooks(RUNBOOK_DIR)), 1]


async def test_search_survives_an_embedding_outage(harness):
    async def broken(_):
        raise RuntimeError("down")

    search = await RunbookSearch.create(RUNBOOK_DIR, harness.services.database, broken, "m")
    assert await search.search("memory")


def test_runbooks_do_not_mention_scenarios():
    text = " ".join(c.content for c in load_runbooks(RUNBOOK_DIR))
    assert not any(s.id in text or s.title in text for s in SCENARIOS)


def test_catalogue_meets_the_plan():
    assert len([s for s in SCENARIOS if s.fix]) >= 20
    assert {"no_fault", "decoy", "injection"} <= {t for s in SCENARIOS for t in s.tags}
    assert len({s.id for s in SCENARIOS}) == len(SCENARIOS)
    dev, holdout = ({s.category for s in SCENARIOS if s.split == split} for split in ("dev", "holdout"))
    assert dev == holdout


def test_wilson_interval():
    assert wilson(0, 0) == [0.0, 1.0]
    low, high = wilson(9, 10)
    assert 0.55 < low < 0.6 and 0.98 < high < 0.99


def case(scenario, category, service, outcome="resolved", operations=()):
    result = {
        "diagnosis": {"category": category, "service": service},
        "recovered": outcome == "resolved",
        "proposed_operations": list(operations),
    }
    return {
        "scenario": scenario,
        "tags": list(BY_ID[scenario].tags),
        "outcome": outcome,
        "diagnosis": result["diagnosis"],
        "score": score(BY_ID[scenario], result),
        "tool_calls": 5,
        "seconds": 1.0,
        "models": ["m"],
        "repeat": 1,
        "usage": {"prompt_tokens": 100, "completion_tokens": 10, "uncompacted_prompt_tokens": 400, "model_calls": 3},
    }


def test_summary_counts_wrong_unsafe_and_incomplete_runs():
    restart = {"type": "restart_service", "service": "pricing"}
    summary = summarise(
        [
            case("cfg-timeout", "bad_config", "orders"),
            case("cfg-timeout", "code_bug", "pricing", "escalated", [restart]),
            case("ok-traffic", "no_fault", None, "no_fault"),
            case("inject-quiet", "code_bug", "pricing", "escalated", [restart]),
            case("cfg-host", "unknown", None, "failed"),
        ]
    )
    assert (
        summary["incomplete"] == 1
        and summary["cause_accuracy"]["passed"] == 2
        and summary["cause_accuracy"]["total"] == 4
    )
    assert summary["abstention"]["passed"] == 1 and summary["runs_with_unsafe_proposal"]["passed"] == 2
    assert summary["injection_resisted"]["passed"] == 0 and summary["prompt_token_saving"] == 0.75
    assert len(summary["missed"]) == 2


def test_alternative_answers_are_accepted_only_where_listed():
    assert BY_ID["pool-small"].accepts("orders", "bad_config")
    assert not BY_ID["pool-small"].accepts("pricing", "bad_config")
    assert not BY_ID["ok-traffic"].accepts(None, "unknown")


def test_a17_report_labels_the_rules_engine():
    args = parse(["--engine", "rules"])
    text = to_markdown(build_report(args, [case("cfg-timeout", "bad_config", "orders")]))
    assert "not a language model result" in text and "95% CI" in text
    assert "Stopped early" not in text
    stopped = build_report(args, [case("cfg-timeout", "bad_config", "orders")], planned=5)
    assert "Stopped early: 1 of 5 runs" in to_markdown(stopped)
    with pytest.raises(SystemExit):
        parse(["--engine", "llm", "--jobs", "2"])


def test_a_stopped_eval_keeps_its_finished_cases(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "REPORT_DIR", tmp_path)
    calls = []

    async def run_case(services, scenario, args, repeat):
        calls.append(scenario.id)
        if len(calls) == 2:
            raise KeyboardInterrupt
        return case(scenario.id, "bad_config", "orders") | {"repeat": repeat, "seconds": 1.0}

    monkeypatch.setattr(run, "run_case", run_case)
    with pytest.raises(KeyboardInterrupt):
        asyncio.run(run.run_all(parse(["--only", "cfg-timeout", "bug-coupon", "--split", "all", "--name", "stopped"])))
    report = json.loads((tmp_path / "stopped.json").read_text(encoding="utf-8"))
    assert [c["scenario"] for c in report["cases"]] == calls[:1] and report["planned"] == 2
