"""Runs the demo shop outside this process so it never shares memory or secrets with the API."""

from __future__ import annotations

import asyncio
import base64
import gzip
import io
import json
import os
import subprocess
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path
from typing import Any, Protocol

import httpx

from .settings import SHOP_DIR, Settings

RUNNER = SHOP_DIR / "shoplite" / "runner.py"
MAX_RESULT_BYTES = 20_000_000


class SandboxError(RuntimeError):
    pass


class Sandbox(Protocol):
    async def run(self, job: dict[str, Any]) -> dict[str, Any]: ...


def contains_patch(job: dict[str, Any]) -> bool:
    return any(e.get("operation", {}).get("type") == "apply_patch" for e in job.get("events", []))


def _parse(raw: str | bytes) -> dict[str, Any]:
    if len(raw) > MAX_RESULT_BYTES:
        raise SandboxError("sandbox result is too large")
    try:
        result = json.loads(raw)
    except ValueError as error:
        raise SandboxError("sandbox returned invalid JSON") from error
    if not result.get("ok"):
        raise SandboxError(str(result.get("error", "sandbox failed"))[:300])
    return result["snapshot"]


def clean_environment() -> dict[str, str]:
    """Only what Windows needs to start a process. No keys, tokens or URLs."""
    return {name: os.environ[name] for name in ("SYSTEMROOT", "WINDIR") if name in os.environ}


class SubprocessSandbox:
    """Isolated Python process with an empty environment.

    This protects against accidents. It is not a security boundary for hostile code because the child
    has the same operating system user.
    """

    def __init__(self, timeout: int):
        self._timeout = timeout
        self._slots = asyncio.Semaphore(1)

    async def run(self, job: dict[str, Any]) -> dict[str, Any]:
        async with self._slots:
            return await asyncio.to_thread(self._run, job)

    def _run(self, job: dict[str, Any]) -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="nidanix-") as folder:
            source, target = Path(folder, "job.json"), Path(folder, "result.json")
            source.write_text(json.dumps(job), encoding="utf-8")
            try:
                done = subprocess.run(
                    [sys.executable, "-I", "-B", str(RUNNER), str(source), str(target)],
                    cwd=folder,
                    env=clean_environment(),
                    timeout=self._timeout,
                    capture_output=True,
                    check=False,
                )
            except subprocess.TimeoutExpired as error:
                raise SandboxError(f"sandbox stopped after {self._timeout} seconds") from error
            if done.returncode != 0 or not target.exists():
                raise SandboxError("sandbox process failed")
            return _parse(target.read_bytes())


class GitHubSandbox:
    """Runs the job in a GitHub Actions workflow that has no secrets and no write permission."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None, poll_seconds: float = 4):
        if not settings.github_token or not settings.github_repo:
            raise SandboxError("GITHUB_TOKEN and GITHUB_REPO are required for the GitHub sandbox")
        self._repo, self._ref, self._poll = settings.github_repo, settings.github_ref, poll_seconds
        self._client = client or httpx.AsyncClient(timeout=30)
        self._headers = {
            "Authorization": f"Bearer {settings.github_token.get_secret_value()}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    async def _get(self, path: str, **params: Any) -> dict[str, Any]:
        response = await self._client.get(
            f"https://api.github.com/repos/{self._repo}{path}", headers=self._headers, params=params
        )
        if response.status_code >= 400:
            raise SandboxError(f"GitHub answered {response.status_code} for {path.split('?')[0]}")
        return response.json()

    async def run(self, job: dict[str, Any]) -> dict[str, Any]:
        request_id = uuid.uuid4().hex
        payload = base64.b64encode(gzip.compress(json.dumps(job).encode())).decode()
        if len(payload) > 60_000:
            raise SandboxError("sandbox job is too large")
        response = await self._client.post(
            f"https://api.github.com/repos/{self._repo}/actions/workflows/sandbox.yml/dispatches",
            headers=self._headers,
            json={"ref": self._ref, "inputs": {"request_id": request_id, "payload": payload}},
        )
        if response.status_code >= 300:
            raise SandboxError(f"could not start the sandbox workflow (HTTP {response.status_code})")
        for _ in range(int(600 / self._poll) if self._poll else 50):
            await asyncio.sleep(self._poll)
            runs = await self._get("/actions/workflows/sandbox.yml/runs", per_page=30, event="workflow_dispatch")
            run = next((r for r in runs["workflow_runs"] if request_id in (r.get("display_title") or "")), None)
            if run and run["status"] == "completed":
                return await self._download(run, request_id)
        raise SandboxError("sandbox workflow did not finish in time")

    async def _download(self, run: dict[str, Any], request_id: str) -> dict[str, Any]:
        if run["conclusion"] != "success":
            raise SandboxError(f"sandbox workflow ended with {run['conclusion']}")
        listing = await self._get(f"/actions/runs/{run['id']}/artifacts")
        artifact = next((a for a in listing["artifacts"] if a["name"] == f"result-{request_id}"), None)
        if artifact is None:
            raise SandboxError("sandbox workflow produced no result")
        # GitHub redirects to storage. The token must not be forwarded to that host.
        first = await self._client.get(
            f"https://api.github.com/repos/{self._repo}/actions/artifacts/{artifact['id']}/zip",
            headers=self._headers,
            follow_redirects=False,
        )
        archive = await self._client.get(first.headers["location"]) if first.is_redirect else first
        if archive.status_code >= 400:
            raise SandboxError("could not download the sandbox result")
        with zipfile.ZipFile(io.BytesIO(archive.content)) as bundle:
            info = bundle.getinfo("result.json")
            if info.file_size > MAX_RESULT_BYTES:
                raise SandboxError("sandbox result is too large")
            return _parse(bundle.read(info))


class RoutingSandbox:
    """Trusted code runs locally. Model-written patches need the GitHub job when hosted."""

    def __init__(self, settings: Settings):
        self._local = SubprocessSandbox(settings.sandbox_timeout_seconds)
        self._remote = GitHubSandbox(settings) if settings.sandbox_mode == "github" else None
        self._production = settings.app_env == "production"

    @property
    def patches_allowed(self) -> bool:
        return self._remote is not None or not self._production

    async def run(self, job: dict[str, Any]) -> dict[str, Any]:
        if not contains_patch(job):
            return await self._local.run(job)
        if self._remote:
            return await self._remote.run(job)
        if self._production:
            raise SandboxError("patches are disabled because no isolated sandbox is configured")
        return await self._local.run(job)
