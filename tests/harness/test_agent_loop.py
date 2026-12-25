"""The ops agent's bounded loop (build-ops-agent task 1.2).

The model is a scripted fake that returns a finite list of responses and
raises when it runs out, so a test that does not script a call proves the call
was never made. No credentials. The loop's job here is only to alternate model
responses and registry calls; fail-closed handling is task 1.4 and the token
and time budgets are task 1.3.
"""
import asyncio

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from pydantic import BaseModel

from harness.agent_loop import AgentLoop, LoopSettings
from harness.tool_registry import Authority, Tool, ToolRegistry


class _Query(BaseModel):
    question: str


class _Answer(BaseModel):
    answer: str


class _ScriptedModel:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.bound = None
        self.seen = []

    def bind_tools(self, tools, **_kwargs):
        self.bound = tools
        return self

    async def ainvoke(self, messages):
        self.seen.append(list(messages))
        return self.responses.pop(0)


def _call(name, call_id="c1", **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


def _registry(calls):
    async def lookup(args: _Query) -> _Answer:
        calls.append(args.question)
        return _Answer(answer=f"re: {args.question}")

    return ToolRegistry(
        [
            Tool(
                name="lookup",
                description="Look something up.",
                input_model=_Query,
                output_model=_Answer,
                authority=Authority.READ,
                run=lookup,
            )
        ]
    )


def _run(coro):
    return asyncio.run(coro)


def test_a_scripted_conversation_reaches_the_final_text_and_the_typed_result():
    calls = []
    model = _ScriptedModel(
        _call("lookup", question="my access"),
        AIMessage(content="You can read the invoices project."),
    )

    result = _run(AgentLoop(model, _registry(calls), settings=LoopSettings(max_steps=4)).run("system", "what can I do?"))

    assert result.text == "You can read the invoices project."
    assert result.stopped is None
    assert [(c.name, c.result) for c in result.calls] == [
        ("lookup", _Answer(answer="re: my access"))
    ]
    assert calls == ["my access"]


def test_the_tool_result_is_given_back_to_the_model_as_a_tool_message():
    model = _ScriptedModel(
        _call("lookup", call_id="abc", question="x"), AIMessage(content="done")
    )

    _run(AgentLoop(model, _registry([]), settings=LoopSettings(max_steps=4)).run("system", "hi"))

    second_turn = model.seen[1]
    tool_messages = [m for m in second_turn if isinstance(m, ToolMessage)]
    assert len(tool_messages) == 1
    assert tool_messages[0].tool_call_id == "abc"
    assert _Answer.model_validate_json(tool_messages[0].content) == _Answer(answer="re: x")


def test_a_reply_with_no_tool_call_ends_the_run_with_no_registry_call():
    calls = []
    model = _ScriptedModel(AIMessage(content="Hello."))

    result = _run(AgentLoop(model, _registry(calls), settings=LoopSettings(max_steps=4)).run("system", "hi"))

    assert result.text == "Hello."
    assert result.calls == []
    assert calls == []


def test_the_model_is_shown_exactly_the_registry_tools():
    model = _ScriptedModel(AIMessage(content="ok"))

    _run(AgentLoop(model, _registry([]), settings=LoopSettings(max_steps=4)).run("system", "hi"))

    assert [t["function"]["name"] for t in model.bound] == ["lookup"]
    assert model.bound[0]["function"]["description"] == "Look something up."
    assert model.bound[0]["function"]["parameters"]["properties"].keys() == {"question"}


def test_a_model_that_never_stops_calling_tools_is_cut_off_at_the_step_limit():
    calls = []
    model = _ScriptedModel(*[_call("lookup", call_id=str(i), question="again") for i in range(10)])

    result = _run(AgentLoop(model, _registry(calls), settings=LoopSettings(max_steps=3)).run("system", "hi"))

    assert result.stopped == "step_limit"
    assert len(calls) == 3
    assert result.text  # a clear message, not silence


def test_several_tool_calls_in_one_reply_run_in_order():
    calls = []
    two = AIMessage(
        content="",
        tool_calls=[
            {"name": "lookup", "args": {"question": "a"}, "id": "1"},
            {"name": "lookup", "args": {"question": "b"}, "id": "2"},
        ],
    )
    model = _ScriptedModel(two, AIMessage(content="done"))

    result = _run(AgentLoop(model, _registry(calls), settings=LoopSettings(max_steps=4)).run("system", "hi"))

    assert calls == ["a", "b"]
    assert [c.name for c in result.calls] == ["lookup", "lookup"]


def test_a_nonpositive_step_limit_is_rejected_at_construction():
    with pytest.raises(ValueError):
        AgentLoop(_ScriptedModel(), _registry([]), settings=LoopSettings(max_steps=0))


def test_the_tool_the_model_names_is_the_tool_that_runs():
    ran = []

    async def first(args: _Query) -> _Answer:
        ran.append("first")
        return _Answer(answer="1")

    async def second(args: _Query) -> _Answer:
        ran.append("second")
        return _Answer(answer="2")

    def _tool(name, run):
        return Tool(
            name=name,
            description=name,
            input_model=_Query,
            output_model=_Answer,
            authority=Authority.READ,
            run=run,
        )

    registry = ToolRegistry([_tool("first", first), _tool("second", second)])
    model = _ScriptedModel(_call("second", question="x"), AIMessage(content="done"))

    result = _run(AgentLoop(model, registry, settings=LoopSettings(max_steps=4)).run("system", "hi"))

    assert ran == ["second"]
    assert [c.name for c in result.calls] == ["second"]
