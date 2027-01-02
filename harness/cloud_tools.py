"""Read-only cloud tools that run each cloud's own command line.

The person's existing `aws`, `az` or `gcloud` sign-in is the authority; nothing
here sees or stores a credential. Each tool is one or two fixed argument lists
with no shell and no argument the model can supply, so the model cannot choose
an operation, however broad the sign-in is. Only a fixed projection of each
result is returned, capped in size. Nothing creates, changes or deletes.

A failure becomes a short message in the result, never the command's own error
text, so a credential in an error cannot reach the model or the screen.
"""
import asyncio
import json
import os
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from harness.tool_registry import Authority, Tool

MAX_ITEMS = 50
_MAX_FIELD = 200
_TIMEOUT_SECONDS = 45

# argv -> (exit code, stdout, stderr)
Runner = Callable[[Sequence[str]], Awaitable[tuple[int, str, str]]]


async def run_command(argv: Sequence[str]) -> tuple[int, str, str]:
    # gcloud must fail rather than stop to ask a question.
    env = os.environ | {"CLOUDSDK_CORE_DISABLE_PROMPTS": "1"}
    process = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    try:
        out, err = await asyncio.wait_for(process.communicate(), _TIMEOUT_SECONDS)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    return process.returncode, out.decode(errors="replace"), err.decode(errors="replace")


class NoInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Listing(BaseModel):
    items: list[dict[str, str]] = []
    total: int = 0
    truncated: bool = False
    error: str | None = None


_SIGN_IN = re.compile(
    r"az login|gcloud auth login|sso login|expired|AADSTS|Unable to locate credentials"
    r"|InvalidClientTokenId|do not currently have an active account|Reauthentication",
    re.IGNORECASE,
)
_DENIED = re.compile(r"AccessDenied|AuthorizationFailed|PERMISSION_DENIED|Forbidden|does not have", re.IGNORECASE)
_BUSY = re.compile(r"Throttl|TooManyRequests|\b429\b|RATE_LIMIT", re.IGNORECASE)


def _explain(stderr: str, program: str) -> str:
    if _SIGN_IN.search(stderr):
        return "You are not signed in, or the sign-in has expired. Type /login."
    if _DENIED.search(stderr):
        return "Your cloud identity is not allowed to read that."
    if _BUSY.search(stderr):
        return "The cloud asked us to slow down. Try again shortly."
    return f"The {program} command failed. Run the command shown above to see why."


class _Failed(Exception):
    pass


async def _json(runner: Runner, argv: list[str]):
    try:
        code, out, err = await runner(argv)
    except FileNotFoundError:
        raise _Failed(f"The {argv[0]} command line is not installed.") from None
    except asyncio.TimeoutError:
        raise _Failed(f"The {argv[0]} command took too long.") from None
    if code != 0:
        raise _Failed(_explain(err, argv[0]))
    try:
        return json.loads(out) if out.strip() else []
    except json.JSONDecodeError:
        raise _Failed(f"The {argv[0]} command returned something unreadable.") from None


def _row(**fields) -> dict[str, str]:
    return {key: str(value)[:_MAX_FIELD] for key, value in fields.items() if value not in (None, "")}


def _tool(name: str, description: str, read: Callable[[], Awaitable[list[dict[str, str]]]]) -> Tool:
    async def run(_: NoInput) -> Listing:
        try:
            rows = await read()
        except _Failed as failure:
            return Listing(error=str(failure))
        except (AttributeError, KeyError, TypeError):
            return Listing(error="The cloud returned a shape this tool does not understand.")
        return Listing(items=rows[:MAX_ITEMS], total=len(rows), truncated=len(rows) > MAX_ITEMS)

    return Tool(
        name=name,
        description=description,
        input_model=NoInput,
        output_model=Listing,
        authority=Authority.READ,
        run=run,
    )


def _aws(profile: str, run: Runner) -> list[Tool]:
    def argv(*command: str) -> list[str]:
        return ["aws", *command, "--profile", profile, "--output", "json"]

    async def identity():
        data = await _json(run, argv("sts", "get-caller-identity"))
        return [_row(account=data["Account"], arn=data["Arn"])]

    async def buckets():
        data = await _json(run, argv("s3api", "list-buckets"))
        return [_row(name=b["Name"], created=b.get("CreationDate")) for b in data.get("Buckets", [])]

    async def distributions():
        data = await _json(run, argv("cloudfront", "list-distributions")) or {}
        found = (data.get("DistributionList") or {}).get("Items") or []
        return [
            _row(
                id=d["Id"],
                domain=d.get("DomainName"),
                aliases=", ".join((d.get("Aliases") or {}).get("Items") or []),
                status=d.get("Status"),
                enabled=d.get("Enabled"),
            )
            for d in found
        ]

    return [
        _tool("aws_identity", "Show which AWS account and identity is signed in.", identity),
        _tool("list_s3_buckets", "List the S3 buckets in the AWS account.", buckets),
        _tool("list_cloudfront_distributions", "List the CloudFront distributions.", distributions),
    ]


