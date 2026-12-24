"""A fixed set of if-then rules with the same interface as a language model.

It is a baseline for evals, a free offline mode and a stable test double. It was written by someone who
knows the scenarios, so its score says nothing about language models. The UI labels it "rules engine".
"""

from __future__ import annotations

import re
from typing import Any

from .schemas import View

PLAN = {
    "telemetry": [
        ("get_overview", {}),
        ("get_metrics", {}),
        ("search_logs", {"level": "error"}),
        ("search_logs", {"level": "fatal"}),
    ],
    "change": [("get_changes", {})],
}


class RulesEngine:
    provider, model = "rules", "rules-engine-v1"

    def decide(self, role: str, view: View) -> dict[str, Any]:
        return getattr(self, f"_{role}")(view)

    # ---------------------------------------------------------------- reading
    @staticmethod
    def _find(view: View, tool: str, **arguments: Any) -> dict[str, Any] | None:
        for item in reversed(view.ledger):
            if item["tool"] == tool and all(item["arguments"].get(k) == v for k, v in arguments.items()):
                return item
        return None

    def _healthy(self, view: View) -> bool:
        item = self._find(view, "get_overview")
        return bool(item and item["data"]["healthy"])

    def _errors(self, view: View) -> list[dict[str, Any]]:
        groups: list[dict[str, Any]] = []
        for item in view.ledger:
            if item["tool"] == "search_logs":
                groups += [{**g, "id": item["id"]} for g in item["data"]["groups"] if g["level"] in ("error", "fatal")]
        return groups

    def _changes(self, view: View, kind: str | None = None, service: str | None = None) -> list[dict[str, Any]]:
        item = self._find(view, "get_changes")
        return [
            c
            for c in (item["data"]["changes"] if item else [])
            if (not kind or c["kind"] == kind) and (not service or c["service"] == service)
        ]

    # ---------------------------------------------------------------- deciding
    def _supervisor(self, view: View) -> dict[str, Any]:
        if "telemetry" not in view.visited:
            return {"next": "telemetry", "question": "What fails, where, and since when?"}
        if self._healthy(view):
            return {"next": "diagnose", "question": ""}
        for name, question in (
            ("change", "Which change explains the symptoms?"),
            ("data", "Are queries, indexes and migrations normal?"),
        ):
            if name not in view.visited:
                return {"next": name, "question": question}
        return {"next": "diagnose", "question": ""}

    def _next(self, view: View, plan: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
        allowed = {t["name"] for t in view.tools}
        for tool, arguments in plan:
            if tool in allowed and not any(i["tool"] == tool and i["arguments"] == arguments for i in view.ledger):
                return {"action": "tool", "tool": tool, "arguments": arguments, "note": "next step of the fixed plan"}
        return {"action": "done", "note": "the fixed plan is complete"}

    def _telemetry(self, view: View) -> dict[str, Any]:
        return (
            {"action": "done", "note": "all health checks pass"}
            if self._healthy(view)
            else self._next(view, PLAN["telemetry"])
        )

    def _change(self, view: View) -> dict[str, Any]:
        plan = list(PLAN["change"])
        for item in self._changes(view, "deployment")[-2:]:
            plan += [("get_release_diff", {"service": item["service"]}), ("get_contract", {"service": item["service"]})]
        return self._next(view, plan)

    def _data(self, view: View) -> dict[str, Any]:
        text = " ".join(g["example"] for g in self._errors(view))
        services = ["orders", "inventory"]
        if "column" in text:
            return self._next(view, [("get_database", {"service": s}) for s in services])
        return self._next(view, [("get_queries", {"service": s}) for s in services])

    def _investigator(self, view: View) -> dict[str, Any]:
        for step in (self._telemetry, self._change, self._data):
            answer = step(view)
            if answer["action"] == "tool" or self._healthy(view):
                return answer
        return answer

    def _diagnostician(self, view: View) -> dict[str, Any]:
        def result(category: str, service: str | None, cause: str, *ids: str | None, confidence: float = 0.8):
            return {
                "category": category,
                "service": service,
                "cause": cause,
                "confidence": confidence,
                "evidence": [i for i in dict.fromkeys(ids) if i],
            }

        overview = self._find(view, "get_overview")
        changes = self._find(view, "get_changes")
        changes_id = changes["id"] if changes else None
        if overview and overview["data"]["healthy"]:
            return result("no_fault", None, "All health checks pass, so nothing needs to change.", overview["id"])
        errors = self._errors(view)

        def match(pattern: str) -> dict[str, Any] | None:
            return next((g for g in errors if re.search(pattern, g["example"])), None)

        if g := match("out of memory"):
            return result(
                "resource_limit", g["service"], f"The process was killed: {g['example']}", g["id"], changes_id
            )
        if g := match("cannot resolve host"):
            return result("bad_config", g["service"], f"A host setting is wrong: {g['example']}", g["id"], changes_id)
        if g := match("no such column|has no column"):
            return result(
                "schema_mismatch", g["service"], f"Code and schema differ: {g['example']}", g["id"], changes_id
            )
        if g := match("provider call failed|lookup failed"):
            return result("dependency_failure", g["service"], "An external provider is failing.", g["id"])
        if g := match("no database connection free"):
            return result("pool_exhaustion", g["service"], g["example"], g["id"], changes_id)
        for g in errors:
            found = re.search(r"timed out after (\d+) ms", g["example"])
            if found and int(found[1]) < 100:
                return result(
                    "bad_config", g["service"], f"The timeout is far too low: {g['example']}", g["id"], changes_id
                )
        for item in view.ledger:
            if item["tool"] == "get_contract" and item["data"]["differences"]:
                return result(
                    "api_contract",
                    item["data"]["service"],
                    "The response contract changed: " + "; ".join(item["data"]["differences"]),
                    item["id"],
                    changes_id,
                )
        if g := match("unhandled"):
            return result("code_bug", g["service"], g["example"], g["id"], changes_id)
        for item in view.ledger:
            if item["tool"] == "get_queries":
                for query in item["data"]["queries"]:
                    if query["avg_ms_last_window"] > 5 * query["avg_ms_first_window"]:
                        return result(
                            "slow_query",
                            query["service"],
                            f"This query became slow: {query['sql']}",
                            item["id"],
                            changes_id,
                        )
        metrics = self._find(view, "get_metrics")
        if metrics:
            for name, row in metrics["data"]["services"].items():
                if row["pool_wait_p95_ms"][1] > 100:
                    return result(
                        "pool_exhaustion", name, "Requests wait for a database connection.", metrics["id"], changes_id
                    )
        if g := match("synthetic check"):
            settings, releases = self._changes(view, "config"), self._changes(view, "deployment")
            if settings:
                return result(
                    "bad_config",
                    settings[-1]["service"],
                    "Answers are wrong since a setting changed.",
                    g["id"],
                    changes_id,
                    confidence=0.6,
                )
            if releases:
                return result(
                    "code_bug",
                    releases[-1]["service"],
                    "Answers are wrong since a release.",
                    g["id"],
                    changes_id,
                    confidence=0.6,
                )
        return result(
            "unknown", None, "No rule matches the evidence.", overview["id"] if overview else None, confidence=0.1
        )

    def _critic(self, view: View) -> dict[str, Any]:
        return {"accepted": True, "problem": ""}

    def _remediator(self, view: View) -> dict[str, Any]:
        diagnosis = view.diagnosis or {}
        category, service = diagnosis.get("category"), diagnosis.get("service")
        failed = [f["operation"] for f in [*view.failed_fixes, *view.kept_fixes]]
        options: list[dict[str, Any]] = []
        settings = self._changes(view, "config", service)
        releases = self._changes(view, "deployment", service)
        words = {"bad_config": "timeout|host|rate", "pool_exhaustion": "pool", "resource_limit": "memory|cache"}
        if category in words:
            related = [c for c in settings if re.search(words[category], c["key"])] or settings
            culprit = " ".join(g["example"] for g in self._errors(view))
            related.sort(key=lambda c: c["key"].split("_")[0] not in culprit)
            options += [{"type": "set_config", "service": service, "key": c["key"], "value": c["old"]} for c in related]
        if category == "dependency_failure":
            options.append({"type": "enable_fallback", "service": service})
        if category == "schema_mismatch":
            for item in view.ledger:
                if item["tool"] == "get_database":
                    options += [
                        {"type": "run_migration", "service": service, "migration": m}
                        for m in item["data"]["pending_migrations"]
                    ]
        if category == "slow_query":
            for change in self._changes(view, "schema", service):
                if found := re.search(r"idx_(orders|stock|coupons)_(\w+)", change["summary"]):
                    options.append({"type": "create_index", "service": service, "table": found[1], "column": found[2]})
        if releases:
            options.append({"type": "rollback_deployment", "service": service})
        choice = next((o for o in options if o not in failed), None)
        return {
            "operation": choice,
            "reason": "Reverses the change linked to the root cause." if choice else "No safe operation is known.",
            "risk": "low",
        }
