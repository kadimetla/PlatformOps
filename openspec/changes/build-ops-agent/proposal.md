## Why
Decision 2026-12-24 (`docs/OPS_AGENT_DIRECTION.md`): one LLM-driven ops agent
owns the conversation and calls sub-agents as tools. Until now the harness
routes a request to a separate flow, either by a selected capability or by one
intake model call, and binds the conversation to that flow. That shape cannot
answer a security, compliance or data-protection question in the middle of
provisioning, because the answer needs the draft the other flow cannot see.

What exists today (read from the code, not assumed):
- `harness/ops_agent.py` is a deterministic router. It picks a sub-agent from a
  code registry by `capabilityId` or by the intake classification, binds the
  conversation to it, and re-checks tenant policy before a resume. Its only
  sub-agent wraps the one-shot provision workflow.
- Conversation state is an in-process dict (`OpsAgent.pending`) with no expiry,
  no versioned writes, and no server-side guard against two concurrent runs.
- A typed message is refused while a question is pending, which would block a
  consult.
- There is no agent loop, no tool registry, and no reviewer, compliance tool or
  access lookup.

No OpenSpec change specifies the agent. `build-capability-picker` specified a
dropdown and routing that this direction replaces, and
`build-guided-provision-conversation` specified the provision conversation as a
separate flow.

## What Changes
- Add the **ops agent**: one LLM with a bounded tool loop that owns one thread,
  one draft and one active run per conversation.
- Add a **tool registry in code**: the model may name only registered tools that
  the actor may use. Sub-agents (provisioning, a read-only reviewer, optionally
  inquiry) and code tools (`check_compliance`, `lookup_access`) are entries in
  it.
- Keep **authority outside the model**: every tool call re-checks the live
  session, the tenant policy and the actor's grants in the gateway. A model
  output, a selection or a tool result never grants authority. Mutating actions
  stay behind the approval gate and are unreachable from the reviewer and
  inquiry sub-agents.
- Add a **durable, versioned, actor-scoped, expiring conversation state store**
  behind an interface with an in-memory fake, one active run per conversation
  enforced on the server, answers accepted once, and a live re-check before
  continuing from a question. These tasks move here from
  `build-capability-picker` (4.1 to 4.6).
- Make **a typed message a turn** even while a question is pending, so a consult
  leaves the question answerable. Only a repeated answer is refused.
- **Fail closed** when the model cannot pick a tool or errors: ask or decline,
  with no default tool and no side effect.
- **Record** each tool call and sub-agent call (name, version, input and output
  digests) without message text or credentials.
- Keep the **event contract**: results are the existing AG-UI text events and
  A2UI cards. Interfaces between the agent, its tools and the transport are
  Python `Protocol`s, so a transport can change without changing the agent.
- Add a **WebSocket transport** (decided 2026-12-25) for the browser chat,
  carrying AG-UI events with the same cookie, `Origin` and CSRF checks as the
  HTTP transport. The HTTP stream stays for the CLI, the terminal client and
  tests.
- Retire the deterministic router, the capability registry and the intake
  prefix and model tiers once the agent reaches parity on the existing tests.

## Capabilities
### New Capabilities
- `ops-agent`: the agent loop, the tool registry and its authority rules,
  conversation state, bounds, audit and fail-closed behavior.
- `ws-transport`: the WebSocket transport for the browser chat: handshake
  authentication, AG-UI delivery semantics, disconnect and expiry behavior, and
  bounds.

### Modified Capabilities
- None yet. The provision sub-agent's behavior stays specified in
  `build-guided-provision-conversation` and `build-provision-flow`; the
  follow-up amendments to those changes are listed under Impact.

## Impact
- New code under `harness/` (agent loop, registry, state store) with an
  in-memory fake; a Postgres adapter follows the gateway app. A WebSocket
  endpoint in `transports/` generalizes `transports/browser_auth.py` from
  `Request` to Starlette's `HTTPConnection`.
- `harness/ops_agent.py`'s router and `harness/core.py`'s facade are replaced in
  steps, keeping `tests/harness/test_core.py` and `tests/transports/test_http.py`
  passing until each piece is retired deliberately.
- Follow-up amendments, made 2026-12-25 on `docs/amend-for-ops-agent`:
  `build-capability-picker` parked after its state tasks moved here;
  `build-guided-provision-conversation` amended into the provision sub-agent's
  spec; the picker requirement removed and task 1.6 parked in
  `build-workflow-chat-ui`; `docs/ROADMAP.md` updated.
- No change to authentication, approval, plan sealing or execution.
- Depends on: `build-provision-flow` (built; post-seal revisions 3.5 and 3.6
  open); `compose-browser-gateway-app` for real browser login;
  `unify-resource-scope-model` before a browser user has an authorized target.
  Everything before those can be built and tested with scripted fakes.
- Out of scope: live cloud execution, the Postgres adapter, the browser shell,
  the review loop (`define-request-bundle-and-approval-receipt`), a second
  provisioning profile, and adopting an egress gateway
  (`docs/OPS_AGENT_DIRECTION.md`).

## Open questions
- Which model, and credentials for a real-model trial. Everything before the
  trial uses scripted fakes.
- Whether inquiry (access, request status) is a sub-agent or only tools.
- Whether the browser keeps a visible list or dropdown for discoverability, or
  relies on a "what can you do?" answer.
- The idle expiry period for a pending question.
- Whether the state store is a table of its own or part of
  `build-chat-conversations`.
- Resolved 2026-12-25: the browser uses WebSocket; gRPC is not used for the
  browser (see the design's "Transport" section). Still open: whether
  assistant-ui's AG-UI runtime accepts a custom `AbstractAgent`, and gRPC for
  the local tool, which `build-org-connector` decides.
