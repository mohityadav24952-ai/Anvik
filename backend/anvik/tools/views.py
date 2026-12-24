"""Turns a raw telemetry snapshot into tool answers, each with a short deterministic summary."""

from __future__ import annotations

import difflib
import re
from collections import OrderedDict
from typing import Any

SERVICES = ("storefront", "orders", "pricing", "inventory")
Answer = tuple[str, dict[str, Any]]


def clock(ms: float) -> str:
    return f"{int(ms // 60000):02d}:{int(ms % 60000 // 1000):02d}"


def require_service(service: str) -> str:
    if service not in SERVICES:
        raise ValueError(f"service must be one of {', '.join(SERVICES)}")
    return service


def _change(before: float, after: float) -> str:
    return f"{before:g}->{after:g}"


def overview(snapshot: dict) -> Answer:
    first, last = snapshot["metrics"][2], snapshot["metrics"][-1]
    health = snapshot["health"]
    data = {
        "healthy": health["healthy"],
        "failed_checks": [k for k, ok in health["checks"].items() if not ok],
        "slo": health["slo"],
        "error_rate": [first["error_rate"], last["error_rate"]],
        "p95_ms": [first["p95_ms"], last["p95_ms"]],
        "requests": [first["requests"], last["requests"]],
        "synthetic_check_failures": last["probe_failures"],
        "depends_on": snapshot["topology"],
    }
    status = (
        "HEALTHY, all checks pass" if data["healthy"] else "UNHEALTHY, failing: " + ", ".join(data["failed_checks"])
    )
    return (
        f"{status}. error rate {_change(*data['error_rate'])}, p95 ms {_change(*data['p95_ms'])}, "
        f"requests/min {_change(*data['requests'])}, synthetic check failures {last['probe_failures']}"
    ), data


def metrics(snapshot: dict) -> Answer:
    before, after = snapshot["metrics"][2]["services"], snapshot["metrics"][-1]["services"]
    rows, lines = {}, []
    for name in SERVICES:
        b, a = before[name], after[name]
        restarts = sum(w["services"][name]["restarts"] for w in snapshot["metrics"][3:])
        rows[name] = {
            key: [b[key], a[key]]
            for key in ("error_rate", "p95_ms", "pool_wait_p95_ms", "pool_in_use", "pool_size", "memory_mb", "version")
        }
        rows[name]["restarts"] = restarts
        lines.append(
            f"{name}: err {_change(b['error_rate'], a['error_rate'])}, p95 {_change(b['p95_ms'], a['p95_ms'])}ms, "
            f"pool wait {_change(b['pool_wait_p95_ms'], a['pool_wait_p95_ms'])}ms "
            f"(size {a['pool_size']}), mem {_change(b['memory_mb'], a['memory_mb'])}MB, restarts {restarts}"
        )
    return "before->now | " + " | ".join(lines), {"services": rows}


def _pattern(message: str) -> str:
    return re.sub(r"\b\d+(\.\d+)?\b", "#", message)


def logs(snapshot: dict, service: str | None = None, level: str | None = None, contains: str | None = None) -> Answer:
    if service:
        require_service(service)
    groups: OrderedDict[tuple[str, str, str], dict[str, Any]] = OrderedDict()
    for entry in snapshot["logs"]:
        if (service and entry["service"] != service) or (level and entry["level"] != level):
            continue
        if contains and contains.lower() not in entry["message"].lower():
            continue
        key = (entry["service"], entry["level"], _pattern(entry["message"]))
        group = groups.setdefault(
            key,
            {
                "service": key[0],
                "level": key[1],
                "example": entry["message"][:300],
                "count": 0,
                "first": clock(entry["at_ms"]),
                "fields": {k: str(v)[:200] for k, v in entry["fields"].items()},
            },
        )
        group["count"] += 1
        group["last"] = clock(entry["at_ms"])
        agent = str(entry["fields"].get("user_agent", ""))
        if len(agent) > 60:
            group["fields"]["user_agent"] = agent[:260]
    order = {"fatal": 0, "error": 1, "warn": 2, "info": 3}
    top = sorted(groups.values(), key=lambda g: (order.get(g["level"], 4), -g["count"]))[:12]
    if not top:
        return "no matching log lines", {"groups": []}

    def seen(group: dict[str, Any]) -> str:
        """Old errors stay in the log. After a fix it matters whether a message still appears."""
        return f" last {group['last']}" if snapshot["operations"] else ""

    text = " | ".join(
        f"[{g['level']}] {g['service']} x{g['count']} first {g['first']}{seen(g)}: {g['example'][:190]}"
        for g in top[:7]
    )
    return text, {"groups": top}


