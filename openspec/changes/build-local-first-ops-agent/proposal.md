## Why
Trying the ops agent today takes an hour: PostgreSQL, three generated keys, a gateway,
the frontend, a model, and a sign-in link made by hand. Once there, a new account has
no grants, so the agent can refuse everything. The paths that fix access (provider
discovery, company sign-in, delegated cloud credentials) are large and are for teams.

The goal here is easy adoption: a person with a model and a cloud profile they already
use should be able to ask the agent about their own cloud in minutes, safely, with
nothing installed beyond the tool. The cloud's own permissions already say what that
person may see, so a local mode can use them directly and add organization controls
later as optional layers, not as the entry fee.

## What Changes
- Add **`platformops chat`**: a terminal conversation that runs the existing agent loop
  in-process, with no gateway, database or sign-in.
- Require an **explicit cloud profile** (no default) and print the identity it will use
  (account and ARN) at start.
- Add **three fixed, read-only AWS tools**: who am I, list S3 buckets, list CloudFront
  distributions. No generic "call any API" tool, and no tool that creates, changes or deletes.
- Enforce read-only **in our code**, independent of how broad the profile is.
- Keep **boto3 an optional extra**, so the core install stays light.
- Let the loop take **conversation context**, so a chat has more than one turn.
- Say plainly, in the product and the docs, what local mode cannot do: apply changes,
  approve, or leave an audit trail. Those need the organization gateway.

*Amended 2026-12-31 (owner asked for AWS, Azure or GCP sign-in, runnable now):* the chat covers all three
clouds, `--cloud aws|azure|gcp`, each with three fixed read tools and a named target (`--profile`,
`--subscription`, `--project`). The tools run the cloud's own command line instead of boto3, so the optional
extra above is not added. `/login` runs that command line's sign-in when the person types it. The AWS-only
text and the "Azure and GCP" non-goal are superseded.

*Amended 2026-12-31 (second):* `platformops web` serves the existing web page and `/runs` on this machine
with the same agent, so "a local web page" is no longer a non-goal (`docs/LOCAL_HARNESS_DESIGN.md`). It binds
to the loopback address, needs a one-time token and refuses another host or origin
(`tests/transports/test_local_web.py`).

## Non-Goals
- Applying, creating, updating or deleting anything, and the `provision` tool in local mode.
- A gateway, sign-in, database or any stored state; saving transcripts.
- Plan generation (the read-only IaC MCP server is a later step).
- Azure and GCP, a local web page, and the terminal UI beyond a simple prompt.
- Submitting a plan to an organization gateway ("connect to an org"). The seam is
  named in the design, not built.
- Replacing the gateway path. It stays the path for approval and audit.

## Capabilities

### New Capabilities
- `local-first-ops-agent`: a zero-infrastructure, read-only conversation over the person's
  own cloud profile, with the allow-list, the identity banner and honest limits.

### Modified Capabilities
None.

## Impact
Adds a `chat` subcommand to `transports/cli.py`, a small `transports/local_chat.py`, three tools
under `harness/` and a backward-compatible `context` option on `AgentLoop.run`. Adds an
optional `local` dependency group for boto3. Needs a model through the existing
`PLATFORMOPS_MODEL` settings and an AWS profile with read access for the manual trial.
Every other task uses fakes. Overlaps `build-local-store` (not used here: nothing is stored)
and answers an open question in `build-user-cloud-credentials` (a local profile as a
separate source, with no gateway custody).
