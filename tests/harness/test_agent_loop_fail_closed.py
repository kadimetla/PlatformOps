"""The ops agent loop fails closed (build-ops-agent task 1.4).

A model error, a reply with nothing usable, malformed arguments, an unregistered
tool name and a bad tool result each end in a short message or a chance to
correct within a retry budget. No default tool is ever chosen, no tool runs on a
refused call, and nothing a user sees carries an exception message.
"""
import pytest
from langchain_core.messages import AIMessage, ToolMessage

from harness.agent_loop import AgentLoop, LoopSettings
from harness.tool_registry import Authority, Tool, ToolRegistry
from tests.harness.test_agent_loop import (
    _Answer, _Query, _ScriptedModel, _call, _registry, _run,
)


def _loop(model, registry, **settings):
    return AgentLoop(model, registry, settings=LoopSettings(**settings))


class _Raises(_ScriptedModel):
    async def ainvoke(self, messages):
        raise RuntimeError("secret-internal-detail")


def test_a_model_error_ends_the_run_with_a_message_and_no_tool_runs():
    calls = []

    result = _run(_loop(_Raises(), _registry(calls)).run("s", "u"))

    assert result.stopped == "model_error"
    assert result.text and "secret-internal-detail" not in result.text
    assert calls == [] and result.calls == []


@pytest.mark.parametrize("content", ["", "   \n", ["not", "text"]])
def test_a_reply_with_nothing_usable_asks_to_rephrase_and_runs_no_tool(content):
    calls = []
    model = _ScriptedModel(AIMessage(content=content))

    result = _run(_loop(model, _registry(calls)).run("s", "u"))

    assert result.stopped == "no_usable_reply"
    assert result.text
    assert calls == []


def test_malformed_tool_call_json_gets_one_chance_to_correct_and_runs_no_tool():
    calls = []
    broken = AIMessage(
        content="",
        invalid_tool_calls=[
            {"name": "lookup", "args": "{not json", "id": "1", "error": "bad", "type": "invalid_tool_call"}
        ],
    )
    model = _ScriptedModel(broken, AIMessage(content="Which access do you mean?"))

    result = _run(_loop(model, _registry(calls)).run("s", "u"))

    assert result.stopped is None
    assert result.text == "Which access do you mean?"
    assert calls == []


@pytest.mark.parametrize(
    "bad_call",
    [
        _call("apply_plan", question="x"),  # not registered
        _call("lookup"),  # missing argument
        _call("lookup", question="x", scope="prod"),  # undeclared key
    ],
)
def test_a_refused_call_is_told_to_the_model_and_the_run_can_recover(bad_call):
    calls = []
    model = _ScriptedModel(bad_call, AIMessage(content="Sorry, what do you need?"))

    result = _run(_loop(model, _registry(calls)).run("s", "u"))

    assert result.stopped is None
    assert result.text == "Sorry, what do you need?"
    assert calls == [] and result.calls == []
    tool_messages = [m for m in model.seen[1] if isinstance(m, ToolMessage)]
    assert len(tool_messages) == 1 and "refused" in tool_messages[0].content.lower()


def test_repeated_refusals_stop_the_run_at_the_retry_budget_with_no_default_tool():
    calls = []
    model = _ScriptedModel(
        _call("apply_plan", call_id="1", question="x"),
        _call("apply_plan", call_id="2", question="x"),
        _call("apply_plan", call_id="3", question="x"),
        AIMessage(content="never reached"),
    )

    result = _run(_loop(model, _registry(calls), max_retries=1).run("s", "u"))

    assert result.stopped == "retry_limit"
    assert result.text
    assert calls == [] and result.calls == []


def test_a_zero_retry_budget_stops_on_the_first_refusal():
    model = _ScriptedModel(_call("apply_plan", question="x"), AIMessage(content="never"))

    result = _run(_loop(model, _registry([]), max_retries=0).run("s", "u"))

    assert result.stopped == "retry_limit"


def test_a_call_after_a_refused_call_in_the_same_reply_is_not_run():
    calls = []
    two = AIMessage(
        content="",
        tool_calls=[
            {"name": "apply_plan", "args": {"question": "x"}, "id": "1"},
            {"name": "lookup", "args": {"question": "should not run"}, "id": "2"},
        ],
    )
    model = _ScriptedModel(two, AIMessage(content="ok"))

    result = _run(_loop(model, _registry(calls)).run("s", "u"))

    assert calls == []
    answered = {m.tool_call_id for m in model.seen[1] if isinstance(m, ToolMessage)}
    assert answered == {"1", "2"}  # every call id is answered, so the model's history is valid
    assert result.stopped is None


def _tool(name, run, out=_Answer):
    return Tool(name=name, description=name, input_model=_Query, output_model=out,
                authority=Authority.READ, run=run)


def test_a_result_that_fails_its_schema_stops_the_run_and_is_not_retried():
    ran = []

    async def wrong(args):
        ran.append(1)
        return {"answer": 42}

    model = _ScriptedModel(_call("t", question="x"), AIMessage(content="never"))

    result = _run(_loop(model, ToolRegistry([_tool("t", wrong)])).run("s", "u"))

    assert result.stopped == "tool_result_invalid"
    assert ran == [1]  # the tool ran once; running it again could repeat a side effect
    assert result.text


def test_a_tool_that_raises_stops_the_run_and_leaks_nothing():
    ran = []

    async def boom(args):
        raise RuntimeError("secret-internal-detail")

    async def after(args):
        ran.append("after")
        return _Answer(answer="x")

    two = AIMessage(content="", tool_calls=[
        {"name": "boom", "args": {"question": "q"}, "id": "1"},
        {"name": "after", "args": {"question": "q"}, "id": "2"},
    ])
    registry = ToolRegistry([_tool("boom", boom), _tool("after", after)])

    result = _run(_loop(_ScriptedModel(two), registry).run("s", "u"))

    assert result.stopped == "tool_error"
    assert "secret-internal-detail" not in result.text and result.text
    assert ran == []
