"""`platformops web`: the local cloud chat behind `/runs` (no cloud, no network)."""
import json

from fastapi.testclient import TestClient

from tests.transports.test_local_chat import _Model, _Runner, _say, _use
from transports.local_chat import LocalAgent
from transports.local_web import create_local_app

BASE = "http://127.0.0.1:8765"


def _client(model):
    commands: list[str] = []
    agent = LocalAgent("azure", "s-1", model=model, runner=_Runner(), on_command=commands.append)
    app = create_local_app(agent, token="tok", port=8765, commands=commands)
    return TestClient(app, base_url=BASE)


def _post(client, text="what do I have?", thread="t1", headers=None):
    return client.post("/runs", headers={"x-csrf-proof": "tok"} | (headers or {}), json={
        "threadId": thread, "runId": "r1", "state": {}, "tools": [], "context": [],
        "forwardedProps": {"scope": "aiq:it/invoices/dev"},
        "messages": [{"id": "m1", "role": "user", "content": text}],
    })


def _events(response):
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_a_question_is_answered_as_agui_events_that_show_what_was_run():
    events = _events(_post(_client(_Model(_use("list_resource_groups"), _say("You have rg1.")))))

    assert [e["type"] for e in events] == [
        "RUN_STARTED", "TEXT_MESSAGE_START", "TEXT_MESSAGE_CONTENT", "TEXT_MESSAGE_END", "RUN_FINISHED",
    ]
    assert events[2]["delta"].startswith("You have rg1.")
    assert "ran: az group list --subscription s-1" in events[2]["delta"]


def test_each_conversation_has_its_own_earlier_turns():
    model = _Model(_say("one"), _say("two"), _say("three"))
    client = _client(model)
    _post(client, "first", "a")

    _post(client, "other", "b")
    assert ("user", "first") not in model.seen[-1]

    _post(client, "again", "a")
    assert ("user", "first") in model.seen[-1]


def test_without_the_token_nothing_runs():
    model = _Model()
    client = _client(model)

    assert _post(client, headers={"x-csrf-proof": "wrong"}).status_code == 401
    assert model.seen == []


def test_another_origin_or_host_is_refused_even_with_the_token():
    model = _Model()
    client = _client(model)

    assert _post(client, headers={"origin": "http://evil.example"}).status_code == 403
    assert _post(client, headers={"host": "evil.example:8765"}).status_code == 403
    assert model.seen == []


def _reply(client, text):
    return _events(_post(client, text))[2]["delta"]


def test_a_typed_command_runs_a_fixed_tool_with_no_model_call():
    model = _Model()
    client = _client(model)

    assert "rg1" in _reply(client, "/run list_resource_groups")
    assert "ran: az group list" in _reply(client, "/run list_resource_groups")
    assert "p@x" in _reply(client, "/who")
    assert "list_resources" in _reply(client, "/tools")
    assert "/run <tool>" in _reply(client, "/help")
    assert "terminal" in _reply(client, "/login")
    assert model.seen == []


def test_a_shell_command_cannot_be_run_from_the_page():
    model = _Model()
    client = _client(model)

    assert "Unknown command" in _reply(client, "/sh rm -rf /")
    assert "No tool named" in _reply(client, "/run az group delete")
    assert "ran:" not in _reply(client, "/sh az group list")
    assert model.seen == []


def test_switching_in_one_conversation_leaves_the_others_alone():
    client = _client(_Model())

    assert "Now on gcp" in _events(_post(client, "/use gcp proj", "a"))[2]["delta"]

    assert "gcp: proj" in _events(_post(client, "/who", "a"))[2]["delta"]
    assert "azure: s-1" in _events(_post(client, "/who", "b"))[2]["delta"]
