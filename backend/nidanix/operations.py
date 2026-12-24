"""The complete list of things Nidanix is able to change. Anything else is impossible."""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StrictStr, TypeAdapter

ServiceName = Literal["storefront", "orders", "pricing", "inventory"]


class _Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service: ServiceName


class RollbackDeployment(_Operation):
    type: Literal["rollback_deployment"]


class SetConfig(_Operation):
    type: Literal["set_config"]
    key: str = Field(max_length=60)
    value: StrictBool | StrictInt | StrictFloat | Annotated[StrictStr, Field(max_length=100)]


class CreateIndex(_Operation):
    type: Literal["create_index"]
    table: str = Field(max_length=40)
    column: str = Field(max_length=40)


class RunMigration(_Operation):
    type: Literal["run_migration"]
    migration: str = Field(max_length=60)


class RestartService(_Operation):
    type: Literal["restart_service"]


class EnableFallback(_Operation):
    type: Literal["enable_fallback"]


class ApplyPatch(_Operation):
    type: Literal["apply_patch"]
    old_text: str = Field(min_length=1, max_length=2000)
    new_text: str = Field(max_length=2000)


Operation = Annotated[
    RollbackDeployment | SetConfig | CreateIndex | RunMigration | RestartService | EnableFallback | ApplyPatch,
    Field(discriminator="type"),
]
OPERATION: TypeAdapter[Any] = TypeAdapter(Operation)


def parse_operation(data: Any) -> dict[str, Any]:
    return OPERATION.validate_python(data).model_dump()


def plan_hash(run_id: str, attempt: int, operation: dict[str, Any]) -> str:
    """An approval is valid for exactly one run, one attempt and one operation."""
    text = json.dumps([run_id, attempt, operation], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def describe(operation: dict[str, Any]) -> str:
    name = operation["service"]
    return {
        "rollback_deployment": lambda: f"Roll back {name} to its previous release",
        "set_config": lambda: f"Set {name}.{operation['key']} to {operation['value']!r}",
        "create_index": lambda: f"Create an index on {operation['table']}.{operation['column']}",
        "run_migration": lambda: f"Run migration {operation['migration']} for {name}",
        "restart_service": lambda: f"Restart {name}",
        "enable_fallback": lambda: f"Enable the fallback for the failing dependency of {name}",
        "apply_patch": lambda: f"Patch the source code of {name}",
    }[operation["type"]]()
