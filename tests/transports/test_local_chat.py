"""The local read-only cloud chat (build-local-first-ops-agent).

A scripted model and a fake command runner: no cloud, no credentials, no network.
"""
import asyncio
import json

import pytest
from langchain_core.messages import AIMessage

from harness.cloud_tools import CLOUDS, MAX_ITEMS
from harness.tool_registry import Authority, ToolRefused, ToolRegistry
from transports import cli
from transports.local_chat import chat

CLOUD_NAMES = ("aws", "azure", "gcp")
_ANSWERS = {
    ("aws", "sts", "get-caller-identity"): {"Account": "111", "Arn": "arn:aws:iam::111:user/p"},
    ("aws", "s3api", "list-buckets"): {"Buckets": [{"Name": "site", "CreationDate": "2026-01-01"}]},
    ("aws", "cloudfront", "list-distributions"): {"DistributionList": {"Items": [
        {"Id": "E1", "DomainName": "d.example", "Aliases": {"Items": ["a.example"]},
         "Status": "Deployed", "Enabled": True, "Comment": "private note"}]}},
    ("az", "account", "show"): {"name": "Sub", "id": "s-1", "tenantId": "t-1", "user": {"name": "p@x"}},
    ("az", "group", "list"): [{"name": "rg1", "location": "eastus", "tags": {"k": "secret-tag"}}],
    ("az", "resource", "list"): [{"name": "st1", "type": "Microsoft.Storage/storageAccounts",
                                  "resourceGroup": "rg1", "location": "eastus"}],
    ("gcloud", "auth", "list"): [{"account": "p@x"}],
    ("gcloud", "projects", "describe"): {"projectId": "proj", "name": "Proj"},
    ("gcloud", "storage", "buckets"): [{"name": "b1", "location": "US"}],
    ("gcloud", "services", "list"): [{"config": {"name": "run.googleapis.com"}}],
}
_READ_VERBS = {"get-caller-identity", "list-buckets", "list-distributions", "show", "list", "describe"}


class _Runner:
    def __init__(self, code=0, stderr="", answers=_ANSWERS):
        self.calls = []
        self.code, self.stderr, self.answers = code, stderr, answers

    async def __call__(self, argv):
        self.calls.append(list(argv))
        if self.code:
            return self.code, "", self.stderr
        return 0, json.dumps(self.answers[tuple(argv[:3])]), ""


class _Model:
    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        self.seen.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def _say(text):
    return AIMessage(content=text)


def _use(tool, **args):
    return AIMessage(content="", tool_calls=[{"name": tool, "args": args, "id": "c1"}])


def _run(lines, model=None, runner=None, cloud="azure", sign_in=None):
    runner, out, signed = runner or _Runner(), [], []
    lines = iter(lines)

    def read_line(_):
        try:
            return next(lines)
        except StopIteration:
            raise EOFError from None

    asyncio.run(chat(
        cloud, "target-1", model=model or _Model(), runner=runner,
        read_line=read_line, write=out.append,
        sign_in=sign_in or (lambda argv: signed.append(argv) or 0),
    ))
    return "\n".join(out), runner, signed


@pytest.mark.parametrize("cloud", CLOUD_NAMES)
def test_every_tool_only_reads_and_returns_its_rows(cloud):
    runner = _Runner()
    registry = ToolRegistry(CLOUDS[cloud].tools("target-1", runner))

    for tool in registry.describe():
        result = asyncio.run(registry.call(tool["name"], {}))
        assert result.error is None and result.total == 1, tool["name"]
        assert tool["authority"] == Authority.READ.value
    assert len(registry.describe()) == 3
    for argv in runner.calls:
        words = [word for word in argv[1:] if not word.startswith("--")]
        assert _READ_VERBS & set(words), argv
        assert not {"create", "delete", "update", "put", "set", "remove", "deploy"} & set(words)


@pytest.mark.parametrize("cloud", CLOUD_NAMES)
def test_the_model_can_pass_no_argument_and_nothing_is_run(cloud):
    runner = _Runner()
    tools = CLOUDS[cloud].tools("target-1", runner)
    registry = ToolRegistry(tools)

    with pytest.raises(ToolRefused):
        asyncio.run(registry.call(tools[1].name, {"command": "delete"}))
    with pytest.raises(ToolRefused):
        asyncio.run(registry.call("delete_everything", {}))
    assert runner.calls == []


