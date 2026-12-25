"""The ops agent routes a conversation to a sub-agent and keeps it there.

Every model is scripted; no credentials. The sequence of scripted responses
doubles as proof of which calls were made: a `_DirectFake` raises when it runs
out of responses, so a test that supplies no classification response proves
classification did not run.
"""
import asyncio

import pytest

from gateway.dispatcher import _TENANT_POLICY
from gateway.schemas import Intent, ScopeHint, TenantRef
from harness.core import PlatformOpsHarness
from harness.ops_agent import AgentTurn, OpsAgent
from interaction.events import EventKind, HITLEvent, PlatformOpsEvent
from tests.harness.test_core import (
    _DirectFake,
    _INVOICES_DEV_HINT,
    _invoices_dev_grant,
    _provision_call,
    _session,
    _tool_call,
)

_COMPLETE_PROVISION = (
    _provision_call("select_deployment_profile", profile_id="aws-static-web"),
    _provision_call(
        "extract_aws_static_web_request",
        frontend_artifact_uri="s3://releases/invoices-ui.tar.gz",
        frontend_hostname="invoices.dev.example.com",
    ),
)

_MISSING_HOSTNAME = (
    _provision_call("select_deployment_profile", profile_id="aws-static-web"),
    _provision_call(
        "extract_aws_static_web_request",
        frontend_artifact_uri="s3://releases/invoices-ui.tar.gz",
        clarifying_question="Which hostname should serve the frontend?",
    ),
)


def _run(coro):
    return asyncio.run(coro)


def test_explicit_capability_reaches_the_sub_agent_without_classifying():
    # No `select_intent` response is scripted. If classification ran, the
    # fake would hand the provision call to the classifier and fail.
    harness = PlatformOpsHarness(_DirectFake(*_COMPLETE_PROVISION))

    event = _run(
        harness.start_run(
            _session(execution_grants=[_invoices_dev_grant()]),
            "conv-1",
            "deploy the invoices frontend",
            scope_hint=_INVOICES_DEV_HINT,
            capability_id="provision.static-site",
        )
    )

    assert isinstance(event, PlatformOpsEvent)
    assert event.payload["ready_to_route"] is True
    assert event.payload["profile_id"] == "aws-static-web"


def test_unknown_capability_is_rejected_before_any_model_call():
    harness = PlatformOpsHarness(_DirectFake())

    with pytest.raises(ValueError, match="unknown capability"):
        _run(
            harness.start_run(
                _session(), "conv-2", "anything", capability_id="provision.nonexistent"
            )
        )


def test_a_selected_capability_still_passes_the_tenant_gate():
    harness = PlatformOpsHarness(_DirectFake())
    other_tenant = ScopeHint(
        tenant=TenantRef(org="other", bu="team"), project="invoices", workspace="dev"
    )

    event = _run(
        harness.start_run(
            _session(execution_grants=[_invoices_dev_grant()]),
            "conv-3",
            "deploy the invoices frontend",
            scope_hint=other_tenant,
            capability_id="provision.static-site",
        )
    )

    assert event.payload == {
        "intent": "provision",
        "route": "provision",
        "ready_to_route": False,
        "mutation_requested": True,
        "approval_required": False,
        "unsupported_reason": "tenant not authorized for this route",
    }


def test_a_conversation_stays_with_its_sub_agent_without_reclassifying():
    harness = PlatformOpsHarness(
        _DirectFake(
            _tool_call(intent="provision"),
            *_COMPLETE_PROVISION,
            # Second message: only the sub-agent's own calls. A classifier
            # call here would consume the wrong response and fail.
            *_COMPLETE_PROVISION,
        )
    )
    session = _session(execution_grants=[_invoices_dev_grant()])

    first = _run(
        harness.start_run(
            session, "conv-4", "deploy the invoices frontend", scope_hint=_INVOICES_DEV_HINT
        )
    )
    second = _run(
        harness.start_run(
            session, "conv-4", "same again please", scope_hint=_INVOICES_DEV_HINT
        )
    )

    assert first.payload["ready_to_route"] is True
    assert second.payload["ready_to_route"] is True


