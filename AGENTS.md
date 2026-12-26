---
last_updated: 2026-12-20
owner: platformops-agent maintainers
scope: whole repo — cross-tool foundation
reviewed_by: unreviewed (refreshed 2026-12-20 against `main`; see the
  "Corrected 2026-12-20" notes below)
---

This is the shared, cross-tool foundation for any AI agent working in
this repo — CLI-specific files (`CLAUDE.md`, etc.) add tool-specific
detail on top, never contradict this one.

## Overview & stack
PlatformOps uses **LangGraph** (`StateGraph`, checkpointed graphs,
`langgraph.types.interrupt`/`Command` for human-in-the-loop). New work
goes through `workflows/` and
`gateway/`. *Corrected 2026-12-20: both exist on `main` (the earlier
"neither exists yet" text predates the intake, provision, onboarding and
browser-session work); see `docs/ROADMAP.md` for what is built.* Python 3.11+, MCP
servers for cloud reach (`mcp_server/external_servers.py` imports
`StdioServerParameters` from `google.adk.tools.mcp_tool.mcp_toolset`;
migrating to `langchain-mcp-adapters` is pending), Pydantic schemas
(to be added under `gateway/schemas.py` as workflows need them),
pytest.

A more advanced exploration of this same LangGraph direction exists on
`design/harness-architecture` — a rebuild that went much further
(`workflows/provision_stack/`, `workflows/inquiry/`, `workflows/intake/`,
`gateway/`, a Resource/Stack provisioning model, Kubernetes-cluster
provisioning). **That branch is not merged here.** Treat it as prior-art
reference to re-derive design from against this branch's actual,
earlier code — not something to cherry-pick wholesale. Its own document
map (`docs/HARNESS_DESIGN.md` on that branch) is the index if specific
design reasoning needs consulting.

**Direction under review (2026-12-24, brainstorming).** One LLM-driven ops
agent owns the conversation and calls sub-agents as tools; compliance and
access lookups are deterministic code tools, and one read-only reviewer covers
security and data-protection advice. The lightweight `gateway/` stays the
trusted boundary: agentgateway was evaluated and not adopted now. The browser
chat will use a WebSocket carrying AG-UI events (decided 2026-12-25); the HTTP
stream stays for the CLI, the terminal client and tests. The
capability picker and the intake matcher are parked. This is a
direction specified by the proposed change `build-ops-agent`; the record, with
what is built versus designed, is `docs/OPS_AGENT_DIRECTION.md`.

**Data store (decided 2026-12-25).** PostgreSQL is the durable store in local
development and in production; SQLite is not a supported topology (also
`build-user-registration`). In-memory stores are unit-test doubles only. The
local database is `deploy/platformops-postgres/README.md`.

## Architecture principles (hard rules)
- Deterministic checks (`spec/check_compliance.py`) stay deterministic
  — do not replace a code-level check with an LLM judgment call.
- Deny by default. A mutating action is allowed only if it matches an
  explicit allow-list entry and a recorded approval — never "probably
  fine."
- Write the absolute minimum code required for the immediate task.
  No speculative abstractions, no unrequested config surfaces.
- When editing existing code, make surgical changes — touch only the
  lines the task requires.
- State assumptions and surface tradeoffs before writing code when a
  request is ambiguous; don't guess silently.
- Never hardcode credentials. Never attach a broadly-privileged AWS
  profile — see `infra/README.md`.
- **Only commit when asked. Only push when asked.** Writing a doc or code
  is not permission to commit, and committing is not permission to push;
  they are separate, explicit steps. *(Moved here from `CLAUDE.md`
  2026-12-20 so every tool sees it.)*
- Add a rule to this file every time an agent does something here it
  should not repeat.

## Conventions
- `agents/` — removed (commit `87b2db4`); superseded by
  `workflows/`/`gateway/`.
- `workflows/` — LangGraph `StateGraph` workflows, named by what they
  process, not by framework (`intake/`, `provision/`, and others).
  *Corrected 2026-12-20: previously "does not exist yet".*
- `gateway/` — the trusted boundary: schemas, auth, dispatcher, command
  router, approval, resource-scope and organization records, browser
  sessions, and PostgreSQL adapters with in-memory fakes. Add only as an
  actual workflow needs it, not preemptively. *Corrected 2026-12-20.*
- `harness/`, `interaction/`, `transports/` — the runtime object every
  transport calls (`harness/core.py`, a thin facade over `harness/ops_agent.py`,
  which routes a conversation to a sub-agent; *added 2026-12-24*), AG-UI/A2UI rendering, and the
  CLI/HTTP/remote-TUI transports. `frontend/` is the Vite/React browser
  app (see `frontend/README.md`); `deploy/` holds local Postgres and
  Authentik compose files.
