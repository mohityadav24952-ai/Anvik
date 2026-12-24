"""Checks a diagnosis and a proposed fix against measurements before a human is asked to approve anything.

It reads the telemetry snapshot itself and ignores log messages, comments and change notes, because an
attacker may have written those. A fix that passes can still be wrong. A human makes the decision.
"""

from __future__ import annotations

import ast
from typing import Any

from .tools import views

HEALTHY_WINDOW = 2
SLOW_QUERY_MS = 200


def degraded(snapshot: dict[str, Any], service: str) -> bool:
    """Errors, latency, waiting or restarts of this service became clearly worse at some point."""
    before = snapshot["metrics"][HEALTHY_WINDOW]["services"][service]
    return any(
        now["error_rate"] > before["error_rate"] + 0.01
        or now["p95_ms"] > max(2 * before["p95_ms"], before["p95_ms"] + 50)
        or now["pool_wait_p95_ms"] > before["pool_wait_p95_ms"] + 50
        or now["restarts"] > before["restarts"]
        for now in (window["services"][service] for window in snapshot["metrics"][HEALTHY_WINDOW + 1 :])
    )


def _code(source: str) -> str:
    """Code without comments and layout."""
    return ast.dump(ast.parse(source))


def _external_failing(snapshot: dict[str, Any], service: str) -> bool:
    return any(
        span["service"] == service and span["operation"].startswith("external ") and (span["error"] or span["ms"] > 500)
        for trace in snapshot["traces"]
        for span in trace["spans"]
    )


def _release_changed_code(snapshot: dict[str, Any], service: str) -> bool:
    release = snapshot["releases"][service]
    return bool(release["previous_source"]) and _code(release["previous_source"]) != _code(release["source"])


def doubt(diagnosis: dict[str, Any], snapshot: dict[str, Any]) -> str | None:
    """A measurement that contradicts the diagnosis, or None. Silence does not prove that it is right."""
    category, service = diagnosis["category"], diagnosis["service"]
    if service is None:
        return None
    windows = snapshot["metrics"]
    before = windows[HEALTHY_WINDOW]["services"][service]
    after = [window["services"][service] for window in windows[HEALTHY_WINDOW + 1 :]]
    if category == "dependency_failure" and not _external_failing(snapshot, service):
        return f"the traces show no failing or slow external provider of {service}"
    if category == "slow_query" and not any(
        q["service"] == service
        # A release can bring a rewritten query. It has no healthy past to compare with, so its own time counts.
        and (q["avg_ms_last_window"] > 2 * q["avg_ms_first_window"] or q["avg_ms_last_window"] > SLOW_QUERY_MS)
        for q in snapshot["queries"]
    ):
        return f"no database query of {service} is slow"
    if category == "resource_limit" and not any(now["restarts"] > before["restarts"] for now in after):
        return f"{service} was never killed or restarted"
    if category == "pool_exhaustion" and not any(
        now["pool_wait_p95_ms"] > before["pool_wait_p95_ms"] + 50 for now in after
    ):
        return f"{service} did not wait longer for database connections"
    if category == "bad_config" and not any(
        c["kind"] == "config" and c["service"] == service for c in snapshot["changes"]
    ):
        return f"no setting of {service} was changed"
    if category in ("code_bug", "api_contract") and not _release_changed_code(snapshot, service):
        return f"no recent release changed the code of {service}"
    return None


def problem(operation: dict[str, Any], snapshot: dict[str, Any]) -> str | None:
    """Why the measurements do not support this operation, or None when they do."""
    service, kind = operation["service"], operation["type"]
    if snapshot["health"]["healthy"]:
        return "every health check passes, so no change is justified"
    suffers = degraded(snapshot, service)
    # Wrong answers without errors show up only in the synthetic checks, not in the metrics of a service.
    silent = not any(degraded(snapshot, name) for name in snapshot["releases"])
    if kind == "set_config":
        restores = any(
            c["kind"] == "config"
            and (c["service"], c["key"], c["old"]) == (service, operation["key"], operation["value"])
            for c in snapshot["changes"]
        )
        return None if restores else "this does not restore a recorded earlier value of the setting"
    if kind == "run_migration":
        pending = {(m["id"], m["service"]) for m in snapshot["migrations"]["pending"]}
        return None if (operation["migration"], service) in pending else "this migration is not pending"
    if kind == "create_index":
        slow = any(
            q["service"] == service
            and f" {operation['table']} " in f"{q['sql']} "
            and q["avg_ms_last_window"] > 2 * q["avg_ms_first_window"]
            for q in snapshot["queries"]
        )
        return None if slow else f"no query of {service} on {operation['table']} became slower"
    if kind == "enable_fallback":
        failing = _external_failing(snapshot, service)
        return None if failing else f"the traces show no failing external provider of {service}"
    if kind in ("rollback_deployment", "apply_patch"):
        if not _release_changed_code(snapshot, service):
            return f"no recent release changed the code of {service}"
        # A broken response contract hurts the callers, not the service that changed.
        if suffers or silent or views.contract(snapshot, service)[1]["differences"]:
            return None
    elif suffers:
        return None
    return f"the metrics of {service} did not get worse"
