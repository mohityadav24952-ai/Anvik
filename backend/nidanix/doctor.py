"""Checks model keys and routes with one tiny call each. It never prints any part of a key.

python -m nidanix.doctor
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

import httpx

from .llm.router import BASE_URLS, Route, build_routes, request_body
from .settings import Settings, get_settings

KEYS = {"groq": "GROQ_API_KEY", "gemini": "GEMINI_API_KEY", "openrouter": "OPENROUTER_API_KEY"}
OK = "OK"


def judge(status: int, text: str) -> str:
    """Turns a provider answer into advice. The provider text is only searched, never shown."""
    text = text.lower()
    if status == 200:
        return OK
    if status == 429 or status == 402:
        return "QUOTA: the free limit is reached for now. Try later or check the limits page of the provider."
    if status == 401 or "api key" in text or "api_key" in text:
        return "WRONG KEY: the provider does not accept this key."
    if status == 404 or "model_not_found" in text or "model_decommissioned" in text:
        return "UNKNOWN MODEL: change this name in LLM_FAST_ROUTES or LLM_STRONG_ROUTES."
    if status == 403:
        return "NO ACCESS: this key may not use this model. Check the provider console."
    if "json_validate_failed" in text:
        return "OK, but the test answer was not valid JSON. The app would retry or use the next route."
    return f"PROBLEM: the provider answered HTTP {status}."


async def check(client: httpx.AsyncClient, route: Route) -> str:
    body = request_body(route, 'Answer with the JSON object {"ok": true}.', "Reply now.", max_tokens=300)
    try:
        response = await client.post(
            f"{BASE_URLS[route.provider]}/chat/completions",
            json=body,
            headers={"Authorization": f"Bearer {route.key}"},
        )
    except httpx.HTTPError as error:
        return f"NO CONNECTION: {type(error).__name__}"
    return judge(response.status_code, response.text)


async def diagnose(settings: Settings, client: httpx.AsyncClient, show: Callable[[str], None] = print) -> bool:
    """True when both tiers have at least one working route."""
    for provider, name in KEYS.items():
        key = getattr(settings, f"{provider}_api_key")
        show(f"{name:20} {'set' if key and key.get_secret_value() else 'not set'}")
    tiers = {tier: build_routes(settings, getattr(settings, f"llm_{tier}_routes")) for tier in ("fast", "strong")}
    results: dict[str, str] = {}
    for route in (r for routes in tiers.values() for r in routes):
        if route.name not in results:
            results[route.name] = await check(client, route)
            show(f"{route.name:40} {results[route.name]}")
    if not results:
        show("No key is set. Copy .env.example to .env in the backend folder and add one key.")
        return False
    ready = all(any(results[r.name].startswith(OK) for r in routes) for routes in tiers.values())
    show("Ready for a model run." if ready else "Not ready: at least one tier has no working route.")
    return ready


async def _run() -> bool:
    async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10)) as client:
        return await diagnose(get_settings(), client)


def main(run: Callable[[], Awaitable[bool]] = _run) -> int:
    return 0 if asyncio.run(run()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
