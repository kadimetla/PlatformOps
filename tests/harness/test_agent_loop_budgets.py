"""Run budgets for the ops agent loop (build-ops-agent task 1.3).

A run stops at its step, token or time cap with a short message, and nothing
runs after the stop. The loop holds no draft of its own, so "the draft is
unchanged" is shown by no tool running past the stop.
"""
import asyncio
import time

import pytest
from langchain_core.messages import AIMessage

from harness.agent_loop import AgentLoop, LoopSettings
from tests.harness.test_agent_loop import _ScriptedModel, _call, _registry, _run


def _with_usage(message: AIMessage, total: int) -> AIMessage:
    message.usage_metadata = {"input_tokens": total, "output_tokens": 0, "total_tokens": total}
    return message


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_steps": 0},
        {"max_tokens": 0},
        {"max_seconds": 0},
        {"max_seconds": -1},
        {"max_retries": -1},
    ],
)
def test_settings_reject_nonsense_values(kwargs):
    with pytest.raises(ValueError):
        LoopSettings(**kwargs)


def test_the_default_settings_are_bounded_on_steps_time_and_retries():
    defaults = LoopSettings()

    assert defaults.max_steps >= 1
    assert defaults.max_seconds > 0
    assert defaults.max_retries >= 0
    assert defaults.max_tokens is None  # off until a model reports usage


def test_a_run_stops_before_running_tools_from_a_reply_that_crosses_the_token_cap():
    calls = []
    model = _ScriptedModel(
        _with_usage(_call("lookup", call_id="1", question="a"), 60),
        _with_usage(_call("lookup", call_id="2", question="b"), 60),
        AIMessage(content="never reached"),
    )

    result = _run(
        AgentLoop(model, _registry(calls), settings=LoopSettings(max_tokens=100)).run("s", "u")
    )

    assert result.stopped == "token_limit"
    assert calls == ["a"]  # the second reply's call did not run
    assert result.text


def test_a_token_cap_with_no_reported_usage_stops_instead_of_running_unmetered():
    calls = []
    model = _ScriptedModel(_call("lookup", question="a"), AIMessage(content="done"))

    result = _run(
        AgentLoop(model, _registry(calls), settings=LoopSettings(max_tokens=100)).run("s", "u")
    )

    assert result.stopped == "usage_unreported"
    assert calls == []
    assert result.text


def test_a_model_call_that_hangs_is_cut_off_at_the_time_cap():
    class _Hangs(_ScriptedModel):
        async def ainvoke(self, messages):
            await asyncio.sleep(30)

    started = time.monotonic()
    result = _run(
        AgentLoop(_Hangs(), _registry([]), settings=LoopSettings(max_seconds=0.05)).run("s", "u")
    )

    assert result.stopped == "time_limit"
    assert result.text
    assert time.monotonic() - started < 5


def test_a_tool_that_hangs_is_cut_off_at_the_time_cap_and_no_later_tool_runs():
    from pydantic import BaseModel

    from harness.tool_registry import Authority, Tool, ToolRegistry
    from tests.harness.test_agent_loop import _Answer, _Query

    ran = []

    async def slow(args: _Query) -> _Answer:
        await asyncio.sleep(30)
        return _Answer(answer="late")

    async def after(args: _Query) -> _Answer:
        ran.append("after")
        return _Answer(answer="x")

    def tool(name, run):
        return Tool(name=name, description=name, input_model=_Query, output_model=_Answer,
                    authority=Authority.READ, run=run)

    registry = ToolRegistry([tool("slow", slow), tool("after", after)])
    two = AIMessage(content="", tool_calls=[
        {"name": "slow", "args": {"question": "q"}, "id": "1"},
        {"name": "after", "args": {"question": "q"}, "id": "2"},
    ])

    result = _run(
        AgentLoop(_ScriptedModel(two), registry, settings=LoopSettings(max_seconds=0.05)).run("s", "u")
    )

    assert result.stopped == "time_limit"
    assert ran == []


def test_every_stop_reason_gives_a_short_user_message_that_leaks_nothing():
    calls = []
    cases = {
        "step_limit": (
            _ScriptedModel(*[_call("lookup", call_id=str(i), question="x") for i in range(5)]),
            LoopSettings(max_steps=2),
        ),
        "token_limit": (
            _ScriptedModel(_with_usage(_call("lookup", question="x"), 500)),
            LoopSettings(max_tokens=100),
        ),
    }
    for reason, (model, settings) in cases.items():
        result = _run(AgentLoop(model, _registry(calls), settings=settings).run("s", "u"))
        assert result.stopped == reason
        assert 0 < len(result.text) <= 200
        assert "Traceback" not in result.text and "lookup" not in result.text


def test_a_run_that_lands_exactly_on_the_token_cap_is_not_stopped():
    calls = []
    model = _ScriptedModel(
        _with_usage(_call("lookup", call_id="1", question="a"), 60),
        _with_usage(AIMessage(content="done"), 40),
    )

    result = _run(
        AgentLoop(model, _registry(calls), settings=LoopSettings(max_tokens=100)).run("s", "u")
    )

    assert result.stopped is None
    assert result.text == "done"
