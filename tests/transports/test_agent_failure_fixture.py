"""Recorded failure runs through the gateway (first-slice task 5.2).

In agent mode a model error and a step cap each end the run with one short
message and a 200, and never an unhandled error. The server's events for both
are recorded in `fixtures/agent_failure_runs.json`; this test replays them
against the real app and requires the same events, and the browser tests read
the same file. The model is scripted, so nothing here needs a credential.

To re-record after an intended change, then review the diff:
    uv run python -m tests.transports.test_agent_failure_fixture
"""
import json
from pathlib import Path

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from transports.http import create_app
from tests.transports.test_agent_conversation_fixture import _events
from tests.transports.test_http import (
    _DirectFake, _ORIGIN, _app_and_session, _invoices_dev_grant, _run_input,
)

FIXTURE = Path(__file__).parent / "fixtures" / "agent_failure_runs.json"


class _ModelDown(_DirectFake):
    async def ainvoke(self, _messages):
        raise RuntimeError("secret-internal-detail")


class _NeverStops(_DirectFake):
    """Calls `provision` on every step. With no target the tool is refused
    cheaply, so the loop runs until the step limit."""

    async def ainvoke(self, _messages):
        return AIMessage(content="", tool_calls=[
            {"name": "provision", "args": {"request": "deploy"}, "id": "p1"}])


def _run(model):
    authenticator, resolver, issued = _app_and_session(execution_grants=[_invoices_dev_grant()])
    client = TestClient(create_app(
        model=model, authenticator=authenticator, actor_resolver=resolver, agent_mode=True))
    client.cookies.set("platformops_session", issued.set_cookie._token)
    client.headers.update({"origin": _ORIGIN, "x-csrf-proof": issued.csrf_proof})
    body = _run_input("thread-1", "run-1", text="deploy invoices")
    response = client.post("/runs", json=body)
    return {"request": body, "status": response.status_code, "events": _events(response)}


def record() -> dict:
    return {"runs": [
        {"name": "model-error", **_run(_ModelDown())},
        {"name": "step-cap", **_run(_NeverStops())},
    ]}


def test_the_failure_runs_replay_to_the_recorded_events():
    assert record() == json.loads(FIXTURE.read_text())


def test_each_failure_ends_with_one_short_message_and_no_internal_detail():
    for run in json.loads(FIXTURE.read_text())["runs"]:
        finish = run["events"][-1]
        assert run["status"] == 200 and finish["type"] == "RUN_FINISHED"
        assert finish["outcome"] == {"type": "success"}
        text = finish["result"]["text"]
        assert 0 < len(text) < 120 and "secret-internal-detail" not in json.dumps(run)
        assert any(e.get("delta") == text for e in run["events"])


if __name__ == "__main__":
    FIXTURE.write_text(json.dumps(record(), indent=2, sort_keys=True) + "\n")
    print(f"recorded {FIXTURE}")
