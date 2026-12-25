"""The ops agent's tool registry: the only things the model can call.

A tool is a code entry with a typed input, a typed output and an authority
class. The model names a tool; it never supplies code, scope, identity or
grants. An unregistered name, malformed arguments or a malformed result are
refused and no tool code acts on them. No authority class can apply, seal or
execute: those stay behind the approval gate (build-ops-agent design,
"Tools and sub-agents").
"""
from enum import Enum
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, ConfigDict, ValidationError


class Authority(str, Enum):
    READ = "read"
    ADVISE = "advise"
    PROPOSE = "propose"  # returns a candidate that is validated before use
    REQUEST_APPROVAL = "request_approval"


class ToolRefused(Exception):
    """`reason` is one of: unknown_tool, invalid_arguments, invalid_result."""

    def __init__(self, reason: str, tool: str):
        super().__init__(f"{tool}: {reason}")
        self.reason = reason
        self.tool = tool


class Tool(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    name: str
    description: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    authority: Authority
    run: Callable[[Any], Awaitable[Any]]


class ToolRegistry:
    def __init__(self, tools: list[Tool]):
        self._tools: dict[str, Tool] = {}
        for tool in tools:
            if not tool.name.strip():
                raise ValueError("tool name must not be blank")
            if tool.name in self._tools:
                raise ValueError(f"duplicate tool name: {tool.name}")
            self._tools[tool.name] = tool

    def describe(self) -> list[dict[str, str]]:
        return [
            {"name": t.name, "description": t.description, "authority": t.authority.value}
            for t in self._tools.values()
        ]

    def model_tools(self) -> list[dict[str, Any]]:
        """The tools in the OpenAI-style function format that `bind_tools`
        accepts. Built from the registry so the model is shown exactly what
        can be called, and nothing else."""
        return [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.input_model.model_json_schema(),
                },
            }
            for t in self._tools.values()
        ]

    async def call(self, name: str, arguments: Any) -> BaseModel:
        tool = self._tools.get(name)
        if tool is None:
            raise ToolRefused("unknown_tool", str(name))
        # Deny by default: a key the tool did not declare (for example a scope
        # or identity the model invented) is refused, not silently dropped.
        if not isinstance(arguments, dict) or not set(arguments) <= set(
            tool.input_model.model_fields
        ):
            raise ToolRefused("invalid_arguments", name)
        try:
            parsed = tool.input_model.model_validate(arguments, strict=True)
        except ValidationError as error:
            raise ToolRefused("invalid_arguments", name) from error
        raw = await tool.run(parsed)
        try:
            return tool.output_model.model_validate(raw, strict=True)
        except ValidationError as error:
            raise ToolRefused("invalid_result", name) from error
