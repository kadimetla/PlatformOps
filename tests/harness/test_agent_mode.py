"""Agent mode in the harness (first-slice task 2.2).

Off by default. When on, a new message runs the ops agent loop with the registry
(`provision` only) instead of the router. The tenant gate, session check,
conversation ownership and the pending-question/answer path are the router's own.
A single `_DirectFake` serves both the loop and the provision workflow, so its
response order is the call order: loop reply, workflow calls, loop reply.
"""
import asyncio

import pytest
from langchain_core.messages import AIMessage

from harness.core import PlatformOpsHarness
from interaction.events import EventKind, HITLEvent, PlatformOpsEvent
from tests.harness.test_core import (
    _DirectFake, _INVOICES_DEV_HINT, _invoices_dev_grant, _provision_call, _session,
)
from tests.harness.test_ops_agent import _COMPLETE_PROVISION, _MISSING_HOSTNAME


def _run(coro):
    return asyncio.run(coro)


def _call_provision(request="deploy the invoices frontend"):
    return AIMessage(content="", tool_calls=[
        {"name": "provision", "args": {"request": request}, "id": "p1"}])


def _agent(model):
    return PlatformOpsHarness(model, agent_mode=True)


def _alice():
    return _session(execution_grants=[_invoices_dev_grant()])


def test_the_default_is_the_router_and_agent_mode_is_explicit():
    assert PlatformOpsHarness(_DirectFake()).mode == "router"
    assert PlatformOpsHarness(_DirectFake(), agent_mode=False).mode == "router"
    assert _agent(_DirectFake()).mode == "agent"


def test_a_message_that_needs_no_tool_gets_the_agents_own_text_and_nothing_pends():
    harness = _agent(_DirectFake(AIMessage(content="Hello. I can help provision infrastructure.")))

    event = _run(harness.start_run(_alice(), "c1", "hello"))

    assert isinstance(event, PlatformOpsEvent)
    assert event.kind == EventKind.AGENT_MESSAGE
    assert event.payload == {"text": "Hello. I can help provision infrastructure."}
    assert harness._pending_intake == {}


def test_a_provisioning_request_calls_the_tool_and_returns_its_outcome():
    harness = _agent(_DirectFake(_call_provision(), *_COMPLETE_PROVISION, AIMessage(content="All set.")))

    event = _run(harness.start_run(_alice(), "c1", "deploy invoices", scope_hint=_INVOICES_DEV_HINT))

    assert event.kind == EventKind.ROUTE_RESOLVED
    assert event.payload["ready_to_route"] is True
    assert event.payload["profile_id"] == "aws-static-web"


def test_a_missing_field_pends_a_question_and_the_answer_resumes_the_same_request():
    harness = _agent(_DirectFake(
        _call_provision(), *_MISSING_HOSTNAME, AIMessage(content="I need one detail."),
        *_COMPLETE_PROVISION,
    ))
    alice = _alice()

    question = _run(harness.start_run(alice, "c1", "deploy invoices", scope_hint=_INVOICES_DEV_HINT))

    assert isinstance(question, HITLEvent)
    assert question.event_id == harness._pending_intake["c1"].interrupt_id

    outcome = _run(harness.resume_clarification(alice, "c1", question.event_id, "invoices.dev.example.com"))

    assert outcome.payload["ready_to_route"] is True
    assert "c1" not in harness._pending_intake


def test_the_same_answer_twice_is_refused_the_second_time():
    harness = _agent(_DirectFake(
        _call_provision(), *_MISSING_HOSTNAME, AIMessage(content="ok"), *_COMPLETE_PROVISION,
    ))
    alice = _alice()
    question = _run(harness.start_run(alice, "c1", "deploy", scope_hint=_INVOICES_DEV_HINT))
    _run(harness.resume_clarification(alice, "c1", question.event_id, "invoices.dev.example.com"))

    with pytest.raises(ValueError):
        _run(harness.resume_clarification(alice, "c1", question.event_id, "invoices.dev.example.com"))