def traces(snapshot: dict, kind: str = "failed") -> Answer:
    if kind not in ("failed", "slow"):
        raise ValueError("kind must be failed or slow")
    recent = [t for t in snapshot["traces"] if (t["status"] >= 500) == (kind == "failed")]
    chosen = sorted(recent[-4:], key=lambda t: -t["ms"])[:2]
    if not chosen:
        return f"no {kind} traces in the recent windows", {"traces": []}
    parts = []
    for trace in chosen:
        spans = sorted(trace["spans"], key=lambda s: (s["error"] is None, -s["ms"]))[:5]
        parts.append(
            f"{trace['route']} HTTP {trace['status']} {trace['ms']}ms: "
            + "; ".join(
                f"{s['service']}/{s['operation']} {s['ms']}ms" + (f" ERR {s['error'][:140]}" if s["error"] else "")
                for s in spans
            )
        )
    return " | ".join(parts), {"traces": chosen}


def changes(snapshot: dict) -> Answer:
    lines = []
    for item in snapshot["changes"]:
        extra = ""
        if item["kind"] == "deployment":
            extra = f" {item['from_version']}->{item['to_version']}"
        elif item["kind"] == "config":
            extra = f" {item['key']}: {item['old']!r}->{item['new']!r}"
        lines.append(f'{clock(item["at_ms"])} {item["kind"]} {item["service"]}{extra} "{item["summary"][:220]}"')
    return " | ".join(lines) or "no changes recorded", {"changes": snapshot["changes"]}


def config(snapshot: dict, service: str) -> Answer:
    values = snapshot["config"][require_service(service)]
    return ", ".join(f"{k}={v!r}" for k, v in values.items()), {"service": service, "config": values}


def release_diff(snapshot: dict, service: str) -> Answer:
    release = snapshot["releases"][require_service(service)]
    if not release["previous_source"]:
        return f"{service} {release['version']} has no earlier release", {
            "service": service,
            "diff": "",
            **_versions(release),
        }
    diff = "\n".join(
        difflib.unified_diff(
            release["previous_source"].splitlines(),
            release["source"].splitlines(),
            f"{service} {release['previous_version']}",
            f"{service} {release['version']}",
            lineterm="",
            n=1,
        )
    )
    return f"{service} {release['previous_version']}->{release['version']}\n{diff[:1800]}", {
        "service": service,
        "diff": diff,
        **_versions(release),
    }


def _versions(release: dict) -> dict:
    return {"version": release["version"], "previous_version": release["previous_version"]}


def source(snapshot: dict, service: str) -> Answer:
    release = snapshot["releases"][require_service(service)]
    text = "\n".join(f"{i:3} {line}" for i, line in enumerate(release["source"].splitlines(), 1))
    return f"{service} {release['version']}\n{text}", {"service": service, "source": release["source"]}


def contract(snapshot: dict, service: str) -> Answer:
    release = snapshot["releases"][require_service(service)]
    before, after = release["previous_contract"], release["contract"]
    differences = []
    for route in sorted(set(after) | set(before or {})):
        old, new = (before or after).get(route, {}), after.get(route, {})
        differences += [f"{route}.{f}: removed (was {old[f]})" for f in old if f not in new]
        differences += [f"{route}.{f}: added ({new[f]})" for f in new if f not in old]
        differences += [f"{route}.{f}: type {old[f]} -> {new[f]}" for f in new if f in old and old[f] != new[f]]
    text = "BREAKING CHANGES: " + "; ".join(differences) if differences else "response contract unchanged"
    return f"{service} {release['version']}: {text}", {
        "service": service,
        "contract": after,
        "differences": differences,
    }


def database(snapshot: dict, service: str) -> Answer:
    require_service(service)
    tables = {n: t for n, t in snapshot["tables"].items() if t["owner"] == service}
    pending = [m["id"] for m in snapshot["migrations"]["pending"] if m["service"] == service]
    text = (
        "; ".join(
            f"{n}({', '.join(t['columns'])}) rows={t['rows']} indexes={t['indexes'] or 'none'}"
            for n, t in tables.items()
        )
        or f"{service} owns no tables"
    )
    return f"{text}. pending migrations: {pending or 'none'}", {"tables": tables, "pending_migrations": pending}


def queries(snapshot: dict, service: str) -> Answer:
    require_service(service)
    rows = sorted((q for q in snapshot["queries"] if q["service"] == service), key=lambda q: -q["avg_ms_last_window"])
    text = " | ".join(
        f"{q['sql'][:150]} -> avg {_change(q['avg_ms_first_window'], q['avg_ms_last_window'])}ms, "
        f"{q['calls_last_window']} calls/min, plan: {q['plan'][:110]}"
        for q in rows[:4]
    )
    return text or f"{service} runs no queries", {"queries": rows}
