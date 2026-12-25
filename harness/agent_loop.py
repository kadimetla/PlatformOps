"""The ops agent's bounded loop: model response, registry call, repeat.

The loop does one thing: alternate a model response with registry calls until
the model replies without a tool call, or the step limit is reached. It has no
authority of its own. The model can only name a tool in the registry, whose
arguments and results are schema-checked there, and nothing here applies,
seals or executes anything. Tokens, time, retries (build-ops-agent 1.3) and
fail-closed handling of a refused call (1.4) are not built yet: a
`ToolRefused` currently propagates to the caller.
"""
from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import ToolMessage
from pydantic import BaseModel

from harness.tool_registry import ToolRegistry


@dataclass(frozen=True)
class CallRecord:
    name: str
    result: BaseModel


@dataclass
class LoopResult:
    text: str
    calls: list[CallRecord] = field(default_factory=list)
    stopped: str | None = None  # None, or "step_limit"


class AgentLoop:
    def __init__(self, model: Any, registry: ToolRegistry, *, max_steps: int):
        if max_steps < 1:
            raise ValueError("max_steps must be at least 1")
        self._model = model.bind_tools(registry.model_tools())
        self._registry = registry
        self._max_steps = max_steps

    async def run(self, system: str, user: str) -> LoopResult:
        messages: list[Any] = [("system", system), ("user", user)]
        calls: list[CallRecord] = []
        for _ in range(self._max_steps):
            response = await self._model.ainvoke(list(messages))
            tool_calls = getattr(response, "tool_calls", None) or []
            if not tool_calls:
                text = response.content if isinstance(response.content, str) else ""
                return LoopResult(text=text, calls=calls)
            messages.append(response)
            for tool_call in tool_calls:
                result = await self._registry.call(tool_call["name"], tool_call["args"])
                calls.append(CallRecord(name=tool_call["name"], result=result))
                messages.append(
                    ToolMessage(content=result.model_dump_json(), tool_call_id=tool_call["id"])
                )
        return LoopResult(text="", calls=calls, stopped="step_limit")