def _azure(subscription: str, run: Runner) -> list[Tool]:
    def argv(*command: str) -> list[str]:
        return ["az", *command, "--subscription", subscription, "--output", "json"]

    async def identity():
        data = await _json(run, argv("account", "show"))
        return [
            _row(
                subscription=data["name"],
                subscription_id=data["id"],
                tenant_id=data.get("tenantId"),
                user=(data.get("user") or {}).get("name"),
            )
        ]

    async def groups():
        data = await _json(run, argv("group", "list"))
        return [_row(name=g["name"], location=g.get("location")) for g in data]

    async def resources():
        data = await _json(run, argv("resource", "list"))
        return [
            _row(
                name=r["name"],
                type=r.get("type"),
                group=r.get("resourceGroup"),
                location=r.get("location"),
            )
            for r in data
        ]

    return [
        _tool("azure_identity", "Show which Azure subscription and user is signed in.", identity),
        _tool("list_resource_groups", "List the resource groups in the subscription.", groups),
        _tool("list_resources", "List all resources in the subscription, with their types.", resources),
    ]


def _gcp(project: str, run: Runner) -> list[Tool]:
    def argv(*command: str) -> list[str]:
        return ["gcloud", *command, "--format=json"]

    async def identity():
        accounts = await _json(run, argv("auth", "list", "--filter=status:ACTIVE"))
        if not accounts:
            raise _Failed("You are not signed in. Type /login.")
        found = await _json(run, argv("projects", "describe", project))
        return [
            _row(account=accounts[0]["account"], project=found["projectId"], project_name=found.get("name"))
        ]

    async def buckets():
        data = await _json(run, argv("storage", "buckets", "list", f"--project={project}"))
        return [_row(name=b["name"], location=b.get("location")) for b in data]

    async def services():
        data = await _json(run, argv("services", "list", "--enabled", f"--project={project}"))
        return [_row(name=s["config"]["name"]) for s in data]

    return [
        _tool("gcp_identity", "Show which Google account and project is in use.", identity),
        _tool("list_storage_buckets", "List the Cloud Storage buckets in the project.", buckets),
        _tool("list_enabled_services", "List the APIs enabled in the project.", services),
    ]


@dataclass(frozen=True)
class Cloud:
    target_flag: str
    find_target: str
    tools: Callable[[str, Runner], list[Tool]]
    login: Callable[[str], list[str]]


async def list_targets(cloud_name: str, run: Runner) -> str:
    """The subscriptions, projects or profiles this sign-in can name, one per line."""
    try:
        if cloud_name == "azure":
            data = await _json(run, ["az", "account", "list", "--output", "json"])
            names = [row["name"] for row in data]
        elif cloud_name == "gcp":
            data = await _json(run, ["gcloud", "projects", "list", "--format=json"])
            names = [row["projectId"] for row in data]
        else:  # the AWS command prints plain lines, not JSON
            try:
                code, out, err = await run(["aws", "configure", "list-profiles"])
            except FileNotFoundError:
                raise _Failed("The aws command line is not installed.") from None
            if code != 0:
                raise _Failed(_explain(err, "aws"))
            names = out.split()
    except _Failed as failure:
        return str(failure)
    except (KeyError, TypeError):
        return "The cloud returned a shape this tool does not understand."
    if not names:
        return "None found."
    more = f"\n  (showing {MAX_ITEMS} of {len(names)})" if len(names) > MAX_ITEMS else ""
    return "\n".join(f"  {str(name)[:_MAX_FIELD]}" for name in names[:MAX_ITEMS]) + more


CLOUDS: dict[str, Cloud] = {
    "aws": Cloud(
        "--profile", "aws configure list-profiles", _aws,
        lambda profile: ["aws", "sso", "login", "--profile", profile],
    ),
    "azure": Cloud(
        "--subscription", "az account list -o table", _azure,
        lambda _: ["az", "login", "--use-device-code"],
    ),
    "gcp": Cloud(
        "--project", "gcloud projects list", _gcp,
        lambda _: ["gcloud", "auth", "login", "--no-launch-browser"],
    ),
}