def test_a_conversation_bound_to_one_flow_refuses_another_capability():
    class _Other:
        agent_id = "other"
        intent = Intent.COMPLIANCE_CHECK
        route_id = "compliance_check"
        mutation_requested = False

        async def start(self, *_args, **_kwargs):  # pragma: no cover - must not run
            raise AssertionError("must not be reached")

    agent = OpsAgent(
        _DirectFake(*_COMPLETE_PROVISION),
        extra_agents={"other": _Other()},
        extra_capabilities={"other.thing": "other"},
    )
    session = _session(execution_grants=[_invoices_dev_grant()])
    _run(
        agent.handle(
            session,
            "conv-5",
            "deploy",
            scope_hint=_INVOICES_DEV_HINT,
            capability_id="provision.static-site",
        )
    )

    with pytest.raises(ValueError, match="start a new conversation"):
        _run(
            agent.handle(
                session,
                "conv-5",
                "check this",
                scope_hint=_INVOICES_DEV_HINT,
                capability_id="other.thing",
            )
        )


def test_a_new_message_while_a_question_is_pending_is_refused():
    harness = PlatformOpsHarness(_DirectFake(*_MISSING_HOSTNAME))
    session = _session(execution_grants=[_invoices_dev_grant()])
    pending = _run(
        harness.start_run(
            session,
            "conv-6",
            "deploy the invoices frontend",
            scope_hint=_INVOICES_DEV_HINT,
            capability_id="provision.static-site",
        )
    )
    assert isinstance(pending, HITLEvent)

    with pytest.raises(ValueError, match="question is already pending"):
        _run(
            harness.start_run(
                session,
                "conv-6",
                "something else",
                scope_hint=_INVOICES_DEV_HINT,
                capability_id="provision.static-site",
            )
        )

    # The pending question is untouched and still answerable.
    assert harness._pending_intake["conv-6"].interrupt_id == pending.event_id


def test_an_answer_re_checks_live_tenant_policy(monkeypatch):
    """A resumed answer must not run under authority stored when the
    question was asked. Before this change the provision resume path reused
    the stored scope hint and never re-ran check_tenant_policy."""
    harness = PlatformOpsHarness(
        _DirectFake(*_MISSING_HOSTNAME, *_COMPLETE_PROVISION)
    )
    session = _session(execution_grants=[_invoices_dev_grant()])
    pending = _run(
        harness.start_run(
            session,
            "conv-7",
            "deploy the invoices frontend",
            scope_hint=_INVOICES_DEV_HINT,
            capability_id="provision.static-site",
        )
    )

    monkeypatch.setitem(_TENANT_POLICY, ("aiq:it", Intent.PROVISION), False)

    with pytest.raises(ValueError, match="tenant not authorized"):
        _run(
            harness.resume_clarification(
                session, "conv-7", pending.event_id, "invoices.dev.example.com"
            )
        )

    # Refused, not consumed: once policy allows the route again, the same
    # answer resumes the same question.
    monkeypatch.setitem(_TENANT_POLICY, ("aiq:it", Intent.PROVISION), True)
    event = _run(
        harness.resume_clarification(
            session, "conv-7", pending.event_id, "invoices.dev.example.com"
        )
    )
    assert event.payload["ready_to_route"] is True


def test_the_ops_agent_routes_to_whatever_sub_agent_is_registered():
    class _Echo:
        agent_id = "echo"
        intent = Intent.PROVISION
        route_id = "provision"
        mutation_requested = False

        def __init__(self):
            self.texts: list[str] = []

        async def start(self, actor, conversation_id, text, scope_hint, model):
            from datetime import datetime, timezone
            from uuid import uuid4

            self.texts.append(text)
            return AgentTurn(
                event=PlatformOpsEvent(
                    event_id=str(uuid4()),
                    request_id=conversation_id,
                    kind=EventKind.ROUTE_RESOLVED,
                    payload={"echo": text},
                    created_at=datetime.now(timezone.utc),
                )
            )

    echo = _Echo()
    agent = OpsAgent(
        _DirectFake(),
        extra_agents={"echo": echo},
        extra_capabilities={"echo.say": "echo"},
    )

    first = _run(
        agent.handle(
            _session(), "conv-8", "hello", scope_hint=_INVOICES_DEV_HINT, capability_id="echo.say"
        )
    )
    second = _run(agent.handle(_session(), "conv-8", "again", scope_hint=_INVOICES_DEV_HINT))

    assert first.payload == {"echo": "hello"}
    assert second.payload == {"echo": "again"}
    assert echo.texts == ["hello", "again"]
