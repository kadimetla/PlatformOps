## Status
Created 2026-12-20. A planning and navigation document; **behavioral
requirements stay in each OpenSpec change** (`openspec/changes/*/`). Status
numbers are a snapshot from `openspec list` on 2026-12-20 and are refreshed
with the commands under "Refreshing this document". Supersedes
[IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) for delivery order and
status; that note keeps the vocabulary and security boundaries.

*Direction note 2026-12-24:* the delivery plan below predates a decision to
build one LLM-driven ops agent with sub-agents (see
[OPS_AGENT_DIRECTION.md](OPS_AGENT_DIRECTION.md)). `build-capability-picker` is parked (2026-12-25),
`build-guided-provision-conversation` is the provision sub-agent's spec, and the
picker is removed from `build-workflow-chat-ui`. `build-ops-agent` (proposed 2026-12-24) specifies the
agent. *(Corrected 2026-12-25: the picker is parked and the guided
conversation is rewritten; the order to build in is now "Delivery order".)*

*Delivery order 2026-12-25:* the stage plan under "Delivery order" below
replaces the milestone table as the order to build in. The milestone table and
diagram are kept, marked superseded, so the earlier reasoning stays legible.

## Real vs. designed
| Area | State on `main` |
|---|---|
| Identity, org onboarding, membership, Resource Scope, cloud provider service (fake adapters), intake, command router, AG-UI/A2UI transport, browser session | Built; 11 changes fully ticked, **not yet archived** |
| Provision preflight and sealed plans | Built (non-mutating); execution not built |
| Gateway serving a real login (factory, actor store, confirmation routes, email delivery) | Designed only: `compose-browser-gateway-app` 3/22 |
| Chat shell, conversations, context, Work, reviewer inbox | Designed only; 0 tasks done |
| Ops agent | Deterministic router built (`harness/ops_agent.py`); LLM supervisor, sub-agents, reviewer and the state store designed only |
| Request bundle, approval receipt, local store, org connector, deployment topology | Designed only (proposed 2026-12-20) |
| Intake request catalog, operations knowledge retrieval | Designed only |
| Live cloud execution | Not built, deliberately last |

Tests: `uv run pytest -q` -> 503 passed, 17 skipped (2026-12-24; 345 on 2026-12-20) (skips are database tests
without `PLATFORMOPS_DATABASE_URL`).

## Delivery order
*Added 2026-12-25. Supersedes the order implied by "Milestones (superseded)"
below; the dependency table, overlaps and captured fixes still apply.*

The order proves the two riskiest pieces first, the LLM-driven ops agent wired
into the gateway and a real login, and builds the new chat shell only after one
conversation works end to end in the existing web app. Each stage ends in a demo
that can be run or a test that can be shown. Stages 1 and 2 touch different files
and run in parallel, as do 4 and 5.