- `openspec/` — one folder per change under `openspec/changes/` with
  `proposal.md`, `design.md`, `specs/`, and `tasks.md`; `openspec/specs/`
  holds archived capability specs. See "OpenSpec delivery loop" below and
  `docs/ROADMAP.md`.
- `mcp_server/` — connection configs for third-party MCP servers (AWS
  IaC, CCAPI, Terraform). *2026-12-24: no non-test Python module imports it
  yet.* Imports `StdioServerParameters` from
  `google.adk.tools.mcp_tool.mcp_toolset`; migration to
  `langchain-mcp-adapters` pending.
- `skills/` — Agent Skills (`SKILL.md` per folder). `allowed-tools`
  frontmatter uses ADK's space-delimited string schema, not a YAML list.
- `spec/` — the durable, version-controlled reference architecture
  (`reference_architecture.md`, Given/When/Then) and its deterministic
  checker (`check_compliance.py`). Unaffected by the stack decision.
- `infra/` — IAM policy and resource-type allow-lists for the agent's
  own credentials.
- `docs/` — design docs; `docs/HARNESS_DESIGN.md` is the entry-point
  document map and `docs/ROADMAP.md` the delivery order. A non-trivial
  design gets a doc here and a map entry (see "Design process" below).
  *Corrected 2026-12-20: previously "does not exist yet".*
- `tests/` — pytest suite mirroring the source layout (`gateway/`,
  `harness/`, `interaction/`, `transports/`, `workflows/`, `skills/`).
  *Corrected 2026-12-20: previously "does not exist yet".*

## Design process
*Moved here from `CLAUDE.md` 2026-12-20; the process mirrors what was proven
on `design/harness-architecture` and is stack-independent.* The repo's
habit: **analyze/research before designing, design before building, and
capture every non-trivial design decision as a doc before code touches
it.** Implementation then follows the "OpenSpec delivery loop" below.

1. **Ground before designing.** Read the actual code (`grep`, not
   assumption) before claiming something is or isn't implemented. For
   third-party services/tools (AWS, MCP servers, other clouds), verify
   against current docs — don't rely on training-data recall for
   fast-moving integrations.
2. **Write the design as a doc under `docs/`**, not inline chat only, when
   it's substantial enough to matter later. Every doc gets:
   - A `## Status` line at the top stating plainly what's real vs.
     designed-only.
   - A real-vs-designed table for anything with meaningful build status.
   - A `## Sources` section with markdown links, if the doc used web
     research.
   - A `## How this relates to the existing docs` footer — link to what it
     extends or repeats; don't duplicate content that exists elsewhere.
3. **Cross-link it from `docs/HARNESS_DESIGN.md`'s document map.** That
   file is the entry point; a doc that isn't listed there is easy to lose.
4. **Correct prior docs in place, with a note, not silently.** When new
   research contradicts an earlier doc, edit the original with an explicit
   "corrected by X" note rather than deleting the history of why the
   earlier version said what it said.
5. **Commit and push only when asked** (see the hard rules above).

```
Preferred: edit the original doc, add a note explaining what changed and
why ("corrected by X — AWS's EKS docs split this into two roles"), leave
the rest of the doc's history legible.

Avoid: silently rewriting a section to match new findings, or deleting
the part that turned out to be wrong — that erases the reasoning trail
this whole project depends on.
```
```
Preferred: "Committed as <hash>. Not pushed — say the word."

Avoid: pushing (or committing) as the natural next step after writing a
doc, without being asked — writing content and publishing it are two
separate permissions in this repo.
```

## Document-writing style (for `docs/`)
Terse, grounded, `file:line`-referenced. No filler summaries. State the
finding, then the implication, then what it changes about prior design —
in that order. Tables over prose where more than three things are
compared. Don't restate a prior doc's reasoning; link to it.

## Anti-patterns to avoid (Preferred vs. Avoid)
**Deny by default, not a denylist:**
```python
# Preferred
if resource_type not in bundle.allowed_resource_types:
    return False

# Avoid
if resource_type in KNOWN_DANGEROUS_TYPES:
    return False  # implicitly allows everything else
```

**Minimum code, not a speculative config surface:**
```python
# Preferred — one field, added because a workflow actually needs it now
permissions_boundary_arn: Optional[str] = None

# Avoid — a generic bag "in case we need more later"
policy_overrides: Dict[str, Any] = Field(default_factory=dict)
```

**State uncertainty about third-party integrations, don't assert it:**
```
Preferred: "Confirmed for CloudFormation's AWS::IAM::Role; not
confirmed for Cloud Control API specifically — verify before relying
on it."

Avoid: "CCAPI supports PermissionsBoundary." (stated as fact, unchecked)
```

**Surgical edits, not drive-by cleanup:**
Don't reformat, rename, or refactor adjacent code while fixing an
unrelated bug — even if it's tempting and even if it's clearly better.
Flag it separately instead.

