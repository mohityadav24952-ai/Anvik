"""The read-only MCP server for a real app. There is no write tool, so an approval could not change anything."""

from __future__ import annotations

import re
from collections import OrderedDict
from typing import Any, Literal

from mcp.server import MCPServer

from .sources import LiveApp, NotConnected, moment

Answer = dict[str, Any]
_FRAME = re.compile(r'File "([^"]+)", line (\d+), in (\S+)')
_LIBRARY = re.compile(r"site-packages|dist-packages|[/\\]\.venv[/\\]|[/\\]lib[/\\]python|<frozen")


def answer(summary: str, **data: Any) -> Answer:
    return {"summary": summary, "data": data}


def short(at: str) -> str:
    return moment(at).strftime("%d %b %H:%M")


def error_groups(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Errors with the same event, type and route count as one problem."""
    groups: OrderedDict[tuple[str, str, str], dict[str, Any]] = OrderedDict()
    for line in lines:
        if line["level"] not in ("error", "fatal"):
            continue
        kind = str(line["fields"].get("error_type") or line["fields"].get("error") or "")
        group = groups.setdefault(
            (line["event"], kind, line["route"]),
            {
                "event": line["event"],
                "type": kind,
                "route": line["route"],
                "count": 0,
                "first": line["at"],
                "trace": "",
            },
        )
        group["count"] += 1
        group["last"] = line["at"]
        group["trace"] = line["trace"] or group["trace"]
    return sorted(groups.values(), key=lambda g: -g["count"])


def own_frames(trace: str) -> list[dict[str, Any]]:
    """The lines of a traceback that belong to the app, not to a library."""
    return [
        {"file": path.replace("\\", "/"), "line": int(line), "function": name}
        for path, line, name in _FRAME.findall(trace)
        if not _LIBRARY.search(path)
    ]


def same_file(trace_path: str, repo_path: str) -> bool:
    """A server path and a repository path name the same file when their last parts agree."""
    ending = "/".join(trace_path.split("/")[-3:])
    return repo_path == ending or repo_path.endswith("/" + ending) or ending.endswith("/" + repo_path)


def last_line(trace: str) -> str:
    return next((line.strip()[:240] for line in reversed(trace.splitlines()) if line.strip()), "")


def build_watch_server(app: LiveApp) -> MCPServer:
    server = MCPServer("nidanix-watch", instructions="Read-only view of one real app.", log_level="ERROR")

    @server.tool()
    async def check_health() -> Answer:
        """Calls the app's own health pages."""
        pages = await app.health()
        text = " | ".join(f"{p['path']}: HTTP {p['status']} in {p['ms']} ms, {str(p['body'])[:400]}" for p in pages)
        return answer(text or "no health page is set", pages=pages, healthy=all(p["status"] == 200 for p in pages))

    @server.tool()
    async def get_traffic() -> Answer:
        """Requests, server errors and slow answers per route, from the log."""
        routes: dict[str, list[tuple[int, float]]] = {}
        for line in await app.logs():
            status, ms = line["fields"].get("status"), line["fields"].get("latency_ms")
            if isinstance(status, int) and isinstance(ms, int | float):
                routes.setdefault(line["route"], []).append((status, float(ms)))
        rows = []
        for route, seen in routes.items():
            times = sorted(ms for _, ms in seen)
            rows.append(
                {
                    "route": route,
                    "requests": len(seen),
                    "failed": sum(status >= 500 for status, _ in seen),
                    "p95_ms": round(times[min(len(times) - 1, int(len(times) * 0.95))]),
                }
            )
        rows.sort(key=lambda r: (-r["failed"], -r["p95_ms"]))
        total, failed = sum(r["requests"] for r in rows), sum(r["failed"] for r in rows)
        text = f"{total} requests in the last {app.hours} h, {failed} failed on the server"
        for r in rows[:6]:
            text += f" | {r['route']}: {r['requests']} requests, {r['failed']} failed, p95 {r['p95_ms']} ms"
        return answer(text, requests=total, failed=failed, routes=rows[:20])

    @server.tool()
    async def search_logs(level: Literal["error", "warn", "info"] = "error", contains: str = "") -> Answer:
        """Log lines grouped by problem. Use contains to look for a word."""
        lines = [
            line
            for line in await app.logs()
            if line["level"] == level
            and contains.lower() in f"{line['event']} {line['fields']} {line['trace']}".lower()
        ]
        if level != "error":
            counts: dict[str, int] = {}
            for line in lines:
                extra = {k: v for k, v in line["fields"].items() if k in ("error", "error_type", "provider", "tool")}
                text = f"{line['event']} {extra or ''}".strip()
                counts[text] = counts.get(text, 0) + 1
            top = sorted(counts.items(), key=lambda item: -item[1])[:10]
            return answer(" | ".join(f"x{n}: {t}" for t, n in top) or "no matching log lines", groups=top)
        groups = error_groups(lines)
        parts = []
        for g in groups[:5]:
            where = "; ".join(f"{f['file']}:{f['line']} in {f['function']}" for f in own_frames(g["trace"])[-3:])
            parts.append(
                f"x{g['count']} {g['event']} {g['type']} on {g['route'] or 'no route'}, "
                f"first {short(g['first'])}, last {short(g['last'])}. {last_line(g['trace'])} "
                f"at {where or 'unknown line'}"
            )
        return answer(" | ".join(parts) or "no matching log lines", groups=groups[:10])

    @server.tool()
    async def list_deploys() -> Answer:
        """The latest deploys with their commit."""
        rows = await app.deploys()
        text = " | ".join(f"{short(d['at'])} {d['sha'] or 'no commit'} {d['status']}" for d in rows)
        return answer(text or "no deploys found", deploys=rows)

    @server.tool()
    async def list_commits() -> Answer:
        """The latest commits and the files they changed."""
        rows = [{k: c[k] for k in ("sha", "at", "message", "files")} for c in await app.commits()]
        text = " | ".join(f'{c["sha"]} {short(c["at"])} "{c["message"][:110]}" {len(c["files"])} files' for c in rows)
        return answer(text or "no commits found", commits=rows)

    @server.tool()
    async def get_commit_diff(sha: str, file: str = "") -> Answer:
        """What one of the listed commits changed. Name a file to see only that file."""
        commit = next((c for c in await app.commits() if len(sha) >= 7 and sha.startswith(c["sha"])), None)
        if commit is None:
            raise NotConnected("this commit is not in the list")
        chosen = {name: patch for name, patch in commit["patches"].items() if not file or same_file(file, name)}
        text = "\n".join(f"{name}\n{patch}" for name, patch in chosen.items())
        return answer(f"{commit['sha']} {commit['message']}\n{text[:3500]}", sha=commit["sha"], files=list(chosen))

    @server.tool()
    async def match_errors_to_commits() -> Answer:
        """Compares the files in each traceback with the files that recent commits changed."""
        commits, deploys = await app.commits(), await app.deploys()
        matches = []
        for group in error_groups(await app.logs())[:5]:
            frames = own_frames(group["trace"])
            first = moment(group["first"])
            live = next((d["sha"] for d in deploys if d["sha"] and moment(d["at"]) <= first), None)
            touching = [
                c["sha"]
                for c in commits
                if moment(c["at"]) <= first and any(same_file(f["file"], name) for f in frames for name in c["files"])
            ]
            matches.append(
                {
                    "event": group["event"],
                    "type": group["type"],
                    "first": group["first"],
                    "live": live,
                    "commits": touching,
                }
            )
        text = " | ".join(
            f"{m['event']} {m['type']} started {short(m['first'])} while {m['live'] or 'an older commit'} was live, "
            f"commits that changed a file in its traceback: {', '.join(m['commits']) or 'none of the recent ones'}"
            for m in matches
        )
        return answer(text or "no errors to compare", matches=matches)

    return server
