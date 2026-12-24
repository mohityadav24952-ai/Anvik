"""One check of a real app: gather facts, let a model name the cause, and verify what it cites.

The practice cases showed no gain from a team of agents, so this starts with fixed data and one model.
The model may ask for a few more facts. It has no tool that can change anything.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any, Literal

import httpx
from mcp import Client
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ..llm.prompts import UNTRUSTED, clip, estimate_tokens, neutralise, render_evidence
from ..llm.router import LlmRouter, LlmUnavailable
from ..screen import screen_item
from ..settings import Settings
from .server import build_watch_server
from .sources import LiveApp, NotConnected, ReadOnlyClient, Target

FIRST_LOOK: tuple[tuple[str, dict[str, Any]], ...] = (
    ("check_health", {}),
    ("get_traffic", {}),
    ("search_logs", {"level": "error"}),
    ("match_errors_to_commits", {}),
    ("list_deploys", {}),
    ("list_commits", {}),
)
MAX_EXTRA_CALLS = 4

PROMPT = f"""You are an incident analyst for a real web app that is in use. You can only read.
{UNTRUSTED}
Name the most likely cause of the server errors or failed health checks. A commit is a suspect only if its code explains the error, not because it is recent. Look at the diff before you blame a commit. If the evidence is weak, use "unknown" and say what is missing.
Answer with one JSON object and nothing else.
To read more: {{"action": "tool", "tool": "name", "arguments": {{}}}}
To finish: {{"action": "answer", "status": "problem|unknown", "cause": "2 sentences", "commit": "7 characters or null", "confidence": 0.0, "evidence": ["E1"], "suggestion": "what the developer should change or check"}}"""


class Step(BaseModel):
    model_config = ConfigDict(extra="ignore")
    action: Literal["tool", "answer"]
    tool: str = ""
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: Literal["problem", "unknown"] = "unknown"
    cause: str = Field(default="", max_length=1200)
    commit: str | None = None
    confidence: float = Field(default=0, ge=0, le=1)
    evidence: list[str] = Field(default_factory=list, max_length=12)
    suggestion: str = Field(default="", max_length=1200)

    @field_validator("arguments", mode="before")
    @classmethod
    def no_null(cls, value: Any) -> Any:
        return value or {}


def fault(step: Step, ledger: list[dict[str, Any]]) -> str | None:
    """Why an answer is refused. A model may not cite evidence or commits that do not exist."""
    known = {item["id"]: item for item in ledger if not item["failed"]}
    if step.status == "unknown":
        return None
    if not step.cause:
        return "cause is empty"
    if not step.evidence or any(e not in known for e in step.evidence):
        return f"cite only these evidence ids: {', '.join(known)}"
    if step.commit:
        listed = [c["sha"] for i in known.values() if i["tool"] == "list_commits" for c in i["data"]["commits"]]
        if not any(step.commit.startswith(sha) for sha in listed):
            return "this commit is not in the list of commits"
        read = [i["data"]["sha"] for i in known.values() if i["tool"] == "get_commit_diff"]
        if not any(step.commit.startswith(sha) for sha in read):
            return "read the diff of this commit with get_commit_diff before you blame it"
    return None


async def run_check(app: LiveApp, router: LlmRouter | None, budget: int = 5000) -> dict[str, Any]:
    ledger: list[dict[str, Any]] = []
    limits: list[str] = []
    models: list[str] = []
    tokens = 0

    async with Client(build_watch_server(app)) as client:

        async def look(tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
            result = await client.call_tool(tool, arguments)
            item = {"id": f"E{len(ledger) + 1}", "tool": tool, "arguments": arguments}
            if result.is_error or not result.structured_content:
                text = result.content[0].text if result.content else "no answer"
                item |= {"summary": f"NOT AVAILABLE: {text.split(': ', 1)[-1][:200]}", "data": {}, "failed": True}
            else:
                item |= {**result.structured_content, "failed": False}
            ledger.append(item)
            return item

        for tool, arguments in FIRST_LOOK:
            item = await look(tool, arguments)
            if item["failed"]:
                limits.append(item["summary"].removeprefix("NOT AVAILABLE: "))
        found = {item["tool"]: item for item in ledger}
        health, traffic, errors = found["check_health"], found["get_traffic"], found["search_logs"]
        sick = health["failed"] or not health["data"]["healthy"]
        sick = sick or bool(errors["data"].get("groups")) or bool(traffic["data"].get("failed"))
        verdict = Step(action="answer")
        # Without the log nobody can say that the app is fine, only that its health pages answer.
        status = "problem" if sick else "logs_missing" if errors["failed"] else "healthy"
        if sick and (router is None or not router.available):
            limits.append("No language model is configured, so no cause was named.")
        elif sick:
            tools = "\n".join(
                f"- {t.name}({', '.join(t.input_schema.get('properties', {}))}): {t.description}"
                for t in (await client.list_tools()).tools
            )
            last_error, extra = "", 0
            for _ in range(MAX_EXTRA_CALLS + 4):
                seen = [screen_item(item) for item in ledger]
                user = (
                    f"APP: {app.target.name}\nTOOLS:\n{tools}\nTool calls left: {MAX_EXTRA_CALLS - extra}\n\n"
                    f"<evidence>\n{render_evidence(seen, budget)}\n</evidence>"
                )
                if last_error:
                    user += f"\nYour last answer was refused: {clip(neutralise(last_error), 300)}"
                try:
                    done = await router.complete("strong", PROMPT, user, estimate_tokens(PROMPT + user))
                except LlmUnavailable as reason:
                    limits.append(f"The language model is not available: {reason}")
                    break
                tokens += done.prompt_tokens + done.completion_tokens
                models.append(done.model)
                try:
                    step = Step.model_validate(done.data)
                except ValidationError as error:
                    last_error = f"{error.errors()[0]['loc']}: {error.errors()[0]['msg']}"
                    continue
                if step.action == "tool":
                    if extra >= MAX_EXTRA_CALLS:
                        last_error = "no tool calls are left, so answer now"
                        continue
                    extra += 1
                    item = await look(step.tool, step.arguments)
                    last_error = item["summary"] if item["failed"] else ""
                    continue
                if last_error := fault(step, ledger) or "":
                    continue
                verdict = step
                break
            else:
                limits.append("The model gave no answer that passed the checks, so no cause is shown.")

    return {
        "app": app.target.name,
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "hours": app.hours,
        "status": status,
        "cause": verdict.cause,
        "cause_status": verdict.status if verdict.cause else None,
        "commit": verdict.commit[:7] if verdict.commit else None,
        "confidence": verdict.confidence,
        "cited": verdict.evidence,
        "suggestion": verdict.suggestion,
        "limits": list(dict.fromkeys(limits)),
        "models": list(dict.fromkeys(models)),
        "tokens": tokens,
        "evidence": [
            {**{k: i[k] for k in ("id", "tool", "arguments", "failed")}, "summary": i["summary"]} for i in ledger
        ],
    }


@asynccontextmanager
async def open_app(settings: Settings, hours: int = 24, transport: Any = None) -> AsyncIterator[LiveApp]:
    target = Target.from_settings(settings)
    if target is None:
        raise ValueError("No app is set. Add WATCH_HEALTH_URLS or WATCH_GITHUB_REPO to backend/.env.")
    key, token = settings.render_api_key, settings.github_token
    # A free server that sleeps can need a minute for its first answer.
    async with httpx.AsyncClient(timeout=httpx.Timeout(90, connect=15), transport=transport) as client:
        yield LiveApp(
            target,
            ReadOnlyClient(client, target.hosts),
            key.get_secret_value() if key else "",
            token.get_secret_value() if token else "",
            hours,
        )


async def check_app(
    settings: Settings, router: LlmRouter | None, hours: int = 24, transport: Any = None
) -> dict[str, Any]:
    async with open_app(settings, hours, transport) as app:
        return await run_check(app, router)


async def public_status(settings: Settings, transport: Any = None) -> dict[str, Any]:
    """What any visitor may see: whether the app answers, and which commit was deployed last."""
    async with open_app(settings, transport=transport) as app:
        pages = [{k: p[k] for k in ("path", "status", "ms")} for p in await app.health()]
        try:
            deploy = next(({k: d[k] for k in ("sha", "at")} for d in await app.deploys()), None)
        except NotConnected:
            deploy = None
        return {
            "app": app.target.name,
            "pages": pages,
            "deploy": deploy,
            "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }


def to_markdown(report: dict[str, Any]) -> str:
    lines = [f"# {report['app']}: {report['status']}", "", f"Checked {report['checked_at']}, last {report['hours']} h."]
    if report["cause"]:
        lines += ["", f"**Likely cause:** {report['cause']}", "", f"**Suggestion:** {report['suggestion']}"]
        lines += ["", f"Commit: {report['commit'] or 'none'}. Based on {', '.join(report['cited']) or 'nothing'}."]
    lines += [f"- Limit: {text}" for text in report["limits"]]
    lines += ["", "## Evidence", ""]
    lines += [f"- {i['id']} {i['tool']} {json.dumps(i['arguments'])}: {i['summary']}" for i in report["evidence"]]
    return "\n".join(lines) + "\n"
