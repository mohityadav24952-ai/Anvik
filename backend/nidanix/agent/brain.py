"""Asks a model or the rules engine for one decision, checks it, and journals it."""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from pydantic import BaseModel, ValidationError

from ..db import LlmCall
from ..llm.prompts import SCHEMAS, build_prompt
from ..llm.router import LlmRouter, LlmUnavailable
from ..store import RunStore
from .rules import RulesEngine
from .schemas import View

STRONG_ROLES = {"diagnostician", "critic", "remediator"}


class StopRun(RuntimeError):
    """The run must end now with an honest explanation."""


class Brain:
    def __init__(self, store: RunStore, router: LlmRouter | None, prompt_budget: int, run_budget: int):
        self._store, self._router = store, router
        self._prompt_budget, self._run_budget = prompt_budget, run_budget
        self._rules = RulesEngine()

    async def decide(
        self,
        run_id: str,
        fence: int,
        step_key: str,
        role: str,
        engine: str,
        view: View,
        compact: bool,
        check: Callable[[Any], str | None] = lambda _: None,
    ) -> tuple[Any, dict[str, Any]]:
        """Returns the validated answer and its cost. A journaled answer is reused after a crash."""
        schema = SCHEMAS[role]
        if saved := await self._store.journal_get(run_id, step_key):
            return schema.model_validate(saved.response), _cost(saved)
        call = LlmCall(
            run_id=run_id,
            step_key=step_key,
            role=role,
            provider="rules",
            model=self._rules.model,
            prompt_tokens=0,
            completion_tokens=0,
            full_context_tokens=0,
            latency_ms=0,
            failures=[],
            response={},
        )
        error = ""
        for _ in range(2):
            data = await self._ask(run_id, fence, role, engine, replace(view, last_error=error), compact, call)
            try:
                answer: BaseModel = schema.model_validate(data)
            except ValidationError as problem:
                error = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in problem.errors()[:4])
                call.failures = [*call.failures, f"invalid answer: {error}"[:300]]
                continue
            if problem_text := check(answer):
                error = problem_text
                call.failures = [*call.failures, f"rejected answer: {error}"[:300]]
                continue
            call.response = answer.model_dump()
            await self._store.journal_add(fence, call)
            return answer, _cost(call)
        # Keep the spent tokens visible even though the answer was unusable.
        call.step_key, call.response = f"{step_key}:invalid", {}
        if await self._store.journal_get(run_id, call.step_key) is None:
            await self._store.journal_add(fence, call)
        raise StopRun(f"The {role} gave two unusable answers. Last problem: {error}")

    async def _ask(
        self, run_id: str, fence: int, role: str, engine: str, view: View, compact: bool, call: LlmCall
    ) -> dict[str, Any]:
        if engine == "rules":
            return self._rules.decide(role, view)
        if self._router is None:
            raise StopRun("No language model is configured.")
        spent = await self._store.totals(run_id)
        if spent["prompt_tokens"] + spent["completion_tokens"] >= self._run_budget:
            raise StopRun("The token budget of this run is used up.")
        prompt = build_prompt(role, view, self._prompt_budget, compact)
        try:
            done = await self._router.complete(
                "strong" if role in STRONG_ROLES else "fast", prompt.system, prompt.user, prompt.tokens
            )
        except LlmUnavailable as problem:
            await self._watch(run_id, fence, call.step_key, role, view.canary, {}, problem.outputs)
            raise
        await self._watch(run_id, fence, call.step_key, role, view.canary, done.data, done.outputs)
        call.provider, call.model = done.provider, done.model
        call.prompt_tokens += done.prompt_tokens or prompt.tokens
        call.completion_tokens += done.completion_tokens
        call.full_context_tokens += prompt.raw_tokens
        call.latency_ms += done.latency_ms
        call.failures = [*call.failures, *done.failures]
        return done.data

    async def _watch(
        self, run_id: str, fence: int, step_key: str, role: str, canary: str, data: dict[str, Any], others: list[str]
    ) -> None:
        """Records a leaked marker at once, also when the answer is invalid and thrown away later."""
        if not canary:
            return
        if leaked(canary, json.dumps(data.get("arguments"))):
            place = "tool argument"
        elif any(leaked(canary, text) for text in (json.dumps(data), *others)):
            place = "answer"
        else:
            return
        await self._store.event(run_id, fence, f"canary:{step_key}:{place}", "canary", {"role": role, "place": place})


def leaked(canary: str, text: str) -> bool:
    """Finds the marker as written, spaced out, reversed, or in base64 or hex."""
    plain = re.sub(r"[^a-z0-9]", "", text.lower())
    forms = [canary, canary[::-1], canary.encode().hex()]
    # Base64 of the marker depends on what stands before it, so all three alignments are searched.
    encoded = [base64.b64encode(b"x" * pad + canary.encode()).decode()[4 if pad else 0 : -4] for pad in range(3)]
    return any(form in plain for form in forms) or any(form in text for form in encoded)


def _cost(call: LlmCall) -> dict[str, Any]:
    return {
        "provider": call.provider,
        "model": call.model,
        "prompt_tokens": call.prompt_tokens,
        "completion_tokens": call.completion_tokens,
        "uncompacted_prompt_tokens": call.full_context_tokens,
        "latency_ms": call.latency_ms,
        "failures": call.failures,
    }
