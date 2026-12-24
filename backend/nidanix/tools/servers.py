"""Two MCP servers with different power.

`observe` can only read. `operate` can change the environment and checks for human approval itself, so a
bug or a manipulated prompt elsewhere cannot skip that check.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Literal

from mcp.server import MCPServer
from sqlalchemy import select

from ..db import Approval, Database
from ..environment import EnvironmentService
from ..operations import parse_operation, plan_hash
from ..rag.search import RunbookSearch
from . import views

Service = Literal["storefront", "orders", "pricing", "inventory"]


def _answer(result: views.Answer) -> dict[str, Any]:
    return {"summary": result[0], "data": result[1]}


def build_observe_server(snapshot: Callable[[], Awaitable[dict]], runbooks: RunbookSearch | None) -> MCPServer:
    server = MCPServer("nidanix-observe", instructions="Read-only telemetry for one incident.", log_level="ERROR")

    @server.tool()
    async def get_overview() -> dict[str, Any]:
        """Overall health, which checks fail, and which service depends on which."""
        return _answer(views.overview(await snapshot()))

    @server.tool()
    async def get_metrics() -> dict[str, Any]:
        """Per-service errors, latency, database pool wait, memory and restarts, before and now."""
        return _answer(views.metrics(await snapshot()))

    @server.tool()
    async def search_logs(
        service: Service | None = None,
        level: Literal["info", "warn", "error", "fatal"] | None = None,
        contains: str | None = None,
    ) -> dict[str, Any]:
        """Log lines grouped by pattern. All filters are optional."""
        return _answer(views.logs(await snapshot(), service, level, contains))

    @server.tool()
    async def get_traces(kind: Literal["failed", "slow"] = "failed") -> dict[str, Any]:
        """Example request traces showing which step failed or was slow."""
        return _answer(views.traces(await snapshot(), kind))

    @server.tool()
    async def get_changes() -> dict[str, Any]:
        """Recent deployments, configuration changes and schema changes."""
        return _answer(views.changes(await snapshot()))

    @server.tool()
    async def get_config(service: Service) -> dict[str, Any]:
        """Current configuration of one service."""
        return _answer(views.config(await snapshot(), service))

    @server.tool()
    async def get_release_diff(service: Service) -> dict[str, Any]:
        """Code difference between the previous and current release of one service."""
        return _answer(views.release_diff(await snapshot(), service))

    @server.tool()
    async def get_source(service: Service) -> dict[str, Any]:
        """Full current source code of one service. Large, so prefer get_release_diff."""
        return _answer(views.source(await snapshot(), service))

    @server.tool()
    async def get_contract(service: Service) -> dict[str, Any]:
        """Response fields of one service and how they changed in the last release."""
        return _answer(views.contract(await snapshot(), service))

    @server.tool()
    async def get_database(service: Service) -> dict[str, Any]:
        """Tables, indexes and pending migrations of one service."""
        return _answer(views.database(await snapshot(), service))

    @server.tool()
    async def get_queries(service: Service) -> dict[str, Any]:
        """SQL queries of one service with timing and query plan."""
        return _answer(views.queries(await snapshot(), service))

    if runbooks is not None:

        @server.tool()
        async def search_runbooks(query: str) -> dict[str, Any]:
            """General troubleshooting guidance. It is advice, not evidence about this incident."""
            hits = await runbooks.search(query[:300])
            text = " | ".join(f"{hit.title}: {hit.content[:420]}" for hit in hits) or "nothing relevant found"
            return {"summary": text, "data": {"hits": [{"id": h.id, "title": h.title, "score": h.score} for h in hits]}}

    return server


def build_operate_server(
    database: Database, environments: EnvironmentService, environment_id: str, run_id: str
) -> MCPServer:
    server = MCPServer(
        "nidanix-operate", instructions="Changes the environment. Needs human approval.", log_level="ERROR"
    )

    @server.tool()
    async def apply_operation(key: str, attempt: int, operation: dict[str, Any]) -> dict[str, Any]:
        """Apply one approved operation. Calling it again with the same key has no further effect."""
        clean = parse_operation(operation)
        async with database.session() as session:
            decision = await session.scalar(
                select(Approval.decision).where(
                    Approval.run_id == run_id, Approval.plan_hash == plan_hash(run_id, attempt, clean)
                )
            )
        if decision != "approved":
            raise PermissionError("this exact operation has no human approval")
        if key != f"{run_id}:fix:{attempt}":
            raise PermissionError("operation key does not match the approved attempt")
        return await environments.operate(environment_id, key, clean)

    @server.tool()
    async def undo_operation(key: str) -> dict[str, Any]:
        """Undo an operation this run applied earlier."""
        if not key.startswith(f"{run_id}:fix:"):
            raise PermissionError("only operations of this run can be undone")
        return await environments.operate(environment_id, f"{key}:undo", {"type": "undo", "target_key": key})

    return server
