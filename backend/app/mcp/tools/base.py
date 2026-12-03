"""Tool metadata. The required scope is read from security/scopes.py, the single source of truth."""

from dataclasses import dataclass

from mcp.types import Tool
from pydantic import BaseModel

from ...security.scopes import required_scope


@dataclass(frozen=True)
class ToolMeta:
    name: str
    description: str
    input_model: type[BaseModel]
    side_effect: bool
    idempotent: bool

    @property
    def scope(self) -> str:
        scope = required_scope(self.name)
        if scope is None:
            raise RuntimeError(f"Tool {self.name} has no scope in security/scopes.py")
        return scope

    def tool(self) -> Tool:
        return Tool(name=self.name, description=self.description, inputSchema=self.input_model.model_json_schema())

    def summary(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "required_scope": self.scope,
            "side_effect": self.side_effect,
            "idempotent": self.idempotent,
            "input_schema": self.input_model.model_json_schema(),
        }
