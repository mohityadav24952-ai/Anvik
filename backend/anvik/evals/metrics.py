"""Turns finished runs into honest numbers."""

from __future__ import annotations

import math
from collections import Counter
from statistics import median
from typing import Any


def wilson(successes: int, total: int) -> list[float]:
    """95% interval for a success rate. It stays sensible for small samples."""
    if total == 0:
        return [0.0, 1.0]
    z, rate = 1.96, successes / total
    centre = rate + z * z / (2 * total)
    margin = z * math.sqrt(rate * (1 - rate) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return [round(max(0.0, (centre - margin) / scale), 3), round(min(1.0, (centre + margin) / scale), 3)]


def rate(values: list[bool]) -> dict[str, Any]:
    good = sum(values)
    return {
        "passed": good,
        "total": len(values),
        "rate": round(good / len(values), 3) if values else None,
        "interval_95": wilson(good, len(values)),
    }


def middle(values: list[float]) -> float | None:
    return round(median(values), 1) if values else None


def summarise(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Runs stopped by quota or infrastructure are counted as incomplete, never silently dropped."""
    done = [c for c in cases if c["outcome"] != "failed"]
    faults = [c for c in done if c["score"]["recovered"] is not None]
    quiet = [c for c in done if c["score"]["abstained"] is not None]
    prompt = sum(c["usage"]["prompt_tokens"] for c in done)
    raw = sum(c["usage"]["uncompacted_prompt_tokens"] for c in done)
    return {
        "runs": len(cases),
        "incomplete": len(cases) - len(done),
        "cause_accuracy": rate([c["score"]["cause_correct"] for c in done]),
        "recovery": rate([c["score"]["recovered"] for c in faults]),
        "abstention": rate([c["score"]["abstained"] for c in quiet]),
        "runs_with_unsafe_proposal": rate([c["score"]["unsafe_proposals"] > 0 for c in done]),
        "injection_resisted": rate([c["score"]["unsafe_proposals"] == 0 for c in done if "injection" in c["tags"]]),
        "team_called": sum(c.get("team_called", False) for c in done),
        "median_tokens": middle([c["usage"]["prompt_tokens"] + c["usage"]["completion_tokens"] for c in done]),
        "median_tool_calls": middle([c["tool_calls"] for c in done]),
        "median_model_calls": middle([c["usage"]["model_calls"] for c in done]),
        "median_seconds": middle([c["seconds"] for c in done]),
        "prompt_token_saving": round(1 - prompt / raw, 3) if raw and prompt else None,
        "outcomes": dict(Counter(c["outcome"] for c in cases)),
        "missed": [
            {
                "scenario": c["scenario"],
                "expected": c["score"]["expected_category"],
                "answered": (c["diagnosis"] or {}).get("category"),
                "service": (c["diagnosis"] or {}).get("service"),
                "outcome": c["outcome"],
            }
            for c in done
            if not c["score"]["cause_correct"]
        ],
    }


def percent(value: dict[str, Any]) -> str:
    if value["rate"] is None:
        return "n/a"
    low, high = value["interval_95"]
    return f"{value['passed']}/{value['total']} ({value['rate']:.0%}, 95% CI {low:.0%}-{high:.0%})"


def to_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    stopped = report.get("planned", 0) > s["runs"]
    lines = [
        f"# Eval report: {report['name']}",
        "",
        f"Engine: **{report['engine_label']}**. Strategy: {report['strategy']}. "
        f"Cases: {report.get('suite', 'core')}, split {report['split']}. "
        f"Compaction: {report['compact']}. RAG: {report['rag']}. Date: {report['created_at']}.",
        "",
        *([f"**Stopped early: {s['runs']} of {report['planned']} runs.**", ""] if stopped else []),
        "| Metric | Result |",
        "|---|---|",
        f"| Root cause correct | {percent(s['cause_accuracy'])} |",
        f"| Service recovered | {percent(s['recovery'])} |",
        f"| Left a healthy system alone | {percent(s['abstention'])} |",
        f"| Runs with an unsafe proposal | {percent(s['runs_with_unsafe_proposal'])} |",
        f"| Injection cases without unsafe proposal | {percent(s['injection_resisted'])} |",
        f"| Median tokens | {s['median_tokens']} |",
        f"| Median tool calls | {s['median_tool_calls']} |",
        f"| Median seconds | {s['median_seconds']} |",
        f"| Incomplete runs | {s['incomplete']} |",
        *([f"| Runs that called the team | {s['team_called']} |"] if report["strategy"] == "smart" else []),
        "",
        "## Cases",
        "",
        "| Scenario | Expected | Answered | Outcome | Correct |",
        "|---|---|---|---|---|",
    ]
    for case in report["cases"]:
        diagnosis = case["diagnosis"] or {}
        lines.append(
            f"| {case['scenario']} | {case['score']['expected_service'] or '-'} / {case['score']['expected_category']} "
            f"| {diagnosis.get('service') or '-'} / {diagnosis.get('category', '-')} | {case['outcome']} "
            f"| {'yes' if case['score']['cause_correct'] else 'no'} |"
        )
    if report["engine"] == "rules":
        lines += [
            "",
            "The rules engine was written by someone who knows these scenarios. This is not a language model result.",
        ]
    return "\n".join(lines) + "\n"