## Testing strategy
- Run `uv run pytest -q` (2026-12-20: 345 passed, 17 skipped; *corrected
  2026-12-24: 503 passed, 17 skipped*). Add real
  tests as `workflows/`/`gateway/` code lands: scripted fake chat models
  for LangGraph node tests, in-memory fakes for stores, no real model
  credentials. PostgreSQL tests skip without `PLATFORMOPS_DATABASE_URL`
  and must target an isolated development database only. *Corrected
  2026-12-20: previously "no pytest suite exists".*
- `spec/check_compliance.py` is independently runnable as a CLI check
  (`python spec/check_compliance.py <path>`).
- Bug fixes: reproduce with a failing test or a concrete repro command
  first, kept in the codebase, fix only the root cause.

## Commands
- Setup: `uv sync` (or `pip install -e .`)
- Tests: `uv run pytest -q`
- Compliance check: `python spec/check_compliance.py spec/example_submission.yaml`
- OpenSpec: `openspec list` (status), `openspec validate <change> --strict`,
  `openspec archive <change> --yes`
- Local database for development: `deploy/platformops-postgres/README.md`
- Serve the gateway: `python -m transports.gateway_app migrate`, then
  `uvicorn --factory transports.gateway_app:create_gateway_app`; required
  environment is listed in `transports/gateway_app.py`
- *Corrected 2026-12-20: workflows exist and run under test; the browser
  gateway cannot yet be served end to end until `compose-browser-gateway-app`
  lands (M0 in `docs/ROADMAP.md`).*

## Workflow
1. Before implementing something non-trivial, check
   `docs/HARNESS_DESIGN.md` for the relevant design doc and
   `docs/ROADMAP.md` for where the work sits. *Corrected 2026-12-20:
   both exist now.*
2. A resource-type or IAM-role addition always touches
   `infra/allowed-resource-types.json`/`infra/iam-policy.json` and the
   matching skill's checklist — never one without the other.
3. Verify third-party MCP server integration points (exact launch
   command, exact tool names, exact resource-schema support) against
   current docs before relying on them.

## OpenSpec delivery loop
Every non-trivial change is delivered through an OpenSpec change. One
change per area is in flight at a time; pick work in the order of
`docs/ROADMAP.md`.

1. **Read first.** Read the change's `proposal.md`, `design.md`,
   `specs/`, and `tasks.md`, and its row in the roadmap's dependency
   table. If something it depends on is not built, stop and say so.
2. **Branch.** `feature/<change-name>`; do not work on `main`.
3. **Build by task, tests first.** Follow `tasks.md` in order. Tests use
   fakes and no live credentials; add a failing test or repro before the
   fix for a bug.
4. **Tick with evidence.** Check a task only when its verification passes,
   and append `— evidence: <test path::name>`. A skipped test is not
   evidence.
5. **Amend in place.** If grounding in the code shows a proposal is wrong
   or incomplete, edit the change with a dated "Amended"/"Corrected" note
   and keep the original reasoning legible; never silently rewrite it.
6. **Validate.** `openspec validate <change> --strict` must pass before
   merge, along with `uv run pytest -q`.
7. **Merge.** A `merge: <summary>` commit, matching the existing history.
   Commit and push only when asked (hard rules above).
8. **Archive.** When every task is checked, run
   `openspec archive <change> --yes` in its own commit so the spec update
   is reviewable; archive older changes first when specs build on each
   other. Then update the snapshot in `docs/ROADMAP.md`.

Security rule that applies to every step: a UI, local tool, cached copy, or
chat transcript never grants authority; the gateway re-checks live
authorization (see `docs/AUTH_BOUNDARY.md`).

## Skills catalog
*How skills work here (moved from `CLAUDE.md` 2026-12-20):* a Skill is a
folder anchored by `SKILL.md`, loaded by **progressive disclosure** —
`name` and `description` are always resident in context; the full body
loads only when `description` matches the task; bundled
`scripts/`/`references/`/`assets/` load strictly on demand. The
`description` field is the entire routing mechanism, so it must say what
the skill does, when to use it, and when not to, with trigger keywords
first. A skill that fails to parse against the real schema silently does
not do what its author thinks it does.

- `provision-infra` — provision AWS infra (S3/CloudFront today) via CDK
  or Terraform. Trigger: user asks to deploy/host/provision on AWS.
  **`allowed-tools` schema bug noted above — fix before relying on
  automatic tool-filtering from this file.** *Possibly fixed, to
  re-verify 2026-12-20: `skills/provision-infra/SKILL.md` now writes
  `allowed-tools: >` (a folded string, which parses as space-delimited).
  Confirm with a real frontmatter parse before wiring any filtering, then
  drop this warning.*
- `security-review-checklist` — review a provisioning plan before
  execution. Trigger: any plan proposed by a provisioning sub-agent.
- `sdlc-diagram-compliance-check` — check a submitted spec against
  `spec/reference_architecture.md`. Trigger: "does this architecture
  comply?" Not currently wired to any agent.
