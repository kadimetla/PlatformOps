"""The ops agent's bounded loop: model response, registry call, repeat.

The loop does one thing: alternate a model response with registry calls until
the model replies without a tool call, or a budget is reached. It has no
authority of its own. The model can only name a tool in the registry, whose
arguments and results are schema-checked there, and nothing here applies,
seals or executes anything.

A run stops at its step, token or time cap with a short message and nothing
runs after the stop. The loop keeps no draft: whatever state a tool owns is
untouched by a stop.

A caller may pass the earlier turns of the conversation as `context`
(build-ops-agent-context 2.1). The loop stores nothing; it accepts only user and
assistant turns, so earlier text can never arrive as a system message, and it
refuses a malformed context before any model call.

It also fails closed (build-ops-agent 1.4): a model error, a reply with nothing
usable, a tool that raises or returns a malformed result end the run with a
short message; an unregistered tool name or malformed arguments are told back
to the model so it can correct, within a retry budget, and no tool runs for a
refused call. No default tool is ever chosen, and nothing a user sees carries an
exception message.
"""
import asyncio
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import ToolMessage
from pydantic import BaseModel

from harness.tool_registry import ToolRefused, ToolRegistry

# Short, user-facing, and free of tool names, arguments and exception text.
_STOP_MESSAGES = {
    "step_limit": "I stopped because this needed too many steps. Please try a smaller request.",
    "token_limit": "I stopped because this request used too much model capacity. Please try a smaller request.",
    "time_limit": "I stopped because this took too long. Please try again.",
    "usage_unreported": "I stopped because I could not measure this request's size. Nothing was changed.",
    "model_error": "I could not get an answer from the model just now. Please try again.",
    "no_usable_reply": "I did not understand how to proceed. Could you rephrase what you need?",
    "retry_limit": "I could not turn that into a valid step. Could you rephrase what you need?",
    "tool_result_invalid": "A step returned something I could not use, so I stopped. Please try again.",
    "tool_error": "A step failed, so I stopped. Please try again.",
}

_CONTEXT_ROLES = ("user", "assistant")

_MALFORMED_JSON_HINT = (
    "Your last tool call had arguments that were not valid JSON. Call one of the "
    "listed tools with valid arguments, or answer in text."
)
_REFUSED_HINT = (
    "Refused: {reason}. Call one of the listed tools with valid arguments, or "
    "answer in text."
)
_SKIPPED_HINT = "Not run: an earlier call in this reply was refused."


@dataclass(frozen=True)
class LoopSettings:
    max_steps: int = 8
    max_tokens: int | None = None  # None: not enforced. Needs the model to report usage.
    max_seconds: float = 60.0
    max_retries: int = 2

    def __post_init__(self) -> None:
        if self.max_steps < 1:
            raise ValueError("max_steps must be at least 1")
        if self.max_tokens is not None and self.max_tokens < 1:
            raise ValueError("max_tokens must be at least 1 when set")
        if self.max_seconds <= 0:
            raise ValueError("max_seconds must be positive")
        if self.max_retries < 0:
            raise ValueError("max_retries must not be negative")


@dataclass(frozen=True)
class CallRecord:
    name: str
    result: BaseModel


@dataclass
class LoopResult:
    text: str
    calls: list[CallRecord] = field(default_factory=list)
    stopped: str | None = None  # None, or a key of _STOP_MESSAGES


class AgentLoop:
    def __init__(
        self, model: Any, registry: ToolRegistry, *, settings: LoopSettings | None = None
    ):
        self._settings = settings or LoopSettings()
        self._model = model.bind_tools(registry.model_tools())
        self._registry = registry

    async def run(
        self, system: str, user: str, *, context: Sequence[tuple[str, str]] | None = None
    ) -> LoopResult:
        settings = self._settings
        earlier = _checked_context(context)
        deadline = time.monotonic() + settings.max_seconds
        messages: list[Any] = [("system", system), *earlier, ("user", user)]
        calls: list[CallRecord] = []
        tokens_used = 0
        retries = 0

        def stop(reason: str) -> LoopResult:
            return LoopResult(text=_STOP_MESSAGES[reason], calls=calls, stopped=reason)

        for _ in range(settings.max_steps):
            try:
                response = await asyncio.wait_for(
                    self._model.ainvoke(list(messages)), timeout=_remaining(deadline)
                )
            except asyncio.TimeoutError:
                return stop("time_limit")
            except Exception:  # fail closed; the message must not carry the error
                return stop("model_error")

            if settings.max_tokens is not None:
                usage = getattr(response, "usage_metadata", None)
                if not usage or "total_tokens" not in usage:
                    return stop("usage_unreported")
                tokens_used += usage["total_tokens"]
                if tokens_used > settings.max_tokens:
                    return stop("token_limit")

            tool_calls = getattr(response, "tool_calls", None) or []
            if not tool_calls:
                if getattr(response, "invalid_tool_calls", None):
                    retries += 1
                    if retries > settings.max_retries:
                        return stop("retry_limit")
                    messages.append(("user", _MALFORMED_JSON_HINT))
                    continue
                text = response.content if isinstance(response.content, str) else ""
                if not text.strip():
                    return stop("no_usable_reply")
                return LoopResult(text=text, calls=calls)

            messages.append(response)
            refused = False
            for tool_call in tool_calls:
                if refused:
                    messages.append(
                        ToolMessage(content=_SKIPPED_HINT, tool_call_id=tool_call["id"])
                    )
                    continue
                try:
                    result = await asyncio.wait_for(
                        self._registry.call(tool_call["name"], tool_call["args"]),
                        timeout=_remaining(deadline),
                    )
                except asyncio.TimeoutError:
                    return stop("time_limit")
                except ToolRefused as error:
                    if error.reason == "invalid_result":
                        # The tool already ran; asking again could repeat a side effect.
                        return stop("tool_result_invalid")
                    refused = True
                    messages.append(
                        ToolMessage(
                            content=_REFUSED_HINT.format(reason=error.reason),
                            tool_call_id=tool_call["id"],
                        )
                    )
                    continue
                except Exception:  # fail closed; later calls in this reply do not run
                    return stop("tool_error")
                calls.append(CallRecord(name=tool_call["name"], result=result))
                messages.append(
                    ToolMessage(content=result.model_dump_json(), tool_call_id=tool_call["id"])
                )
            if refused:
                retries += 1
                if retries > settings.max_retries:
                    return stop("retry_limit")
        return stop("step_limit")


def _checked_context(context: Sequence[tuple[str, str]] | None) -> list[tuple[str, str]]:
    turns = []
    for turn in context or ():
        if (
            not isinstance(turn, tuple)
            or len(turn) != 2
            or turn[0] not in _CONTEXT_ROLES
            or not isinstance(turn[1], str)
        ):
            raise ValueError("context holds only (user or assistant, text) turns")
        turns.append(turn)
    return turns


def _remaining(deadline: float) -> float:
    # asyncio.wait_for treats a non-positive timeout as already expired.
    return max(deadline - time.monotonic(), 0.0)
