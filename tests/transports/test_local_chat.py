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
    ("az", "account", "list"): [{"name": "Sub One"}, {"name": "Sub Two"}],
    ("gcloud", "projects", "list"): [{"projectId": "proj"}],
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


def test_use_switches_cloud_and_target_and_the_tools_follow():
    text, runner, _ = _run(["/use gcp proj", "/run list_storage_buckets", "/tools"])

    assert "Now on gcp: proj" in text and "b1" in text and "list_enabled_services" in text
    assert runner.calls[-1][:3] == ["gcloud", "storage", "buckets"]
    assert "--project=proj" in runner.calls[-1]


def test_a_name_with_spaces_is_one_argument():
    _, runner, _ = _run(["/use azure Sub Two", "/run list_resources"])

    assert runner.calls[-1][-4:] == ["--subscription", "Sub Two", "--output", "json"]


def test_a_target_that_cannot_be_read_is_not_switched_to():
    class _OnlyFirst(_Runner):
        async def __call__(self, argv):
            if "nope" in argv:
                self.calls.append(list(argv))
                return 1, "", "AuthorizationFailed"
            return await super().__call__(argv)

    text, runner, _ = _run(["/use azure nope", "/run list_resources"], runner=_OnlyFirst())

    assert "Still on azure target-1" in text
    assert "target-1" in runner.calls[-1]


@pytest.mark.parametrize("line", ["/use", "/use azure", "/use oracle x", "/use azure --debug"])
def test_a_malformed_switch_runs_nothing_new(line):
    text, runner, _ = _run([line])

    assert "Type /use" in text and len(runner.calls) == 1  # the banner only


def test_accounts_lists_the_names_to_switch_to():
    text, _, _ = _run(["/accounts", "/accounts gcp"])

    assert "Sub One" in text and "Sub Two" in text and "proj" in text


def test_earlier_turns_do_not_follow_you_to_another_account():
    model = _Model(_say("one"), _say("two"), _say("three"))

    _run(["first", "/use azure Sub Two", "second", "/use azure target-1", "third"], model=model)

    assert ("user", "first") not in model.seen[1]
    assert ("user", "first") in model.seen[2]


def test_the_model_has_no_tool_that_switches():
    model = _Model(_use("use", cloud="gcp", target="proj"), _say("I cannot."))

    _, runner, _ = _run(["switch to gcp"], model=model)

    assert all(argv[0] == "az" for argv in runner.calls)


def test_you_can_sign_in_to_another_cloud_before_switching_to_it():
    text, runner, signed = _run(["/login gcp"])

    assert signed == [["gcloud", "auth", "login", "--no-launch-browser"]]
    assert "/use gcp" in text and len(runner.calls) == 1


@pytest.mark.parametrize("line", ["/login oracle", "/login aws", "/login aws --x"])
def test_a_sign_in_that_cannot_be_run_runs_nothing(line):
    text, _, signed = _run([line])

    assert signed == [] and "Type /login" in text
