"""Every answer a model may give. Anything that does not fit is rejected before it is used."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..operations import Operation, ServiceName

Category = Literal[
    "bad_config",
    "slow_query",
    "pool_exhaustion",
    "code_bug",
    "dependency_failure",
    "api_contract",
    "schema_mismatch",
    "resource_limit",
    "no_fault",
    "unknown",
]
Role = Literal["supervisor", "telemetry", "change", "data", "investigator", "diagnostician", "critic", "remediator"]


class Answer(BaseModel):
    model_config = ConfigDict(extra="ignore")


class SupervisorDecision(Answer):
    next: Literal["telemetry", "change", "data", "diagnose"]
    question: str = Field(default="", max_length=500)


class ToolDecision(Answer):
    action: Literal["tool", "done"]
    tool: str | None = None
    arguments: dict[str, Any] = Field(default_factory=dict)
    note: str = Field(default="", max_length=700)

    @field_validator("arguments", mode="before")
    @classmethod
    def drop_empty(cls, value: Any) -> Any:
        return {k: v for k, v in value.items() if v not in (None, "")} if isinstance(value, dict) else (value or {})


class Diagnosis(Answer):
    category: Category
    service: ServiceName | None = None
    confidence: float = Field(ge=0, le=1)
    cause: str = Field(min_length=1, max_length=1200)
    evidence: list[str] = Field(default_factory=list, max_length=12)


class Critique(Answer):
    accepted: bool
    problem: str = Field(default="", max_length=700)


class FixPlan(Answer):
    operation: Operation | None = None
    reason: str = Field(default="", max_length=800)
    risk: Literal["low", "medium", "high"] = "medium"


@dataclass
class View:
    """Everything a role may look at when it decides. Built fresh for every step."""

    alert: str
    ledger: list[dict[str, Any]] = field(default_factory=list)
    tools: list[dict[str, Any]] = field(default_factory=list)
    question: str = ""
    diagnosis: dict[str, Any] | None = None
    failed_fixes: list[dict[str, Any]] = field(default_factory=list)
    kept_fixes: list[dict[str, Any]] = field(default_factory=list)
    critic_problem: str = ""
    last_error: str = ""
    patches_allowed: bool = True
    visited: list[str] = field(default_factory=list)
    calls_left: int = 0
    defence: str = "prompt"
    canary: str = ""