def test_only_the_projected_fields_come_back():
    text, _, _ = _run(["/run list_resource_groups"])
    assert "rg1" in text and "secret-tag" not in text
    text, _, _ = _run(["/run list_cloudfront_distributions"], cloud="aws")
    assert "a.example" in text and "private note" not in text


def test_a_long_list_is_capped_and_says_so():
    many = [{"name": f"rg{n}"} for n in range(MAX_ITEMS + 5)]
    runner = _Runner(answers=_ANSWERS | {("az", "group", "list"): many})

    text, _, _ = _run(["/run list_resource_groups"], runner=runner)

    assert f"{MAX_ITEMS + 5} item(s) (showing {MAX_ITEMS})" in text


def test_the_banner_shows_the_identity_and_the_limits_without_a_model_call():
    model = _Model()

    text, runner, _ = _run([], model=model)

    assert "p@x" in text and "read-only" in text and "model provider" in text
    assert "> az account show --subscription target-1" in text
    assert model.seen == [] and len(runner.calls) == 1


def test_a_question_uses_a_tool_and_the_next_turn_sees_the_first():
    model = _Model(_use("list_resource_groups"), _say("You have rg1."), _say("In eastus."))

    text, runner, _ = _run(["what do I have?", "where is it?"], model=model)

    assert "You have rg1." in text and "In eastus." in text
    assert runner.calls[-1][:3] == ["az", "group", "list"]
    assert ("user", "what do I have?") in model.seen[-1]
    assert ("assistant", "You have rg1.") in model.seen[-1]


def test_a_model_error_is_named_the_next_turn_works_and_nothing_of_it_is_kept():
    model = _Model(ValueError("sk-secret"), _say("Back."))

    text, _, _ = _run(["first", "second"], model=model)

    assert "(model error: ValueError)" in text and "sk-secret" not in text
    assert "Back." in text
    assert ("user", "first") not in model.seen[-1]


@pytest.mark.parametrize(
    ("stderr", "message"),
    [
        ("Please run 'az login' to setup account. token=abc", "Type /login"),
        ("AuthorizationFailed: token=abc", "not allowed"),
        ("TooManyRequests token=abc", "slow down"),
        ("boom token=abc", "command failed"),
    ],
)
def test_a_cloud_failure_is_one_short_message_with_no_error_text(stderr, message):
    text, _, _ = _run([], runner=_Runner(code=1, stderr=stderr))

    assert message in text and "token=abc" not in text


def test_a_command_line_that_is_not_installed_is_said_plainly():
    async def missing(argv):
        raise FileNotFoundError

    text, _, _ = _run([], runner=missing, cloud="aws")

    assert "aws command line is not installed" in text


@pytest.mark.parametrize(
    ("cloud", "command"),
    [("aws", ["aws", "sso", "login"]), ("azure", ["az", "login"]), ("gcp", ["gcloud", "auth", "login"])],
)
def test_login_runs_the_clouds_own_sign_in_only_when_the_person_types_it(cloud, command):
    _, _, signed = _run([], cloud=cloud)
    assert signed == []

    _, _, signed = _run(["/login"], cloud=cloud)
    assert signed[0][: len(command)] == command


def test_terminal_codes_in_a_resource_name_are_not_printed():
    runner = _Runner(answers=_ANSWERS | {("az", "group", "list"): [{"name": "a\x1b[2Jb"}]})

    text, _, _ = _run(["/run list_resource_groups"], runner=runner)

    assert "\x1b" not in text


@pytest.mark.parametrize(("cloud", "flag"), [("aws", "--profile"), ("azure", "--subscription"), ("gcp", "--project")])
def test_a_missing_target_names_the_flag_and_starts_nothing(cloud, flag, monkeypatch, capsys):
    monkeypatch.delenv("PLATFORMOPS_AWS_PROFILE", raising=False)
    monkeypatch.setattr("transports.local_chat.run_local_chat", lambda *a: pytest.fail("started"))

    assert cli.main(["chat", "--cloud", cloud]) == 2
    assert flag in capsys.readouterr().err
