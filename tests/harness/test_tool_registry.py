"""The ops agent's tool registry (build-ops-agent task 1.1).

A tool is a code registry entry. The model can only name a registered tool, its
arguments and its result are schema-checked, and no authority class can apply,
seal or execute: those stay behind the approval gate.
"""
import asyncio

import pytest
from pydantic import BaseModel, ValidationError

from harness.tool_registry import Authority, Tool, ToolRefused, ToolRegistry


class _In(BaseModel):
    question: str


class _Out(BaseModel):
    answer: str


def _run(coro):
    return asyncio.run(coro)


def _tool(name="lookup", authority=Authority.READ, run=None, calls=None):
    async def default(args: _In) -> _Out:
        if calls is not None:
            calls.append(args)
        return _Out(answer=args.question.upper())

    return Tool(
        name=name,
        description="test tool",
        input_model=_In,
        output_model=_Out,
        authority=authority,
        run=run or default,
    )


def test_a_registered_tool_runs_with_typed_input_and_returns_typed_output():
    registry = ToolRegistry([_tool()])

    result = _run(registry.call("lookup", {"question": "hi"}))

    assert result == _Out(answer="HI")


def test_an_unregistered_name_is_refused_and_no_tool_code_runs():
    calls = []
    registry = ToolRegistry([_tool(calls=calls)])

    with pytest.raises(ToolRefused) as refused:
        _run(registry.call("apply_plan", {"question": "x"}))

    assert refused.value.reason == "unknown_tool"
    assert calls == []


def test_malformed_arguments_are_refused_and_no_tool_code_runs():
    calls = []
    registry = ToolRegistry([_tool(calls=calls)])

    for bad in ({}, {"question": 3}, {"question": "ok", "scope": "prod"}, "not a dict"):
        with pytest.raises(ToolRefused) as refused:
            _run(registry.call("lookup", bad))
        assert refused.value.reason == "invalid_arguments"
    assert calls == []


def test_a_result_that_fails_its_schema_is_discarded():
    async def wrong(args: _In):
        return {"answer": 42}

    registry = ToolRegistry([_tool(run=wrong)])

    with pytest.raises(ToolRefused) as refused:
        _run(registry.call("lookup", {"question": "x"}))

    assert refused.value.reason == "invalid_result"


def test_no_authority_class_can_apply_seal_or_execute():
    assert {a.value for a in Authority} == {
        "read",
        "advise",
        "propose",
        "request_approval",
    }
    with pytest.raises(ValueError):
        Authority("execute")
    with pytest.raises(ValidationError):
        Tool(
            name="apply",
            description="x",
            input_model=_In,
            output_model=_Out,
            authority="apply",
            run=lambda args: None,
        )


def test_duplicate_or_blank_names_are_rejected_at_startup():
    with pytest.raises(ValueError):
        ToolRegistry([_tool("a"), _tool("a")])
    with pytest.raises(ValueError):
        ToolRegistry([_tool(" ")])


def test_listing_exposes_name_description_and_authority_only():
    registry = ToolRegistry([_tool("lookup", Authority.ADVISE)])

    assert registry.describe() == [
        {"name": "lookup", "description": "test tool", "authority": "advise"}
    ]