| Stage | What | Changes | Exit demo | Size |
|---|---|---|---|---|
| **0. Housekeeping** | Commit `build-ops-agent` 1.2. Fix the four over-long requirements in `build-agui-a2ui-transport`. Archive the 11 finished changes. Investigate one flaky test. | `build-ops-agent` 1.2; see "Baseline housekeeping" | `openspec/specs/` describes what exists | S |
| **1. Agent in tests** | Budgets and fail-closed in the loop. The `provision` tool. Agent mode behind an off-by-default setting. | `build-ops-agent` 1.3 to 1.5; `deliver-ops-agent-first-slice` S0, S1 | A scripted conversation through the gateway test client | M |
| **2. Gateway runs** *(parallel with 1)* | Settings, factory, `uvicorn --factory`, real magic-link login with the console mail adapter, the frontend confirmation page. | `compose-browser-gateway-app` 1.1 to 1.4, 2.1, 3.1, 3.2, 3b.1; `build-chat-workflow-context` 3.8 | Real sign-in and an authenticated `/runs` | L |
| **3. First slice** | The conversation in the existing web app, first with a scripted model, then with a real one. | `deliver-ops-agent-first-slice` S2 to S5 | Sign in, ask for a static website, answer a question, see "no authorized target" | M |
| **4. Agent core** | State store and state machine, typed message as a turn, live re-check on every call, then `check_compliance`, `lookup_access` and the reviewer. | `build-ops-agent` sections 2 to 5; `build-guided-provision-conversation` | A security question mid-provisioning leaves the open question answerable | L |
| **5. Real targets** *(parallel with 4)* | Unify the two scope models so a browser user can hold a grant. | `unify-resource-scope-model` | A preflight plan card for an authorized target | M |
| **6. Chat shell** | WebSocket transport, then the shell with conversations and context. | `build-ops-agent` section 6; `build-workflow-chat-ui`; `deliver-browser-chat-foundation`; `build-chat-conversations`; `build-context-and-settings`; `build-chat-workflow-context` (rest) | The shell mock's flows work in a browser | XL |
| **7. Review loop** | Request bundle and receipt, reviewer inbox, work items, post-seal corrections, administrator wizard. | `define-request-bundle-and-approval-receipt`; `build-reviewer-inbox`; `build-work-items`; `build-provision-flow` 3.5, 3.6; `build-onboarding-administrator-wizard`; `remediate-control-plane-review` 2.6 | A second person approves and the requester gets a receipt | XL |
| **8. Local to org** | Local store (PostgreSQL, not SQLite), org connector, deployment topology. The local-to-org transport (gRPC or not) is decided here. | `build-local-store`; `build-org-connector`; `define-org-deployment-topology` | A local tool submits and shows a verified receipt | L |
| **9. Breadth, then execution** | Operations knowledge retrieval. Live cloud execution comes last. | `build-operations-knowledge-retrieval`; execution has no change yet | Advice carries citations | L |

Parked, not scheduled: `build-capability-picker` and `build-intake-request-catalog`.

```mermaid
flowchart LR
    S0["0 Housekeeping"] --> S1["1 Agent in tests"]
    S0 --> S2["2 Gateway runs"]
    S1 --> S3["3 First slice"]
    S2 --> S3
    S3 --> S4["4 Agent core"]
    S3 --> S5["5 Real targets"]
    S4 --> S6["6 Chat shell"]
    S5 --> S7["7 Review loop"]
    S6 --> S7
    S7 --> S8["8 Local to org"]
    S8 --> S9["9 Breadth, execution"]
```

**Critical path:** stage 1 and 2, then 3, 4, 6, 7. Stage 5 must finish before
the review loop, because the request bundle names a scope. Execution is last
because nothing before it applies, seals or executes anything.

**Why this order.** The agent loop and the login are the least proven pieces and
are cheap to test now; the existing web app is enough to exercise one
conversation, so the new shell and the WebSocket transport wait until the agent
behaves; and the review loop needs both the agent and a real target.

