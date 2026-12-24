"""Chooses a free provider for each call, respects its limits, and falls back when it fails."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from ..db import Database, QuotaUsage
from ..settings import Settings

log = logging.getLogger(__name__)
BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openrouter": "https://openrouter.ai/api/v1",
}
MAX_OUTPUT_TOKENS = 1_500
DAILY_LIMIT = re.compile(r"per[ _-]?day", re.IGNORECASE)  # used by Gemini, Groq and OpenRouter
DAILY_PAUSE = 3_600  # then ask again, because providers reset at different hours


class LlmUnavailable(RuntimeError):
    """No configured provider can answer right now."""

    def __init__(self, message: str, retry_after: float = 60, daily: bool = False, outputs: list[str] | None = None):
        super().__init__(message)
        self.retry_after, self.daily, self.outputs = retry_after, daily, outputs or []


class CallError(RuntimeError):
    def __init__(
        self,
        message: str,
        retry_after: float | None = None,
        permanent: bool = False,
        output: str = "",
        daily: bool = False,
    ):
        super().__init__(message)
        self.retry_after, self.permanent, self.output, self.daily = retry_after, permanent, output, daily


@dataclass(frozen=True)
class Limits:
    rpm: int
    rpd: int
    tpm: int
    tpd: int


# Conservative starting values. Free limits change, so check your own provider console.
DEFAULT_LIMITS = {
    "groq": Limits(10, 100, 8_000, 200_000),
    "gemini:flash-lite": Limits(15, 500, 250_000, 10_000_000),
    "gemini": Limits(5, 20, 250_000, 5_000_000),
    "openrouter": Limits(20, 50, 100_000, 5_000_000),
}


def limits_for(provider: str, model: str) -> Limits:
    if provider == "gemini" and "flash-lite" in model:
        return DEFAULT_LIMITS["gemini:flash-lite"]
    return DEFAULT_LIMITS[provider]


@dataclass
class Route:
    provider: str
    model: str
    key: str
    limits: Limits
    recent: deque[tuple[float, int]] = field(default_factory=deque)
    failures: int = 0
    open_until: float = 0.0
    daily_until: float = 0.0  # the provider said that the daily limit is reached

    @property
    def name(self) -> str:
        return f"{self.provider}:{self.model}"

    def wait_time(self, tokens: int, clock: float) -> float:
        """Seconds until this route may be used."""
        while self.recent and self.recent[0][0] <= clock - 60:
            self.recent.popleft()
        wait = max(0.0, self.open_until - clock)
        if len(self.recent) >= self.limits.rpm:
            wait = max(wait, self.recent[-self.limits.rpm][0] + 60 - clock)
        used = sum(count for _, count in self.recent)
        for at, count in self.recent:
            if used + tokens <= self.limits.tpm:
                break
            used -= count
            wait = max(wait, at + 60 - clock)
        return wait

    def failed(self, clock: float, retry_after: float | None) -> None:
        self.failures += 1
        if retry_after is not None:
            self.open_until = clock + min(retry_after, 300)
        elif self.failures >= 3:
            self.open_until = clock + 60


@dataclass(frozen=True)
class Completion:
    provider: str
    model: str
    data: dict[str, Any]
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    failures: list[str]
    outputs: list[str] = field(default_factory=list)  # text the model wrote that was not usable JSON


def parse_json_object(text: str) -> dict[str, Any]:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in the answer")
    value, _ = json.JSONDecoder().raw_decode(text[start:])
    if not isinstance(value, dict):
        raise ValueError("answer is not a JSON object")
    return value


def build_routes(settings: Settings, spec: str) -> list[Route]:
    keys = {"groq": settings.groq_api_key, "gemini": settings.gemini_api_key, "openrouter": settings.openrouter_api_key}
    routes = []
    for item in filter(None, (part.strip() for part in spec.split(","))):
        provider, _, model = item.partition(":")
        if provider not in BASE_URLS or not model:
            raise ValueError(f"invalid LLM route: {item}")
        key = keys[provider]
        if key and key.get_secret_value():
            routes.append(Route(provider, model, key.get_secret_value(), limits_for(provider, model)))
    return routes


def request_body(route: Route, system: str, user: str, max_tokens: int = MAX_OUTPUT_TOKENS) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": route.model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "response_format": {"type": "json_object"},
        "max_tokens": max_tokens,
        "temperature": 0,
    }
    if route.provider == "groq" and "qwen" in route.model:
        body |= {"reasoning_effort": "low", "reasoning_format": "hidden"}
    elif route.provider == "groq" and "gpt-oss" in route.model:
        body |= {"reasoning_effort": "low", "include_reasoning": False}
    elif route.provider == "gemini":
        body |= {"reasoning_effort": "low"}
    return body


class LlmRouter:
    def __init__(
        self,
        database: Database,
        fast: list[Route],
        strong: list[Route],
        client: httpx.AsyncClient | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        known: dict[str, Route] = {}
        self._routes = {
            tier: [known.setdefault(r.name, r) for r in routes] for tier, routes in (("fast", fast), ("strong", strong))
        }
        self._database, self._clock, self._sleep = database, clock, sleep
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10))
        self._lock = asyncio.Lock()

    @property
    def available(self) -> bool:
        return any(self._routes.values())

    def names(self) -> dict[str, list[str]]:
        return {tier: [r.name for r in routes] for tier, routes in self._routes.items()}

    async def _reserve(self, route: Route, tokens: int) -> bool:
        """Count the request before sending it, so a crash can only over-count."""
        day = datetime.now(UTC).date()
        try:
            async with self._database.session() as session:
                if await session.get(QuotaUsage, (day, route.name)) is None:
                    session.add(QuotaUsage(day=day, route=route.name))
        except IntegrityError:
            pass
        async with self._database.session() as session:
            result = await session.execute(
                update(QuotaUsage)
                .where(
                    QuotaUsage.day == day,
                    QuotaUsage.route == route.name,
                    QuotaUsage.requests < route.limits.rpd,
                    QuotaUsage.tokens + tokens <= route.limits.tpd,
                )
                .values(requests=QuotaUsage.requests + 1, tokens=QuotaUsage.tokens + tokens)
            )
            return result.rowcount == 1

    async def _settle(self, route: Route, difference: int) -> None:
        async with self._database.session() as session:
            await session.execute(
                update(QuotaUsage)
                .where(
                    QuotaUsage.day == datetime.now(UTC).date(),
                    QuotaUsage.route == route.name,
                )
                .values(tokens=QuotaUsage.tokens + difference)
            )

    async def usage(self) -> list[dict[str, Any]]:
        async with self._database.session() as session:
            rows = {
                r.route: r
                for r in await session.scalars(select(QuotaUsage).where(QuotaUsage.day == datetime.now(UTC).date()))
            }
        routes = {r.name: r for tier in self._routes.values() for r in tier}
        return [
            {
                "route": name,
                "requests": rows[name].requests if name in rows else 0,
                "tokens": rows[name].tokens if name in rows else 0,
                "request_limit": r.limits.rpd,
                "token_limit": r.limits.tpd,
            }
            for name, r in routes.items()
        ]

    async def complete(self, tier: str, system: str, user: str, tokens: int) -> Completion:
        needed = tokens + MAX_OUTPUT_TOKENS
        candidates = [r for r in self._routes[tier] if needed <= r.limits.tpm]
        if not candidates:
            raise LlmUnavailable("no provider is configured that accepts a prompt of this size", 3600, daily=True)
        exhausted = {r.name for r in candidates if r.daily_until > self._clock()}
        failures: list[str] = []
        outputs: list[str] = []
        waited = 0.0
        for _ in range(len(candidates) * 3):
            async with self._lock:
                clock = self._clock()
                waits = {r.name: r.wait_time(needed, clock) for r in candidates if r.name not in exhausted}
                route = next((r for r in candidates if waits.get(r.name) == 0), None)
                if route:
                    if not await self._reserve(route, needed):
                        exhausted.add(route.name)
                        failures.append(f"{route.name}: daily limit reached")
                        continue
                    slot = (clock, needed)
                    route.recent.append(slot)
            if not waits:
                raise LlmUnavailable("daily free quota is finished on every provider", 3600, True, outputs)
            if route is None:
                pause = min(waits.values()) + 0.1
                if waited + pause > 130:
                    raise LlmUnavailable("all providers are busy or failing", pause, outputs=outputs)
                waited += pause
                await self._sleep(pause)
                continue
            started = self._clock()
            try:
                data, used_in, used_out = await self._call(route, system, user)
            except CallError as error:
                failures.append(f"{route.name}: {error}")
                outputs += [error.output] if error.output else []
                log.warning("llm call failed route=%s error=%s", route.name, error)
                if error.permanent:
                    exhausted.add(route.name)
                if error.daily:
                    route.daily_until = self._clock() + DAILY_PAUSE
                    continue
                route.failed(self._clock(), error.retry_after)
                continue
            route.failures = 0
            total = used_in + used_out
            if slot in route.recent:
                route.recent[route.recent.index(slot)] = (slot[0], total)
            await self._settle(route, total - needed)
            return Completion(
                route.provider,
                route.model,
                data,
                used_in,
                used_out,
                int((self._clock() - started) * 1000),
                failures,
                outputs,
            )
        raise LlmUnavailable("every provider attempt failed: " + "; ".join(failures[-3:]), 60, outputs=outputs)

    async def _call(self, route: Route, system: str, user: str) -> tuple[dict[str, Any], int, int]:
        try:
            response = await self._client.post(
                f"{BASE_URLS[route.provider]}/chat/completions",
                json=request_body(route, system, user),
                headers={"Authorization": f"Bearer {route.key}"},
            )
        except httpx.HTTPError as error:
            raise CallError(type(error).__name__) from error
        if response.status_code == 429:
            # The text is only searched, never kept.
            if DAILY_LIMIT.search(response.text):
                raise CallError("daily limit reached", permanent=True, daily=True)
            raise CallError("rate limited", _retry_after(response))
        if response.status_code >= 400:
            # Only the status is kept. Provider error text can echo the request.
            raise CallError(f"HTTP {response.status_code}", permanent=response.status_code in (401, 403, 404))
        content = ""
        try:
            payload = response.json()
            content = payload["choices"][0]["message"]["content"] or ""
            data = parse_json_object(content)
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise CallError("answer was not valid JSON", output=str(content)) from error
        usage = payload.get("usage") or {}
        return (
            data,
            int(usage.get("prompt_tokens") or 0),
            int(
                max(
                    usage.get("completion_tokens") or 0,
                    (usage.get("total_tokens") or 0) - (usage.get("prompt_tokens") or 0),
                )
            ),
        )

    async def embed(self, api_key: str, model: str, texts: list[str]) -> list[list[float]]:
        response = await self._client.post(
            f"{BASE_URLS['gemini']}/embeddings",
            json={"model": model, "input": texts},
            headers={"Authorization": f"Bearer {api_key}"},
        )
        response.raise_for_status()
        return [item["embedding"] for item in sorted(response.json()["data"], key=lambda d: d["index"])]

    async def close(self) -> None:
        await self._client.aclose()


def _retry_after(response: httpx.Response) -> float:
    try:
        return max(1.0, float(response.headers.get("retry-after", "30")))
    except ValueError:
        return 30.0
