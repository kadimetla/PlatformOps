"""A recorded scripted conversation through the gateway (first-slice task 2.5).

A signed-in actor asks for a static website in agent mode. The agent calls the
`provision` tool, which asks for a hostname. The actor answers, and the request
resumes to a routed outcome. The model is scripted, so nothing here needs a
credential. The server's response events are recorded in
`fixtures/agent_provision_conversation.json` with ids and times normalized, and
this test replays the conversation and requires the same events. The browser-flow
test (first-slice task 5.1) reuses the file.

To re-record after an intended change, then review the diff:
    uv run python -m tests.transports.test_agent_conversation_fixture
"""
import json
import re
from pathlib import Path

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from transports.http import create_app
from tests.transports.test_http import (
    _DirectFake, _ORIGIN, _app_and_session, _extract_interrupt_id, _invoices_dev_grant,
    _provision_tool_call, _run_input,
)

FIXTURE = Path(__file__).parent / "fixtures" / "agent_provision_conversation.json"
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})")


def _scripted_model():
    return _DirectFake(
        AIMessage(content="", tool_calls=[
            {"name": "provision", "args": {"request": "deploy invoices"}, "id": "p1"}]),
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
    )


def _client():
    authenticator, resolver, issued = _app_and_session(execution_grants=[_invoices_dev_grant()])
    client = TestClient(create_app(
        model=_scripted_model(), authenticator=authenticator, actor_resolver=resolver,
        agent_mode=True,
    ))
    client.cookies.set("platformops_session", issued.set_cookie._token)
    client.headers.update({"origin": _ORIGIN, "x-csrf-proof": issued.csrf_proof})
    return client


def _events(response):
    return [json.loads(line[len("data: "):]) for line in response.text.splitlines()
            if line.startswith("data: ")]


def _normalized(value, ids):
    """Replace each distinct uuid with <id-N> in order of first appearance, so
    "the surface is the interrupt" survives, and every timestamp with <time>."""
    if isinstance(value, dict):
        return {k: _normalized(v, ids) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalized(v, ids) for v in value]
    if isinstance(value, str):
        value = _UUID.sub(lambda m: ids.setdefault(m.group(0), f"<id-{len(ids) + 1}>"), value)
        return _TIME.sub("<time>", value)
    return value


def record() -> dict:
    client = _client()
    ids: dict[str, str] = {}
    first_body = _run_input("thread-1", "run-1", text="deploy invoices",
                            forwarded_props={"scope": "aiq:it/invoices/dev"})
    first = client.post("/runs", json=first_body)
    interrupt_id = _extract_interrupt_id(first.text)
    answer_body = _run_input("thread-1", "run-2", resume=[{
        "interruptId": interrupt_id, "status": "resolved",
        "payload": {"value": "invoices.dev.example.com"},
    }])
    second = client.post("/runs", json=answer_body)
    repeat = client.post("/runs", json=answer_body)
    return _normalized({"steps": [
        {"name": "request", "request": first_body, "status": first.status_code,
         "events": _events(first)},
        {"name": "answer", "request": answer_body, "status": second.status_code,
         "events": _events(second)},
        {"name": "answer-repeated", "request": answer_body, "status": repeat.status_code,
         "events": _events(repeat)},
    ]}, ids)


def test_the_scripted_conversation_replays_to_the_recorded_events():
    recorded = json.loads(FIXTURE.read_text())

    assert record() == recorded


def test_the_recorded_run_asks_one_question_then_routes_once():
    steps = {s["name"]: s for s in json.loads(FIXTURE.read_text())["steps"]}

    asked, answered, repeated = steps["request"], steps["answer"], steps["answer-repeated"]
    finish = lambda step: step["events"][-1]  # noqa: E731
    assert asked["status"] == 200 and finish(asked)["outcome"]["type"] == "interrupt"
    assert finish(asked)["outcome"]["interrupts"][0]["message"] == "Which hostname should serve the frontend?"
    assert answered["status"] == 200 and finish(answered)["outcome"] == {"type": "success"}
    assert finish(answered)["result"]["ready_to_route"] is True
    assert repeated["status"] == 400 and repeated["events"] == []


def test_the_recorded_question_card_is_the_interrupt():
    first = json.loads(FIXTURE.read_text())["steps"][0]["events"]

    surface = next(e for e in first if e.get("name") == "a2ui.createSurface")
    interrupt = first[-1]["outcome"]["interrupts"][0]
    assert surface["value"]["createSurface"]["surfaceId"] == interrupt["id"]


def test_the_fixture_holds_no_real_ids_times_or_credentials():
    text = FIXTURE.read_text()

    assert not _UUID.search(text) and not _TIME.search(text)
    for secret in ("platformops_session", "x-csrf-proof", "csrf_proof"):
        assert secret not in text


if __name__ == "__main__":
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(record(), indent=2, sort_keys=True) + "\n")
    print(f"recorded {FIXTURE}")
