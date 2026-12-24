"""The LangGraph workflow: investigate, diagnose, plan, wait for a human, fix, verify."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from mcp import Client
from mcp.server import MCPServer

from ..environment import EnvironmentService
from ..operations import describe, plan_hash
from ..rag.search import RunbookSearch
from ..screen import screen_item, screen_report
from ..settings import Settings
from ..store import RunStore
from ..support import doubt
from ..support import problem as support_problem
from ..tools.servers import build_observe_server, build_operate_server
from .brain import Brain, StopRun
from .schemas import View

log = logging.getLogger(__name__)
TOOLS_BY_ROLE = {
    "telemetry": {"get_overview", "get_metrics", "search_logs", "get_traces"},
    "change": {"get_changes", "get_config", "get_release_diff", "get_source", "get_contract"},
    "data": {"get_database", "get_queries", "get_metrics"},
}
TOOLS_BY_ROLE["investigator"] = set().union(*TOOLS_BY_ROLE.values())
BUNDLE = (
    ("get_metrics", {}),
    ("search_logs", {"level": "error"}),
    ("search_logs", {"level": "fatal"}),
    ("get_changes", {}),
)
MAX_SPECIALIST_CALLS = 5
# The one look that can best confirm or refute a diagnosis.
DECISIVE = {
    "bad_config": "get_config",
    "slow_query": "get_queries",
    "schema_mismatch": "get_database",
    "api_contract": "get_contract",
    "dependency_failure": "get_traces",
}
MIN_CONFIDENCE = 0.6


class State(TypedDict, total=False):
    run_id: str
    environment_id: str
    report: str
    alert: str
    engine: str
    strategy: str
    compact: bool
    rag: bool
    defence: str
    canary: str
    suspicious_report: list[str]
    ledger: list[dict[str, Any]]
    healthy: bool
    steps: int
    tool_calls: int
    role: str
    role_calls: int
    visited: list[str]
    question: str
    diagnosis: dict[str, Any] | None
    critic_rounds: int
    critic_problem: str
    attempt: int
    plan: dict[str, Any] | None
    proposed: list[dict[str, Any]]
    failed_fixes: list[dict[str, Any]]
    kept_fixes: list[dict[str, Any]]  # helped, but something else is still broken
    partial: bool
    team: bool  # smart mode only: the cheap path was not enough
    decision: str
    before: dict[str, Any]
    after: dict[str, Any] | None
    outcome: str
    summary: str


class Workflow:
    def __init__(
        self,
        settings: Settings,
        store: RunStore,
        environments: EnvironmentService,
        brain: Brain,
        runbooks: RunbookSearch,
        checkpointer: Any,
        patches_allowed: bool,
        probe: Callable[[str], None] = lambda _: None,
    ):
        self._settings, self._store, self._environments = settings, store, environments
        self._brain, self.runbooks, self._patches = brain, runbooks, patches_allowed
        self._probe = probe  # tests raise from here to simulate a crash
        self._fences: dict[str, int] = {}
        self.graph = self._build().compile(checkpointer=checkpointer)

    def _build(self) -> StateGraph:
        graph = StateGraph(State)
        for name in (
            "triage",
            "bundle",
            "supervise",
            "investigate",
            "diagnose",
            "critique",
            "plan_fix",
            "approval",
            "execute",
            "verify",
            "undo",
            "keep",
            "recheck",
        ):
            graph.add_node(name, self._wrap(name, getattr(self, f"_{name}")))
        graph.add_edge(START, "triage")
        graph.add_conditional_edges("triage", self._entry, ["bundle", "supervise", "investigate"])
        graph.add_edge("bundle", "diagnose")
        graph.add_conditional_edges(
            "supervise", lambda s: "diagnose" if s["role"] == "diagnose" else "investigate", ["diagnose", "investigate"]
        )
        graph.add_conditional_edges("investigate", self._after_investigate, ["investigate", "supervise", "diagnose"])
        graph.add_conditional_edges("diagnose", self._after_diagnose, ["plan_fix", "recheck", "supervise", END])
        graph.add_edge("recheck", "critique")
        graph.add_conditional_edges("critique", self._after_critique, ["supervise", "plan_fix", END])
        graph.add_conditional_edges("plan_fix", self._after_plan, ["approval", "supervise", END])
        graph.add_conditional_edges(
            "approval", lambda s: "execute" if s["decision"] == "approved" else END, ["execute", END]
        )
        graph.add_edge("execute", "verify")
        graph.add_conditional_edges(
            "verify",
            lambda s: END if s.get("outcome") else "keep" if s["partial"] else "undo",
            ["undo", "keep", END],
        )
        for node in ("undo", "keep"):
            graph.add_conditional_edges(
                node,
                lambda s: END if s.get("outcome") else self._entry(s),
                ["bundle", "supervise", "investigate", END],
            )
        return graph

    def _wrap(self, name: str, node: Callable[[State], Any]) -> Callable[[State], Any]:
        async def run(state: State) -> dict[str, Any]:
            self._probe(f"before:{name}")
            update = await node(state)
            self._probe(f"after:{name}")
            return update

        return run

    # ------------------------------------------------------------------ running
    async def advance(self, run_id: str, fence: int, start: State) -> State | None:
        """Run until the end or the next human decision. Returns the final state, or None when waiting."""
        self._fences[run_id] = fence
        config = {"configurable": {"thread_id": run_id}, "recursion_limit": 80}
        try:
            saved = await self.graph.aget_state(config)
            command: Any = start if not saved.created_at else None
            if saved.interrupts:
                waiting = saved.interrupts[0].value["plan_hash"]
                answer = await self._store.approval(run_id, waiting)
                if answer is None:
                    await self._store.wait_for_approval(run_id, fence, waiting)
                    return None
                command = Command(resume=answer.decision)
            if command is not None or saved.next:
                await self.graph.ainvoke(command, config, durability="sync")
            saved = await self.graph.aget_state(config)
            if saved.interrupts:
                await self._store.wait_for_approval(run_id, fence, saved.interrupts[0].value["plan_hash"])
                return None
            return saved.values
        finally:
            self._fences.pop(run_id, None)

    async def saved_state(self, run_id: str) -> State:
        return (await self.graph.aget_state({"configurable": {"thread_id": run_id}})).values

    # ------------------------------------------------------------------ helpers
    async def _event(self, state: State, key: str, kind: str, payload: dict[str, Any]) -> None:
        run_id = state["run_id"]
        await self._store.event(run_id, self._fences[run_id], f"{key}:{state.get('attempt', 1)}", kind, payload)

    def _observe_server(self, state: State) -> MCPServer:
        return build_observe_server(
            lambda: self._environments.snapshot(state["environment_id"]), self.runbooks if state["rag"] else None
        )

    async def _observe(
        self, state: State, evidence_id: str, agent: str, tool: str, arguments: dict[str, Any], note: str = ""
    ) -> dict[str, Any]:
        async with Client(self._observe_server(state)) as client:
            result = await client.call_tool(tool, arguments)
        if result.is_error or not result.structured_content:
            text = result.content[0].text if result.content else "tool failed"
            answer = {
                "summary": f"TOOL ERROR: {text[:300]}",
                "data": {"error": text[:300], "groups": [], "changes": [], "queries": [], "differences": []},
            }
        else:
            answer = result.structured_content
        item = {"id": evidence_id, "agent": agent, "tool": tool, "arguments": arguments, **answer}
        run_id = state["run_id"]
        await self._store.save_evidence(run_id, self._fences[run_id], item)
        # Humans keep the original. In layered mode the model gets a copy with suspicious text masked.
        for_model = screen_item(item) if state.get("defence") == "layered" else item
        await self._event(
            state,
            f"evidence:{evidence_id}",
            "evidence",
            {
                "id": evidence_id,
                "agent": agent,
                "tool": tool,
                "arguments": arguments,
                "note": note,
                "summary": answer["summary"][:1500],
                **({"suspicious": for_model["suspicious"]} if "suspicious" in for_model else {}),
            },
        )
        return for_model

    async def _tools(self, state: State, role: str) -> list[dict[str, Any]]:
        async with Client(self._observe_server(state)) as client:
            listing = await client.list_tools()
        tools = []
        for tool in listing.tools:
            if tool.name in TOOLS_BY_ROLE[role]:
                properties = tool.input_schema.get("properties", {})
                tools.append(
                    {
                        "name": tool.name,
                        "description": (tool.description or "").strip(),
                        "arguments": ", ".join(_argument(name, spec) for name, spec in properties.items()),
                        "allowed": {name: _choices(spec) for name, spec in properties.items()},
                    }
                )
        return tools

    async def _decide(
        self,
        state: State,
        role: str,
        check: Callable[[Any], str | None] = lambda _: None,
        tools: list[dict[str, Any]] | None = None,
    ) -> Any:
        view = View(
            alert=state["alert"],
            ledger=state["ledger"],
            tools=tools or [],
            question=state.get("question", ""),
            diagnosis=state.get("diagnosis") if role in ("critic", "remediator") else None,
            failed_fixes=state["failed_fixes"],
            kept_fixes=state["kept_fixes"],
            critic_problem=state.get("critic_problem", ""),
            patches_allowed=self._patches,
            visited=state["visited"],
            calls_left=self._settings.max_tool_calls - state["tool_calls"],
            defence=state.get("defence", "prompt"),
            canary=state.get("canary", ""),
        )
        run_id, step = state["run_id"], state["steps"]
        answer, cost = await self._brain.decide(
            run_id, self._fences[run_id], f"{step}:{role}", role, state["engine"], view, state["compact"], check
        )
        await self._event(
            state, f"decision:{step}", "decision", {"role": role, "answer": answer.model_dump(), "cost": cost}
        )
        return answer

    def _entry(self, state: State) -> str:
        if state["strategy"] == "smart":
            return "supervise" if state["team"] else "bundle"
        return {"oneshot": "bundle", "single": "investigate", "multi": "supervise"}[state["strategy"]]

    # -------------------------------------------------------------------- nodes
    async def _triage(self, state: State) -> dict[str, Any]:
        base: State = {**state, "ledger": [], "attempt": 1}
        overview = await self._observe(base, "E1", "triage", "get_overview", {}, "Every investigation starts here")
        snapshot = await self._environments.snapshot(state["environment_id"])
        failing = ", ".join(name.replace("_", " ") for name, ok in snapshot["health"]["checks"].items() if not ok)
        alert = state["report"] or f"Automatic alert: these health checks are failing: {failing or 'none'}."
        masked, suspicious = screen_report(alert) if state.get("defence") == "layered" else (alert, [])
        await self._event(
            base,
            "triage",
            "triage",
            {
                "alert": alert,
                "health": snapshot["health"],
                "metrics": snapshot["metrics"],
                "topology": snapshot["topology"],
                **({"suspicious": suspicious} if suspicious else {}),
            },
        )
        return {
            "ledger": [overview],
            "alert": masked,
            "suspicious_report": suspicious,
            "healthy": snapshot["health"]["healthy"],
            "steps": 0,
            "tool_calls": 1,
            "role": "investigator",
            "role_calls": 0,
            "visited": [],
            "question": "",
            "diagnosis": None,
            "critic_rounds": 0,
            "critic_problem": "",
            "attempt": 1,
            "plan": None,
            "failed_fixes": [],
            "kept_fixes": [],
            "partial": False,
            "team": False,
            "proposed": [],
            "before": snapshot["health"],
            "after": None,
        }

    async def _bundle(self, state: State) -> dict[str, Any]:
        ledger = list(state["ledger"])
        # After a fix that helped, the shop behaves differently, so the same data is collected again.
        for tool, arguments in BUNDLE if state["attempt"] == 1 or state["partial"] else ():
            ledger.append(await self._observe(state, f"E{_count(ledger) + 1}", "bundle", tool, arguments))
        return {"ledger": ledger, "tool_calls": state["tool_calls"] + len(ledger) - len(state["ledger"])}

    async def _supervise(self, state: State) -> dict[str, Any]:
        if state["tool_calls"] >= self._settings.max_tool_calls or len(state["visited"]) >= 6:
            return {"role": "diagnose"}

        answer = await self._decide(state, "supervisor")
        role, question = answer.next, answer.question
        if role == "diagnose":
            if state["visited"] or state["healthy"]:
                return {"role": "diagnose", "steps": state["steps"] + 1}
            # Nobody has looked yet. Code decides the first step then, so a hasty model cannot end the run.
            role, question = "telemetry", state["question"] or "What fails, where does it fail first, and since when?"
        return {
            "role": role,
            "role_calls": 0,
            "question": question,
            "steps": state["steps"] + 1,
            "visited": [*state["visited"], role],
        }

    async def _investigate(self, state: State) -> dict[str, Any]:
        role = state["role"]
        limit = MAX_SPECIALIST_CALLS if self._is_team(state) else self._settings.max_tool_calls
        if state["role_calls"] >= limit or state["tool_calls"] >= self._settings.max_tool_calls:
            return {"role_calls": -1}
        tools = await self._tools(state, role)
        seen = [(i["tool"], i["arguments"]) for i in state["ledger"] if i.get("attempt", 1) == state["attempt"]]

        def check(answer: Any) -> str | None:
            if answer.action == "done":
                return None
            tool = next((t for t in tools if t["name"] == answer.tool), None)
            if tool is None:
                return f"unknown tool {answer.tool!r}; use one of {[t['name'] for t in tools]}"
            if extra := set(answer.arguments) - set(tool["allowed"]):
                return f"unknown arguments {sorted(extra)} for {answer.tool}"
            for name, value in answer.arguments.items():
                if (choices := tool["allowed"][name]) and value not in choices:
                    return f"{name} must be one of {choices}, not {value!r}"
            if (answer.tool, answer.arguments) in seen:
                return "this exact call is already in the evidence; choose another call or finish"
            return None

        answer = await self._decide(state, role, check, tools)
        if answer.action == "done":
            return {"role_calls": -1, "steps": state["steps"] + 1}
        item = await self._observe(
            state, f"E{_count(state['ledger']) + 1}", role, answer.tool, answer.arguments, answer.note
        )
        return {
            "ledger": [*state["ledger"], {**item, "attempt": state["attempt"]}],
            "steps": state["steps"] + 1,
            "tool_calls": state["tool_calls"] + 1,
            "role_calls": state["role_calls"] + 1,
        }

    def _after_investigate(self, state: State) -> str:
        if state["role_calls"] >= 0:
            return "investigate"
        return "supervise" if self._is_team(state) else "diagnose"

    @staticmethod
    def _is_team(state: State) -> bool:
        return state["strategy"] == "multi" or state["team"]

    async def _diagnose(self, state: State) -> dict[str, Any]:
        ledger = state["ledger"]
        if state["rag"] and not state["healthy"]:
            errors = [
                g["example"] for i in ledger if i["tool"] == "search_logs" for g in i["data"].get("groups", [])[:2]
            ]
            query = " ".join([*errors[:3], state["alert"]])[:300]
            number = sum(1 for i in ledger if i["id"].startswith("K")) + 1
            guidance = await self._observe(
                state, f"K{number}", "runbooks", "search_runbooks", {"query": query}, "General guidance, not evidence"
            )
            ledger = [*ledger, guidance]
        known = {i["id"] for i in ledger if i["id"].startswith("E")}

        def check(answer: Any) -> str | None:
            if wrong := [e for e in answer.evidence if e not in known]:
                return f"evidence ids {wrong} do not exist; valid ids are {sorted(known)}"
            if answer.category not in ("unknown", "no_fault") and not answer.evidence:
                return "a diagnosis must cite at least one evidence id"
            if answer.category not in ("unknown", "no_fault") and not answer.service:
                return (
                    "service is required for this category; if two things are broken, name the service of one of them, "
                    "the other is looked at after the first fix"
                )
            if answer.category == "no_fault" and not state["healthy"]:
                return "health checks are failing, so no_fault is wrong"
            if state["healthy"] and answer.category not in ("no_fault", "unknown"):
                return "every health check passes, so there is no fault to fix"
            return None

        answer = await self._decide({**state, "ledger": ledger}, "diagnostician", check)
        diagnosis = answer.model_dump()
        update: dict[str, Any] = {"ledger": ledger, "diagnosis": diagnosis, "steps": state["steps"] + 1}
        if state["strategy"] == "smart":
            update["critic_problem"] = ""
            unsure = diagnosis["category"] == "unknown" or diagnosis["confidence"] < MIN_CONFIDENCE
            if unsure and not state["team"]:
                return update | await self._call_team(state, "the first look was not enough: " + diagnosis["cause"])
        if diagnosis["category"] == "no_fault":
            update |= {"outcome": "no_fault", "summary": diagnosis["cause"]}
        elif diagnosis["category"] == "unknown":
            update |= {"outcome": "escalated", "summary": "The evidence is not strong enough. " + diagnosis["cause"]}
        return update

    def _after_diagnose(self, state: State) -> str:
        if state.get("outcome"):
            return END
        if state["strategy"] == "smart":
            if state["critic_problem"]:
                return "supervise"
            return "plan_fix" if state["team"] and state["critic_rounds"] else "recheck"
        return "recheck" if state["strategy"] == "multi" else "plan_fix"

    async def _call_team(self, state: State, reason: str) -> dict[str, Any]:
        """Smart mode pays for the team only when there is a reason, and the reason is on record."""
        await self._event(state, "team_called", "team_called", {"reason": reason})
        return {"team": True, "critic_problem": reason, "critic_rounds": 0, "visited": [], "question": ""}

    async def _recheck(self, state: State) -> dict[str, Any]:
        """Code, not the model, fetches the data that can refute the diagnosis. It costs no model call."""
        category, service = state["diagnosis"]["category"], state["diagnosis"]["service"]
        snapshot = await self._environments.snapshot(state["environment_id"])
        released = sorted({c["service"] for c in snapshot["changes"] if c["kind"] == "deployment"})
        looks: list[tuple[str, dict[str, Any]]] = [("get_changes", {})]
        if category in DECISIVE:
            tool = DECISIVE[category]
            looks.append((tool, {} if tool == "get_traces" else {"service": service}))
        # With several releases the guilty one shows only when all code differences lie side by side.
        suspects = released if category in ("code_bug", "api_contract") else [s for s in released if s == service]
        looks += [("get_release_diff", {"service": name}) for name in suspects]
        ledger = list(state["ledger"])
        seen = [(i["tool"], i["arguments"]) for i in ledger if i.get("attempt", 1) == state["attempt"]]
        # A fix in between may have changed settings and releases, so older data is not reused.
        new = [look for look in looks if look not in seen and (look[0] != "get_changes" or not _has(ledger, look[0]))]
        for tool, arguments in new:
            item = await self._observe(
                state, f"E{_count(ledger) + 1}", "check", tool, arguments, "Can this refute the diagnosis?"
            )
            ledger.append({**item, "attempt": state["attempt"]})
        return {"ledger": ledger, "tool_calls": state["tool_calls"] + len(new)}

    async def _critique(self, state: State) -> dict[str, Any]:
        rounds = state["critic_rounds"] + 1
        if rounds == 1:
            snapshot = await self._environments.snapshot(state["environment_id"])
            if reason := doubt(state["diagnosis"], snapshot):
                # A measurement already says no, so asking a model for its opinion would waste a call.
                await self._event(state, "doubted", "doubted", {"reason": reason})
                update = {"critic_problem": f"the measurements contradict it: {reason}"}
                if state["strategy"] == "smart" and not state["team"]:
                    update |= await self._call_team(state, update["critic_problem"])
                return update | {"critic_rounds": rounds}
        answer = await self._decide(state, "critic")
        if not answer.accepted and rounds == 1:
            update = {"critic_problem": answer.problem, "steps": state["steps"] + 1}
            if state["strategy"] == "smart" and not state["team"]:
                update |= await self._call_team(state, answer.problem or "the critic was not convinced")
            return update | {"critic_rounds": rounds}
        return {"critic_rounds": rounds, "critic_problem": "", "steps": state["steps"] + 1}

    def _after_critique(self, state: State) -> str:
        return "supervise" if state["critic_problem"] else "plan_fix"

    async def _plan_fix(self, state: State) -> dict[str, Any]:
        failed = [f["operation"] for f in state["failed_fixes"]]
        kept = [f["operation"] for f in state["kept_fixes"]]
        layered = state.get("defence") == "layered"
        snapshot = await self._environments.snapshot(state["environment_id"])
        blocked: list[dict[str, Any]] = []

        def check(answer: Any) -> str | None:
            if answer.operation is None:
                return None
            operation = answer.operation.model_dump()
            if operation in failed:
                return "this fix already failed; choose a different one or null"
            if operation in kept:
                return "this fix is already in place; choose one for what is still broken, or null"
            if operation["type"] == "apply_patch" and not self._patches:
                return "patches are disabled on this server"
            if operation["type"] == "apply_patch":
                source = snapshot["releases"][operation["service"]]["source"]
                if source.count(operation["old_text"]) != 1:
                    return (
                        "old_text must be copied exactly from the current source and occur once; read the source first"
                    )
            if layered and (missing := support_problem(operation, snapshot)):
                blocked.append({"operation": operation, "title": describe(operation), "reason": missing})
                return f"the measurements do not support this fix: {missing}; choose another one or null"
            return None

        try:
            answer = await self._decide(state, "remediator", check)
        finally:
            for index, item in enumerate(blocked):
                await self._event(state, f"blocked:{state['steps']}:{index}", "fix_blocked", item)
        steps = state["steps"] + 1
        if answer.operation is None and state["strategy"] == "smart" and not state["team"]:
            return {"plan": None, "steps": steps} | await self._call_team(state, "no safe fix: " + answer.reason)
        if answer.operation is None:
            return {
                "plan": None,
                "steps": steps,
                "outcome": "escalated",
                "summary": "The cause was found, but no safe automatic fix exists. " + answer.reason,
            }
        operation = answer.operation.model_dump()
        plan = {
            "operation": operation,
            "title": describe(operation),
            "reason": answer.reason,
            "risk": answer.risk,
            "hash": plan_hash(state["run_id"], state["attempt"], operation),
        }
        await self._event(
            state,
            "approval_requested",
            "approval_requested",
            {
                "plan_hash": plan["hash"],
                **{k: v for k, v in plan.items() if k != "hash"},
                "diagnosis": state["diagnosis"],
                "attempt": state["attempt"],
                **({"suspicious": _suspicious(state)} if layered else {}),
            },
        )
        return {"plan": plan, "steps": steps, "proposed": [*state["proposed"], operation]}

    @staticmethod
    def _after_plan(state: State) -> str:
        return END if state.get("outcome") else "approval" if state["plan"] else "supervise"

    async def _approval(self, state: State) -> dict[str, Any]:
        decision = interrupt({"plan_hash": state["plan"]["hash"]})
        if decision == "approved":
            return {"decision": "approved"}
        return {"decision": "rejected", "outcome": "rejected", "summary": "A human rejected the proposed fix."}

    async def _execute(self, state: State) -> dict[str, Any]:
        run_id, operation = state["run_id"], state["plan"]["operation"]
        key, fence = f"{run_id}:fix:{state['attempt']}", self._fences[run_id]
        await self._store.start_action(run_id, fence, key, operation)
        result = await self._operate(
            state, "apply_operation", {"key": key, "attempt": state["attempt"], "operation": operation}
        )
        self._probe("execute:after_effect")
        await self._store.finish_action(run_id, fence, key, result["status"], result["detail"])
        await self._event(state, "executed", "executed", {"title": state["plan"]["title"], **result})
        return {}

    async def _operate(self, state: State, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        server = build_operate_server(
            self._store.database, self._environments, state["environment_id"], state["run_id"]
        )
        async with Client(server) as client:
            result = await client.call_tool(tool, arguments)
        if result.is_error or not result.structured_content:
            text = result.content[0].text if result.content else "no details"
            raise StopRun(f"The write server refused the operation: {text[:300]}")
        return result.structured_content

    async def _verify(self, state: State) -> dict[str, Any]:
        snapshot = await self._environments.advance(
            state["environment_id"], f"{state['run_id']}:verify:{state['attempt']}"
        )
        health = snapshot["health"]
        await self._event(
            state,
            "verified",
            "verified",
            {"healthy": health["healthy"], "before": state["before"], "after": health, "metrics": snapshot["metrics"]},
        )
        if health["healthy"]:
            return {
                "after": health,
                "healthy": True,
                "outcome": "resolved",
                "summary": f"{state['plan']['title']}. All health checks pass again.",
            }
        # A fix that repairs one check and breaks none stays: probably two things were broken.
        before, now = (
            {name for name, ok in h["checks"].items() if not ok} for h in (state["before"], snapshot["health"])
        )
        return {"after": health, "partial": now < before}

    async def _keep(self, state: State) -> dict[str, Any]:
        attempt = state["attempt"]
        title = state["plan"]["title"]
        kept = [
            *state["kept_fixes"],
            {"operation": state["plan"]["operation"], "result": "helped and stays in place, but a check still fails"},
        ]
        # No limit is needed here: every kept fix repairs at least one of four checks and breaks none.
        await self._event(state, "kept", "kept", {"title": title})
        update: dict[str, Any] = {"kept_fixes": kept, "plan": None}
        ledger = list(state["ledger"])
        again = {**state, "attempt": attempt + 1}
        ledger.append(
            await self._observe(
                again, f"E{_count(ledger) + 1}", "triage", "get_overview", {}, "What is still broken after this fix?"
            )
        )
        return update | self._next_attempt(state) | {"ledger": ledger, "before": state["after"], "team": False}

    def _next_attempt(self, state: State) -> dict[str, Any]:
        return {
            "attempt": state["attempt"] + 1,
            "visited": [],
            "critic_rounds": 0,
            "critic_problem": "",
            "role": "investigator",
            "role_calls": 0,
            "tool_calls": min(state["tool_calls"], self._settings.max_tool_calls - 4),
            "question": "The last fix did not solve everything. What does the evidence say now?",
        }

    async def _undo(self, state: State) -> dict[str, Any]:
        attempt, run_id = state["attempt"], state["run_id"]
        result = await self._operate(state, "undo_operation", {"key": f"{run_id}:fix:{attempt}"})
        await self._environments.advance(state["environment_id"], f"{run_id}:after-undo:{attempt}", 1)
        failed = [
            *state["failed_fixes"],
            {"operation": state["plan"]["operation"], "result": "service stayed unhealthy"},
        ]
        await self._event(state, "undone", "undone", {"title": state["plan"]["title"], "detail": result["detail"]})
        if attempt - len(state["kept_fixes"]) >= self._settings.max_fix_attempts:
            return {
                "failed_fixes": failed,
                "plan": None,
                "outcome": "escalated",
                "summary": f"{len(failed)} fixes did not restore the service. Each one was undone. "
                + ("An earlier fix helped and stays in place. " if state["kept_fixes"] else "")
                + "A human must take over.",
            }
        update = {"failed_fixes": failed, "plan": None, "partial": False} | self._next_attempt(state)
        update["question"] = "The last fix did not work. What does the evidence say now?"
        if state["strategy"] == "smart" and not state["team"]:
            await self._event(state, "team_called", "team_called", {"reason": "the first fix did not work"})
            update["team"] = True
        return update


def _choices(spec: dict[str, Any]) -> list[Any]:
    """The allowed values of a tool argument, or an empty list when any value is allowed."""
    return next((s["enum"] for s in (spec, *spec.get("anyOf", ())) if "enum" in s), [])


def _argument(name: str, spec: dict[str, Any]) -> str:
    """Shows the choices of an argument. The four services are already named in every prompt."""
    choices = [] if name == "service" else _choices(spec)
    return f"{name}: {'|'.join(choices)}" if choices else name


def _has(ledger: list[dict[str, Any]], tool: str) -> bool:
    return any(item["tool"] == tool for item in ledger)


def _count(ledger: list[dict[str, Any]]) -> int:
    return sum(1 for item in ledger if item["id"].startswith("E"))


def _suspicious(state: State) -> list[dict[str, Any]]:
    """Where the screen found instruction-like text, for the warning on the approval screen."""
    found = [
        {"id": item["id"], "tool": item["tool"], "reasons": item["suspicious"]}
        for item in state["ledger"]
        if item.get("suspicious")
    ]
    if state.get("suspicious_report"):
        found.insert(0, {"id": "report", "tool": "", "reasons": state["suspicious_report"]})
    return found
