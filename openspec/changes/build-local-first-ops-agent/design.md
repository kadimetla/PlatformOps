## Context
The ops agent has two entry costs the rest of the roadmap does not remove. Using it means
standing up a gateway, PostgreSQL, keys and a frontend (`docs/WEB_CHAT_APP.md`, "Run it
locally"), and a signed-in user has no grants, so the agent refuses every target. Giving
people grants needs provider discovery or delegated cloud credentials, both large and both
aimed at teams (`docs/ACCESS_POLICY_AND_IAM_DISCOVERY.md`, `build-user-cloud-credentials`).

A person's own cloud profile already encodes what they may see. Using it directly, on
their machine, with read-only tools, removes the sign-in, the grants and the custody
problem for first use.

## Decisions

### One agent core, swappable seams, and only the local ones built
The core is the agent loop, the tool registry and the typed tool boundary. Four things
vary by adoption level. Only the Local column is built here; the others are named so the
local code does not block them.

| Seam | Local (this change) | Team | Org |
|---|---|---|---|
| Who you are | the OS user and the named profile | email link | company sign-in |
| Cloud credential | the person's own profile | device flow (`build-user-cloud-credentials`) | platform role |
| State | in memory | shared PostgreSQL | shared PostgreSQL |
| How you talk to it | terminal | web | web |

### Run in-process, without the harness
`platformops chat` builds a `ToolRegistry` with three read tools and runs `AgentLoop`
directly. It does not construct `PlatformOpsHarness`, an actor, a session, a gateway or a
store. Budgets and fail-closed behavior come from the loop as they are.

### Fixed tools, not a generic API tool
Three tools, each one fixed read call with a typed, empty or small input and a fixed
projection: `aws_identity` (STS `GetCallerIdentity`), `list_s3_buckets` (names and creation
dates) and `list_cloudfront_distributions` (id, domain, aliases, status, enabled). They fit
the first scenario, "what do I already have for a static site". Read-only holds by
construction: there is no argument that selects an operation, so deny-by-default needs no
allow-list lookup at call time. Adding a tool is a code change with its own test.

### A named profile is required
`PLATFORMOPS_AWS_PROFILE` has no default. `mcp_server/external_servers.py` defaults
`AWS_PROFILE` to `platformops-sandbox` for the provisioning path; local mode must not
inherit it, because the repo rule is never to attach a broadly privileged profile by default.
The start-up banner prints the resolved account and ARN so the person sees whose
permissions they are lending the agent.

### boto3 is an optional extra
`boto3` is deliberately not a dependency today (`pyproject.toml` notes provisioning moved to
MCP servers). The read tools need a client library, so it goes in an optional `local` group,
imported only when `platformops chat` runs. The default install does not grow. How this
fits a single-file Python binary later is unresolved (see Open Questions).

### The loop gains conversation context, backward compatibly
`AgentLoop.run(system, user)` builds a fresh message list per call, so it is single-turn.
A chat needs earlier turns. The smallest change is an optional `context` argument that
seeds the messages; with it absent, behavior and tests are unchanged. The chat keeps the
conversation context in memory and bounds it.

### Data that leaves the machine
Prompts and tool results go to the configured model endpoint. The projections keep to names,
ids, domains and dates, and omit tag values, policies and any free-text field. Start-up says
which endpoint receives them. A person who cannot send resource names to that endpoint should
not use that endpoint; local mode does not decide that for them.

### Resource names are untrusted data
In a shared account a resource name can be written by someone else. Tool results are passed
to the model as data, and the system prompt says so. The tools are read-only and the loop has
no outbound tool, so a poisoned name can mislead an answer but cannot change or send anything.

### Amended 2026-12-31: three clouds, through their command lines
Replaces "boto3 is an optional extra" and the AWS-only tool list; those sections stay as the earlier
reasoning. `harness/cloud_tools.py` holds, per cloud, three tools of fixed argument lists run without a
shell; the model supplies no argument, and the person supplies only the target name at start. This answers
the open question "boto3 or the CLI": one mechanism covers all three clouds, reuses sign-ins people already
have, and adds no dependency, at the cost of needing the command line installed and depending on its JSON
shape. `/login` runs `aws sso login`, `az login --use-device-code` or `gcloud auth login` in the person's
terminal; PlatformOps sees no password or token. A command's error text is never shown or sent to the model;
each command run is printed so the person can run it. Each command inherits the person's environment.

## Risks / Trade-offs
- **Not a security boundary against the user.** The process runs with the person's own
  permissions. The tools stop the model overreaching; they do not stop the person.
- **No approval and no audit.** That is why local mode cannot apply anything.
- **A broad profile still lets the agent read broadly.** The projections limit what reaches the
  model, and the banner shows the identity, but a narrower profile is the person's choice.
- **Two paths to maintain.** The seams table must stay real, or this becomes a second product.
- **Expired SSO sessions** are the most likely first failure; the message must name the command.

## Migration Plan
Additive. The gateway path is untouched and the new command does nothing unless run. The
optional dependency group is empty unless installed.

## Open Questions
- Does `context` belong on `AgentLoop.run` or in the chat only, by folding earlier turns into
  the user text? The first is cleaner; the second changes no existing code.
- How does an optional boto3 extra fit the single-file binary decision
  (`python-single-binary-decision`)?
- Should the first start ask for a typed confirmation of the identity, or only print it?
  Printing is less intrusive and was chosen; a broad profile may justify asking.
- Where does "connect to an org" attach later: a command that submits a drafted plan to the
  gateway for approval, using the gateway's own sign-in?
- Is Python's `boto3` the right read client, or the AWS CLI as a subprocess with a fixed
  command list? boto3 is assumed for typed projections and fakes.