**Decisions still open (the user's):**
- ~~Stage 2: may the first trial use an explicit in-memory local profile, or must
  it run on PostgreSQL from the start?~~ *(Decided 2026-12-25: PostgreSQL for
  local development and production; SQLite is not used. The in-memory stores
  are test doubles only. `build-local-store` is amended to PostgreSQL.)*
- Open from that decision: how a single-binary local tool gets a PostgreSQL
  (compose service, remote development database, or an embedded one, which is
  unverified).
- Stage 3: which real model, and who supplies credentials. No model setting is
  present in the development environment, so the real-model trial is manual.
- Stage 7: reconcile `build-reviewer-inbox` with `build-work-items` before work
  items start (see "Overlaps").

## Milestones (superseded 2026-12-25)
*Replaced as the build order by "Delivery order" above; kept as written so the
earlier reasoning stays legible. The milestone names are still used in the
snapshot table for history, with the stage added.*
Each milestone ends in a demo that can be run, not just a list of ticked
tasks. Work top to bottom; items inside a milestone can run in parallel
unless the dependency table says otherwise.

| # | Milestone | Changes | Exit demo |
|---|---|---|---|
| **M0** | Gateway runs | `compose-browser-gateway-app` (includes the key-provider interface) | Real magic-link login, cookie, and an authenticated `/runs` against PostgreSQL, started with `uvicorn --factory` |
| **M1** | Usable chat | `build-chat-workflow-context`, `deliver-browser-chat-foundation`, `build-chat-conversations`, `build-context-and-settings`, `build-capability-picker` *(parked)*, `build-workflow-chat-ui` | Sign in, pick what to work on, chat, switch context, resume a conversation, in the new shell ([stack decision](WORKFLOW_CHAT_UI_STACK.md)) |
| **M2** | Review loop | `define-request-bundle-and-approval-receipt`, `build-reviewer-inbox`, `build-work-items`, `build-provision-flow` (tail), `build-guided-provision-conversation` *(provision sub-agent)*, `build-onboarding-administrator-wizard`, `remediate-control-plane-review` (tail) | A request reaches a second person, who approves it; a signed receipt is verified before any executor would run |
| **M3** | Local to org | `build-local-store`, `build-org-connector`, `define-org-deployment-topology` | A local tool submits a bundle to the org gateway offline-first and shows a verified receipt |
| **M4** | Breadth | `build-intake-request-catalog` *(parked 2026-12-24; chat starts from a capability dropdown instead)*, `build-operations-knowledge-retrieval` | Advice carries citations; common-request routing without a model call is parked |

```mermaid
flowchart LR
    Base["Baseline: 11 complete changes"] --> M0["M0 Gateway runs"]
    M0 --> M1["M1 Usable chat"]
    M1 --> M2["M2 Review loop"]
    M0 --> M3["M3 Local to org"]
    M2 --> M3
    M1 --> M4["M4 Breadth"]
```

## Hard dependencies
Curated from the proposals and designs; prose mentions that are not real
dependencies are left out.

| Change | Needs first | Why |
|---|---|---|
| `build-chat-workflow-context` 3.6-3.8 | `compose-browser-gateway-app` 3.2 | Browser login bridge calls the confirmation routes |
| `build-chat-conversations`, `build-context-and-settings` | `build-chat-workflow-context` | Both build on its workflow-run and context metadata |
| `build-workflow-chat-ui` | M0; conversations and context for the full shell | Shell can start with those parts stubbed; Work navigation needs `build-work-items` |
| `build-capability-picker` | `build-chat-workflow-context`; the dropdown needs the `build-workflow-chat-ui` shell | Server list, selection and the conversation state store can be built and tested first |
| `build-guided-provision-conversation` | `build-capability-picker`; `build-provision-flow` 3.5 and 3.6 for post-seal corrections; `compose-browser-gateway-app` and `unify-resource-scope-model` before any browser user has a target | Entry point, revision flow, login and grants |
| `build-work-items` | `build-reviewer-inbox` | Work items generalize the inbox; see overlaps below |
| `define-request-bundle-and-approval-receipt` | `build-provision-flow` sealed plans (built) | Bundle wraps the sealed plan and its digests |
| `build-local-store` | Bundle schema from the bundle change | Stores bundles and the outbox |
| `build-org-connector` | `compose-browser-gateway-app`, bundle/receipt, `build-local-store` | New gateway routes, bundle types, and local outbox |
| `define-org-deployment-topology` | `compose-browser-gateway-app` | Production provider plugs into its interface |
| `build-intake-request-catalog` | `build-intake-workflow` (built) | Adds a tier to existing classification |

**Cycle and its resolution.** `compose-browser-gateway-app` (1.4) needs a
production key provider and `define-org-deployment-topology` (2.1-2.2) needs
compose's startup checks. Resolution: compose **owns the provider interface
and the development provider**; topology supplies only the production
implementation. Until then, production startup failing is expected.

## Overlaps and proposed owners
Proposed 2026-12-20; each needs the owning change's author to confirm.

| Overlap | Proposed owner and action |
|---|---|
| `remediate-control-plane-review` 2.6 vs. bundle/receipt change | Bundle/receipt owns the work; tick 2.6 with a dated note when its task 4.2 lands |
| `build-reviewer-inbox` vs. `build-work-items` | Build the inbox first; reconcile in `build-work-items`' design before its tasks start (its design says the inbox stays the source until reconciled) |
| `build-chat-conversations` vs. `local_conversations` in `build-local-store` | Org conversations stay server-owned; decide cache versus local-only before local-store task 2.1 |
| `build-workflow-chat-ui` vs. the library decision | Read tasks 1.1, 1.2, 3.1 against [WORKFLOW_CHAT_UI_STACK.md](WORKFLOW_CHAT_UI_STACK.md) |
| `deliver-browser-chat-foundation` vs. this roadmap | Its sequence should point here for order so two orders do not compete (not yet reconciled) |
| `build-chat-workflow-context` 3.6-3.8 vs. compose 3.2-3.3 | Compose owns the server endpoints; the context change owns the browser bridge |

## Captured fixes and gaps
Found 2026-12-20 while settling the scope naming
([RESOURCE_SCOPE_NAMESPACE.md](RESOURCE_SCOPE_NAMESPACE.md)). Not yet scheduled
unless noted.

| Item | Where | Action |
|---|---|---|
| Two scope models coexist: grants, ceiling, approvals and IdP mappings use the legacy `Scope(org, bu, project, workspace)` with `*` wildcards; provision uses the registered hierarchy | `gateway/auth/grants.py:21`, `gateway/policy/ceiling.py:40`, `gateway/approval.py:39`, `workflows/provision/schemas.py:14` | Proposed: `unify-resource-scope-model`; land before `define-request-bundle-and-approval-receipt` |
| `/runs` approval text prints `aiq:it/invoices/dev` (no team, says `workspace`) | `interaction/agui.py` `_message_for` | Fixed by `unify-resource-scope-model` task 3.1 |
| No environment class, so production is identified only by slug text | `gateway/resource_scope_registry.py:74` | Needs its own change; not proposed yet |
| No governed move for a team or project | registry and governance code | Needs its own change; not proposed yet |
| No display name separate from slug | registry models | Wait until a screen needs it |
| `/commands` stream has no text event, so slash commands render an empty bubble in the new shell | `transports/http.py` command stream | Add with the shell's command handling |
| `@ag-ui/client` 0.0.57 is incompatible with assistant-ui's adapter (needs ^1.0.3) | `frontend/package.json`, `frontend/src/lib/agui.ts:274` | `build-workflow-chat-ui` task 0.2 |
| `build-agui-a2ui-transport` fails `openspec validate --strict`: four requirements over 500 characters (same fault fixed in `compose-browser-gateway-app`) | `openspec/changes/build-agui-a2ui-transport/specs/` | Split them before archiving that change |
| `allowed-tools` frontmatter fix is unconfirmed | `skills/provision-infra/SKILL.md` | Parse the frontmatter and drop the warning in `AGENTS.md` |

## Baseline housekeeping
Eleven changes are fully ticked but not archived, so `openspec/specs/` holds
one capability and does not describe what exists. Archive them oldest first so
specs that modify earlier specs resolve:

`build-login-schemas`, `build-intake-workflow`, `build-intake-dispatcher`,
`build-agui-a2ui-transport`, `build-control-plane-command-router`,
`build-user-registration`, `build-browser-session-auth`, `build-org-onboarding`,
`build-organization-member-onboarding`, `build-cloud-provider-service`,
`build-resource-scope-bootstrap`.

Verify each change's evidence before archiving (a ticked task is not proof),
archive in a separate commit, and run `openspec validate --specs` after each.
Not started as of this document.

## Status snapshot (2026-12-20)
| Change | Tasks | Milestone |
|---|---|---|
| `build-login-schemas`, `build-intake-workflow`, `build-intake-dispatcher`, `build-agui-a2ui-transport`, `build-control-plane-command-router`, `build-user-registration`, `build-browser-session-auth`, `build-org-onboarding`, `build-organization-member-onboarding`, `build-cloud-provider-service`, `build-resource-scope-bootstrap` | all complete | Baseline (archive) |
| `compose-browser-gateway-app` | 12/22 | M0 → Stage 2 |
| `build-chat-workflow-context` | 6/16 | M1 → Stage 2 (3.8), then Stage 6 |
| `deliver-browser-chat-foundation` | 0/13 | M1 → Stage 6 |
| `build-chat-conversations` | 0/7 | M1 → Stage 6 |
| `build-context-and-settings` | 0/11 | M1 → Stage 6 |
| `build-ops-agent` | 5/45 | M1 (proposed 2026-12-24; WebSocket transport added 2026-12-25) → Stages 1, 4 and 6 |
| `deliver-ops-agent-first-slice` | 17/22 | M1 (proposed 2026-12-25; first end-to-end slice, steps S0 to S5) → Stages 1 to 3 |
| `build-local-first-ops-agent` | 1/16 | proposed 2026-12-29; the easy-adoption entry: a read-only terminal chat on the person's own cloud profile, no gateway; parallel to the gateway path, needs an owner decision on its open questions before any build |
| `build-user-cloud-credentials` | 0/16 | proposed 2026-12-29, **deferred 2026-12-30** (the agent now executes with its own cloud roles; see `docs/OPS_AGENT_USER_JOURNEY.md`); kept as an alternative, not on the critical path; needs an owner decision on the open questions in its design before any build |
| `build-ops-agent-context` | 6/29 | proposed 2026-12-31; scoped, selective memory (conversation context, facts, an audit log) and reviewed skill loading for the ops agent; none of it grants authority; builds on `build-ops-agent` 2.x conversation state and shares the loop `history` argument with `build-local-first-ops-agent`; needs an owner decision on its open questions before any build |
| `build-capability-picker` | 2/20 | parked 2026-12-25 |
| `build-workflow-chat-ui` | 1/28 | M1 → Stage 6 |
| `define-request-bundle-and-approval-receipt` | 0/13 | M2 → Stage 7 |
| `build-reviewer-inbox` | 0/7 | M2 → Stage 7 |
| `build-work-items` | 0/11 | M2 → Stage 7 |
| `build-provision-flow` | 11/13 (3.5, 3.6 open) | M2 tail → Stage 7 (3.5, 3.6) |
| `build-guided-provision-conversation` | 0/34 | M2 → Stage 4 (provision sub-agent); Stage 7 for post-seal corrections |
| `build-onboarding-administrator-wizard` | 3/7 | M2 → Stage 7 |
| `remediate-control-plane-review` | 16/17 (2.6 open) | M2 tail → Stage 7 (2.6) |
| `unify-resource-scope-model` | 0/9 | M2 (before the bundle change) → Stage 5 |
| `build-local-store` | 0/11 | M3 → Stage 8 |
| `build-org-connector` | 0/12 | M3 → Stage 8 |
| `define-org-deployment-topology` | 0/10 | M3 → Stage 8 |
| `build-intake-request-catalog` | 4/24 (parked 2026-12-24) | M4 (parked) |
| `build-operations-knowledge-retrieval` | 0/11 | M4 → Stage 9 |

## Refreshing this document
```sh
openspec list                 # task counts per change
openspec list --json          # same, for scripting
openspec validate <change> --strict
uv run pytest -q              # test snapshot
```
Update the snapshot and the stage each change belongs to whenever a change
merges, is archived, or a new one is added.

## How this relates to the existing docs
Replaces [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md)'s delivery view
and review sequence (stale since 2026-09-27); keeps its vocabulary and
boundary tables. The process every change follows is in
[`AGENTS.md`](../AGENTS.md) under "OpenSpec delivery loop". Library choices
for the UI are in [WORKFLOW_CHAT_UI_STACK.md](WORKFLOW_CHAT_UI_STACK.md); the
local/org split is described by the proposals under `openspec/changes/`
(`define-request-bundle-and-approval-receipt`, `build-local-store`,
`build-org-connector`, `define-org-deployment-topology`). Indexed from
[HARNESS_DESIGN.md](HARNESS_DESIGN.md).
