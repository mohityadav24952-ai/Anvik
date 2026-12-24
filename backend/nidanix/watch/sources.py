"""Reads a real, running app: its health pages, its host's logs and its public GitHub history.

Nothing in this package can change the app. Every request goes through ReadOnlyClient, which can only send GET.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

import httpx
from mcp.server.mcpserver.exceptions import ToolError

from ..settings import Settings
from .redact import redact, redact_value

GITHUB = "https://api.github.com"
RENDER = "https://api.render.com/v1"
MAX_LOG_PAGES = 10


class NotConnected(ToolError):
    """This source is not set up, or it refused to answer. The text is safe to show."""


class ReadOnlyClient:
    """Sends GET requests to the listed hosts, and nothing else."""

    def __init__(self, client: httpx.AsyncClient, hosts: set[str]):
        self._client, self.hosts = client, hosts

    async def get(self, url: str, params: Any = None, headers: dict[str, str] | None = None) -> httpx.Response:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname not in self.hosts:
            raise PermissionError(f"reading from {parts.hostname} is not allowed")
        return await self._client.get(url, params=params, headers=headers, follow_redirects=False)


@dataclass(frozen=True)
class Target:
    name: str
    health_urls: tuple[str, ...]
    repo: str
    render_service: str

    @classmethod
    def from_settings(cls, settings: Settings) -> Target | None:
        urls = tuple(u.strip() for u in settings.watch_health_urls.split(",") if u.strip())
        if not urls and not settings.watch_github_repo:
            return None
        return cls(settings.watch_name, urls, settings.watch_github_repo, settings.watch_render_service)

    @property
    def hosts(self) -> set[str]:
        return {urlsplit(u).hostname or "" for u in self.health_urls} | {"api.github.com", "api.render.com"}


def moment(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def tidy_route(route: str) -> str:
    """One name for all requests of a route, without ids."""
    route = re.sub(r"/(?:\d+|[0-9a-f]{8,}|<id>)(?=/|$)", "/<id>", redact(route.split("?")[0]))
    return route[:120]


def parse_line(item: dict[str, Any]) -> dict[str, Any]:
    """One log line. JSON logs keep their fields. Everything is redacted here, before any other code sees it."""
    message = str(item.get("message", ""))
    fields: dict[str, Any] = {}
    if message.lstrip().startswith("{"):
        try:
            fields = json.loads(message)
        except ValueError:
            fields = {}
    trace = str(fields.pop("exception", "") or "")
    level = str(fields.pop("level", "") or "").lower()
    event = str(fields.pop("event", "") or "") or message
    if not level:
        level = "error" if re.search(r"\b(ERROR|CRITICAL|Traceback|Exception)\b", message) else "info"
    route = tidy_route(str(fields.pop("route", "") or ""))
    fields.pop("timestamp", None)
    return {
        "at": str(item["timestamp"]),
        "level": {"warning": "warn", "critical": "error"}.get(level, level),
        "event": redact(event)[:400],
        "route": route,
        "trace": redact(trace)[-4000:],
        "fields": redact_value(fields),
    }


@dataclass
class LiveApp:
    """Fetches each source at most once per check, so one check sees one consistent picture."""

    target: Target
    client: ReadOnlyClient
    render_key: str = ""
    github_token: str = ""
    hours: int = 24
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    _cache: dict[str, Any] = field(default_factory=dict)

    async def _once(self, name: str, load: Callable[[], Any]) -> Any:
        if name not in self._cache:
            try:
                self._cache[name] = await load()
            except NotConnected as reason:
                self._cache[name] = reason
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
                self._cache[name] = NotConnected(f"{name} could not be read ({type(error).__name__})")
        value = self._cache[name]
        if isinstance(value, NotConnected):
            raise value
        return value

    async def health(self) -> list[dict[str, Any]]:
        async def load() -> list[dict[str, Any]]:
            found = []
            for url in self.target.health_urls:
                started = time.perf_counter()
                page: dict[str, Any] = {"path": urlsplit(url).path, "status": None, "body": None}
                try:
                    response = await self.client.get(url)
                    page["status"] = response.status_code
                    try:
                        page["body"] = redact_value(response.json())
                    except ValueError:
                        page["body"] = redact(response.text[:200])
                except httpx.HTTPError as error:
                    page["body"] = f"no answer ({type(error).__name__})"
                page["ms"] = round((time.perf_counter() - started) * 1000)
                found.append(page)
            return found

        return await self._once("health pages", load)

    async def _github(self, path: str, **params: Any) -> Any:
        headers = {"Accept": "application/vnd.github+json"}
        if self.github_token:
            headers["Authorization"] = f"Bearer {self.github_token}"
        response = await self.client.get(f"{GITHUB}/repos/{self.target.repo}{path}", params, headers)
        if response.status_code in (403, 429):
            raise NotConnected("GitHub's free request limit is reached. Try again within an hour.")
        if response.status_code != 200:
            raise NotConnected(f"GitHub answered HTTP {response.status_code} for this repository")
        return response.json()

    async def commits(self) -> list[dict[str, Any]]:
        async def load() -> list[dict[str, Any]]:
            if not self.target.repo:
                raise NotConnected("no GitHub repository is set")
            found = []
            for row in await self._github("/commits", per_page=8):
                detail = await self._github(f"/commits/{row['sha']}")
                found.append(
                    {
                        "sha": row["sha"][:7],
                        "at": row["commit"]["committer"]["date"],
                        "message": redact(row["commit"]["message"].split("\n")[0])[:200],
                        "files": [f["filename"] for f in detail.get("files", [])],
                        "patches": {f["filename"]: redact(f.get("patch", "")) for f in detail.get("files", [])},
                    }
                )
            return found

        return await self._once("commits", load)

    async def _render(self, path: str, params: Any = None) -> Any:
        if not self.render_key:
            raise NotConnected("logs are not connected, because no Render key is set")
        response = await self.client.get(f"{RENDER}{path}", params, {"Authorization": f"Bearer {self.render_key}"})
        if response.status_code in (401, 403):
            raise NotConnected("Render does not accept this key, or the key may not read this")
        if response.status_code != 200:
            raise NotConnected(f"Render answered HTTP {response.status_code}")
        return response.json()

    async def _service(self) -> dict[str, Any]:
        async def load() -> dict[str, Any]:
            rows = [r["service"] for r in await self._render("/services", {"limit": 100})]
            service = next((s for s in rows if s["name"] == self.target.render_service), None)
            if service is None:
                raise NotConnected("this Render key does not show the service")
            return {"id": service["id"], "owner": service["ownerId"]}

        return await self._once("Render service", load)

    async def deploys(self) -> list[dict[str, Any]]:
        """From Render when a key is set, otherwise from GitHub's public list."""

        async def load() -> list[dict[str, Any]]:
            if self.render_key:
                service = await self._service()
                rows = [r["deploy"] for r in await self._render(f"/services/{service['id']}/deploys", {"limit": 10})]
                return [
                    {
                        "sha": ((d.get("commit") or {}).get("id") or "")[:7],
                        "at": d.get("finishedAt") or d.get("createdAt"),
                        "status": d.get("status", "unknown"),
                    }
                    for d in rows
                ]
            if not self.target.repo:
                raise NotConnected("no source for deploys is set")
            rows = await self._github("/deployments", per_page=10)
            return [{"sha": d["sha"][:7], "at": d["created_at"], "status": "created"} for d in rows]

        return await self._once("deploys", load)

    async def logs(self) -> list[dict[str, Any]]:
        async def load() -> list[dict[str, Any]]:
            service = await self._service()
            end = self.clock()
            window = {"startTime": (end - timedelta(hours=self.hours)).isoformat(), "endTime": end.isoformat()}
            lines: list[dict[str, Any]] = []
            for _ in range(MAX_LOG_PAGES):
                page = await self._render(
                    "/logs", {"ownerId": service["owner"], "resource": service["id"], "limit": 100, **window}
                )
                lines += [parse_line(item) for item in page["logs"]]
                if not page.get("hasMore"):
                    break
                window = {"startTime": page["nextStartTime"], "endTime": page["nextEndTime"]}
            return sorted(lines, key=lambda line: moment(line["at"]))

        return await self._once("logs", load)
