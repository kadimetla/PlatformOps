"""`/runs` with agent mode on (first-slice task 2.2). Same auth and event stream."""
import json
import logging

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from transports.http import create_app
from tests.transports.test_http import (
    _DirectFake, _ORIGIN, _app_and_session, _extract_interrupt_id, _invoices_dev_grant,
    _provision_tool_call, _run_input,
)


def _client(model, *, agent_mode, execution_grants=None):
    authenticator, resolver, issued = _app_and_session(execution_grants=execution_grants)
    client = TestClient(
        create_app(model=model, authenticator=authenticator, actor_resolver=resolver,
                   agent_mode=agent_mode)
    )
    client.cookies.set("platformops_session", issued.set_cookie._token)
    client.headers.update({"origin": _ORIGIN, "x-csrf-proof": issued.csrf_proof})
    return client


def _events(response):
    return [json.loads(l[len("data: "):]) for l in response.text.splitlines() if l.startswith("data: ")]


def test_agent_text_streams_as_the_assistant_message_with_no_card():
    client = _client(_DirectFake(AIMessage(content="Hello. How can I help?")), agent_mode=True)

    response = client.post("/runs", json=_run_input("t1", "r1", text="hello"))

    events = _events(response)
    types = [e["type"] for e in events]
    assert response.status_code == 200
    assert types == ["RUN_STARTED", "TEXT_MESSAGE_START", "TEXT_MESSAGE_CONTENT",
                     "TEXT_MESSAGE_END", "RUN_FINISHED"]
    assert next(e for e in events if e["type"] == "TEXT_MESSAGE_CONTENT")["delta"] == "Hello. How can I help?"


def test_agent_mode_still_needs_a_session():
    client = _client(_DirectFake(), agent_mode=True)
    client.cookies.clear()

    assert client.post("/runs", json=_run_input("t1", "r1", text="hi")).status_code == 401


def test_the_mode_is_stated_when_the_app_is_built(caplog):
    with caplog.at_level(logging.INFO, logger="platformops.gateway"):
        _client(_DirectFake(), agent_mode=True)
        _client(_DirectFake(), agent_mode=False)

    messages = [r.getMessage() for r in caplog.records]
    assert any("ops agent mode: agent" in m for m in messages)
    assert any("ops agent mode: router" in m for m in messages)


def _loop_calls_provision():
    return AIMessage(content="", tool_calls=[
        {"name": "provision", "args": {"request": "deploy invoices"}, "id": "p1"}])


def test_a_question_is_asked_over_runs_and_the_answer_resumes_the_same_request():
    client = _client(
        _DirectFake(
            _loop_calls_provision(),
            _provision_tool_call("select_deployment_profile", profile_id="aws-static-web"),
            _provision_tool_call(
                "extract_aws_static_web_request",
                frontend_artifact_uri="s3://releases/invoices-ui.tar.gz",
                clarifying_question="Which hostname should serve the frontend?",
            ),
            AIMessage(content="I need one detail."),
            _provision_tool_call("select_deployment_profile", profile_id="aws-static-web"),
            _provision_tool_call(
                "extract_aws_static_web_request",
                frontend_artifact_uri="s3://releases/invoices-ui.tar.gz",
                frontend_hostname="invoices.dev.example.com",
            ),
        ),
        agent_mode=True,
        execution_grants=[_invoices_dev_grant()],
    )

    first = client.post(
        "/runs",
        json=_run_input("t2", "r1", text="deploy invoices",
                        forwarded_props={"scope": "aiq:it/invoices/dev"}),
    )
    assert first.status_code == 200
    assert "Which hostname should serve the frontend?" in first.text
    assert "a2ui.createSurface" in first.text  # the existing form card
    interrupt_id = _extract_interrupt_id(first.text)

    second = client.post(
        "/runs",
        json=_run_input("t2", "r2", resume=[{
            "interruptId": interrupt_id, "status": "resolved",
            "payload": {"value": "invoices.dev.example.com"},
        }]),
    )

    assert second.status_code == 200
    assert '"success"' in second.text
    assert client.post(  # the same answer a second time is refused
        "/runs",
        json=_run_input("t2", "r3", resume=[{
            "interruptId": interrupt_id, "status": "resolved",
            "payload": {"value": "invoices.dev.example.com"},
        }]),
    ).status_code == 400


def test_a_client_selected_capability_does_not_bring_back_the_router():
    # If the router ran, "provision.static-site" would start the workflow and
    # consume a response meant for the agent's text reply.
    client = _client(_DirectFake(AIMessage(content="Just the agent.")), agent_mode=True)

    response = client.post(
        "/runs",
        json=_run_input("t3", "r1", text="hello",
                        forwarded_props={"capabilityId": "provision.static-site"}),
    )

    assert "Just the agent." in response.text