def test_with_no_target_the_tool_is_refused_and_the_workflow_never_runs():
    # Only loop replies are scripted: a workflow call would raise out of responses.
    harness = _agent(_DirectFake(_call_provision(), AIMessage(content="Sorry.")))

    event = _run(harness.start_run(_alice(), "c1", "deploy invoices", scope_hint=None))

    assert event.payload["ready_to_route"] is False
    assert event.payload["unsupported_reason"] == "tenant not authorized for this route"


def test_a_model_error_is_a_message_not_an_exception():
    class _Down(_DirectFake):
        async def ainvoke(self, _m):
            raise RuntimeError("secret-internal-detail")

    event = _run(_agent(_Down()).start_run(_alice(), "c1", "deploy invoices"))

    assert event.kind == EventKind.AGENT_MESSAGE
    assert event.payload["text"] and "secret-internal-detail" not in event.payload["text"]
    assert _agent(_Down())._pending_intake == {}


def test_a_new_message_while_a_question_is_pending_is_refused_as_on_the_router():
    harness = _agent(_DirectFake(_call_provision(), *_MISSING_HOSTNAME, AIMessage(content="ok")))
    alice = _alice()
    _run(harness.start_run(alice, "c1", "deploy", scope_hint=_INVOICES_DEV_HINT))

    with pytest.raises(ValueError, match="already pending"):
        _run(harness.start_run(alice, "c1", "another"))


def test_another_actor_cannot_use_someone_elses_conversation():
    harness = _agent(_DirectFake(
        _call_provision(), *_COMPLETE_PROVISION, AIMessage(content="ok"), AIMessage(content="x"),
    ))
    _run(harness.start_run(_alice(), "c1", "deploy", scope_hint=_INVOICES_DEV_HINT))

    with pytest.raises(ValueError, match="another actor"):
        _run(harness.start_run(_session(user_id="mallory"), "c1", "hi"))


def test_an_expired_session_is_refused_before_any_model_call():
    with pytest.raises(ValueError, match="expired"):
        _run(_agent(_DirectFake()).start_run(_session(expired=True), "c1", "hi"))


# A run that a cap stops commits nothing (build-ops-agent task 2.9, first part).

def _capped(model, max_steps=1):
    from harness.agent_loop import LoopSettings
    from harness.agent_mode import AgentMode
    from harness.ops_agent import OpsAgent

    ops = OpsAgent(model)
    return ops, AgentMode(ops, model, LoopSettings(max_steps=max_steps))


def test_a_run_stopped_by_a_cap_after_a_tool_asked_a_question_commits_nothing():
    model = _DirectFake(_call_provision(), *_MISSING_HOSTNAME)
    ops, mode = _capped(model)

    event = _run(mode.handle(_alice(), "c1", "deploy invoices", scope_hint=_INVOICES_DEV_HINT))

    assert event.kind == EventKind.AGENT_MESSAGE
    assert ops.pending == {}  # the question the tool raised was not kept
    assert "c1" not in ops._bound  # and the conversation is not bound to the sub-agent


def test_a_run_stopped_by_a_cap_after_a_routed_result_reports_no_route():
    model = _DirectFake(_call_provision(), *_COMPLETE_PROVISION)
    ops, mode = _capped(model)

    event = _run(mode.handle(_alice(), "c1", "deploy invoices", scope_hint=_INVOICES_DEV_HINT))

    assert event.kind == EventKind.AGENT_MESSAGE
    assert event.kind != EventKind.ROUTE_RESOLVED


def test_a_model_error_after_a_tool_ran_commits_nothing():
    # No reply is scripted after the tool call, so the model's second call fails.
    ops, mode = _capped(_DirectFake(_call_provision(), *_MISSING_HOSTNAME), max_steps=8)

    event = _run(mode.handle(_alice(), "c1", "deploy invoices", scope_hint=_INVOICES_DEV_HINT))

    assert event.kind == EventKind.AGENT_MESSAGE
    assert ops.pending == {}
    assert "c1" not in ops._bound
