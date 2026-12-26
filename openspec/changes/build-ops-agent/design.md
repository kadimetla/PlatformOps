## Context
`docs/OPS_AGENT_DIRECTION.md` records the direction and what is built versus
designed. This change turns it into a buildable plan. The pieces it replaces:

- `harness/ops_agent.py`: `OpsAgent.handle` and `OpsAgent.answer` route and bind;
  `ProvisionSubAgent` wraps `prepare_provision_request` through
  `ROUTE_REGISTRY["provision"]`.
- `harness/core.py`: a thin facade, `PlatformOpsHarness`, used by
  `transports/http.py`.
- `workflows/intake/`: the prefix tier and one `select_intent` model call.
- `transports/http.py:82-99`: `_build_model` builds a `ChatLiteLLM` with the model
  and base URL taken from environment variables, and binds `select_intent`.

What must not regress: one pending question per conversation answerable once, an
answer that carries the interrupt id and comes from the starting actor, the
clarification round cap, a refused answer that does not consume the question,
and the tenant gate before start and before resume. Existing tests protect most
of these (`tests/harness/test_core.py`, `tests/harness/test_ops_agent.py`).

## Decisions

### One agent, one thread
A conversation has one thread: one draft, at most one pending question, one
active run. There is no binding to a flow and no capability selection. The
agent decides what to call, and everything it can call comes from the registry.

### The agent loop
A bounded loop: the model receives the conversation and the actor's tool list,
returns text or one or more tool calls, the harness runs the calls, appends
typed results, and repeats until the model returns text, a question is raised,
or a budget is reached.

Bounds are settings: steps per run, tokens per run, wall time per run, and
sub-agent budgets. A run that hits a cap stops with a clear message and leaves
the draft unchanged. Retries for a failed validation are bounded the same way.

*(Amended 2026-12-25 after review: "unchanged" needs a transaction boundary,
because a run can call several tools before a cap stops it.)* A run works on a
snapshot of the draft. Tools return candidate patches against the snapshot, and
the snapshot is written to the store, with its version check, only when the run
completes or ends by raising a question. A run stopped by a cap, a model error,
a refused call or a disconnect discards the snapshot, so nothing it did is
visible. Side effects outside the draft are limited to what a tool's authority
class permits; `read`, `advise` and `propose` have none. The code written
before this note records a provision turn even when a cap stopped the loop
(`harness/agent_mode.py`); task 2.9 fixes that.
*(Fixed 2026-12-25 for the cap and error cases: `AgentMode` records a turn only when
the loop was not stopped. The snapshot itself still waits on the store, task 2.1.)*

The model must support tool calling and structured output. The loop is driven
by an interface that tests replace with a scripted fake (the repo's existing
`FakeMessagesListChatModel` pattern), so no test needs credentials.

### Tools and sub-agents
A tool is a registry entry: name, description, typed input, typed output,
authority class, and an implementation. Authority class is one of `read`,
`advise` or `propose` (returns a candidate for validation). No class applies,
seals or executes; that stays behind the approval gate.

*(Amended 2026-12-25 after review: the fourth class, `request_approval`, is
removed. Creating a sealed plan is sealing, which no class may do, so the class
had no permitted operation and nothing used it. If a tool later needs to submit
a plan for review, that is a new class with its own definition and spec, added
with the tool that needs it. Task 1.6 removes it from the registry.)*

| Entry | Kind | Class |
|---|---|---|
| `provision` (a sub-agent) | Model-assisted: draft, form questions, preflight | `propose` |
| `reviewer` (a sub-agent) | Model-assisted, read-only, own context, skill per call | `advise` |
| `check_compliance` | Code over the draft | `read`, a gate at preflight |
| `lookup_access` | Code over the actor's own projections | `read` |
| `inquiry` | Open: sub-agent or the two read tools above | `read` |

A sub-agent exists only for a stated reason: different authority or tools,
independence from the main agent, a large or unrelated context, a different
model or cost, or reuse across flows. The reviewer qualifies by authority and
independence. Compliance and access lookups do not, so they are code.

The model sees only the tools the actor may use. The registry filters by the
actor's audience and grants before the list is shown, and the same check runs
again when a call is executed, because the list shown to a model is not a
permission.

### Authority stays in the gateway
A tool call is executed with the actor's session, not with the model's
claims. Each call re-checks the live session, the tenant policy
(`check_tenant_policy`) and the grants (`actor.execution_grants`, through the
existing scope resolution). The scope of a run comes from the resolved context,
never from words in the conversation. A tool result is data: text inside it
that asks the agent to approve or apply is shown as content and obeyed by
nothing.

A sub-agent receives only the authority the actor already has. The reviewer and
inquiry sub-agents get no mutating tool and no script execution.

### Conversation state
State moves out of the process into a `ConversationStateStore` behind a
`Protocol`, with an in-memory fake first. This is the design from
`build-capability-picker`, moved here:

```python
class ConversationStateStore(Protocol):
    def get(self, actor_id: str, conversation_id: str) -> ConversationState | None: ...
    def put(self, state: ConversationState, *, expected_version: int | None) -> None: ...
    def expire_idle(self, *, now: datetime) -> int: ...
```
*(Amended 2026-12-25: the store has two implementations behind this
`Protocol`: the in-memory fake for unit tests, and a PostgreSQL adapter that is the
real store in local development and production. The adapter follows the repo's
pattern (a numbered migration recorded in a `*_schema_migrations` table, one
transaction per write, a versioned write as `UPDATE ... WHERE version = ...`),
and the same contract tests run against both. SQLite is not used.)*

A state holds the draft, at most one pending question (interrupt id, kind,
round), status, a version and an expiry. A write compares the version, so a
stale writer loses. An answer consumes its interrupt in the same write that
records the next state, so a double submit advances once. State is keyed by
actor and conversation, so actor B cannot reach actor A's state.

| Status | Meaning |
|---|---|
| `idle` | No pending question |
| `running` | A run is in flight, held under a lease (below) |
| `waiting` | One pending question with an interrupt id |
| `done` | Finished |
| `expired` | A tombstone, below; holds no draft |

*(Amended 2026-12-25 after review.)* **Run ownership.** `running` records a run
id, the owner (a process or worker id) and a lease expiry, set in the same
versioned write that starts the run. The run renews the lease at each step,
and a run's step and time caps are shorter than the lease, so a live run cannot
lose it. A second start is refused while the lease is valid. After the lease
expires, a start may reclaim the conversation with a versioned write that
replaces the dead run id; the old run's later writes then fail the version
check. A crash therefore blocks the conversation for at most one lease.
Reclaiming discards the dead run's snapshot, so the stored draft is the last
committed one.

**Expiry.** Idle state past its time-to-live is replaced by a tombstone that
keeps only the actor, conversation, interrupt id (if any) and the expiry time,
for a bounded period, and no draft content. A message for an expired
conversation starts a new draft and says the old one expired. An answer to an
expired question is refused with the outcome `expired` and no state change.
Over HTTP that is a 4xx with `reason: expired`; over WebSocket it is a refusal
frame with `code: expired`. After the tombstone period the conversation is
unknown and the same answer is refused as `unknown_interrupt`, which reveals
nothing about whether it ever existed.

Invariants, checked by a model-based test over random sequences of start,
message, answer, double submit, expire and a second actor:
1. At most one run is `running` per conversation.
2. At most one pending question, answerable once.
3. An answer is accepted only when the state is `waiting` and the actor,
   conversation and interrupt id all match.
4. Before continuing from `waiting`, the live session, tenant policy and
   resolved context are re-checked; a scope stored with the question is never
   proof.
5. Actor B can never read or answer actor A's state.
6. Expired state holds no draft; it answers `expired` for its tombstone period, then nothing.
7. A write on a stale version is refused.
8. A run's lease is held by one owner; only after it expires can another run take the conversation, and the old run can no longer write.
9. A run that does not complete leaves the stored draft as it was.

### A typed message is a turn
While a question is pending, a typed message goes to the agent as a normal turn
and leaves the question pending and answerable. Form answers resume by interrupt
id. Only a repeated answer to the same question is refused. This reverses the
rule in `harness/ops_agent.py` that refuses any new message while a question is
pending.

### Fail closed
If the model returns no usable tool call, an unregistered tool name, malformed
arguments, or raises, the agent asks a clarifying question or declines with a
short reason. It never picks a default tool, and nothing mutates. This is the
agent's equivalent of today's `unsupported_reason` outcomes.

### Output contract
The agent's output uses the existing event contracts: AG-UI text events for
prose and A2UI surfaces for cards (form, findings, gate, plan). Findings carry
"advice, not authorization". `interaction/` and `transports/` are not changed
by this change except to drop the capability selection.
*(Amended 2026-12-25: the agent's own prose needed an event kind. `EventKind.AGENT_MESSAGE`
was added to `interaction/events.py`; it carries `{"text"}`, renders as the
transcript line and no card, and `/runs` takes an `agent_mode` setting. No other
event or surface changed.)*

### Transport
**Decision 2026-12-25: the browser chat talks to the gateway over a WebSocket
carrying AG-UI events.** The HTTP stream (`POST /runs` with server-sent events)
stays for the CLI, the terminal client and tests.

Why WebSocket: it is bidirectional, so a client can cancel, answer, or receive
a later push (an approval, a work-item change) without opening a new request,
and several runs can share one connection. Nothing else on this list is a
reason to leave SSE for the first slice; the push case is the main one.

AG-UI's standard bindings are HTTP with SSE (required for any HTTP
implementation) and HTTP with protobuf (optional, in a draft of version 1.1);
WebSocket is allowed only as a custom transport that preserves the event model
and the binding contract: ordered, complete delivery, the run input delivered
before any event, a signal that tells a clean close from truncation, and a
refusal path before the run starts. The JS `HttpAgent` documents only SSE, so
the browser needs its own `AbstractAgent` subclass whose `run(input)` returns an
observable of events. Whether assistant-ui's AG-UI runtime accepts a custom
agent is plausible from its docs but **unverified**; check it before committing
the frontend (`build-workflow-chat-ui` task 0.3).

Protocol shape, kept deliberately small:
- One WebSocket per browser tab, path `/ws`, text frames carrying JSON.
- A run starts with a client frame holding the AG-UI run input plus the
  conversation id. The server answers with one event per frame, in emission
  order, ending in `RUN_FINISHED` or `RUN_ERROR`. The connection stays open for
  the next run. A drop without a terminal event is truncation and is never
  reported as success.
- Invalid input, a failed check or a refused run gets a refusal frame with a
  status and reason and no `RUN_STARTED`.

Authentication keeps parity with `transports/browser_auth.py`, which today reads
the `platformops_session` cookie, the `Origin` header and the `x-csrf-proof`
header from a `Request`. Over WebSocket:
- The handshake is checked first: cookie and exact `Origin`, refused before the
  upgrade otherwise. This is the defense against cross-site WebSocket hijacking
  and is mandatory.
- A browser WebSocket cannot set custom headers, so the CSRF proof moves into the
  first client frame and is verified before any run.

*(Amended 2026-12-25 after review: framing and proof rules.)* Every frame is a
JSON object with a `type`. The client sends `{"type": "auth", "csrf": "<proof>"}`
first, then `{"type": "run", "input": <AG-UI run input>}` for each run. The
server sends `{"type": "event", "event": <AG-UI event>}` for every AG-UI event
and `{"type": "refusal", "status": <int>, "code": "<code>", "reason": "<text>"}`
for anything refused, so a client tells them apart by `type` and never has to
guess whether a frame is an AG-UI event. The proof is the one issued with the
session. It is checked with the existing `verify_csrf(session_id, subject,
proof)`, which binds it to that session and subject, and it is not single-use:
it stays valid for the session's life, as it does for HTTP mutations. It is
required once per connection, a `run` frame before a valid `auth` is refused
and closes the connection, and the proof is never logged or echoed. A new
connection, including a reconnect, sends `auth` again.
- The dependency must be generalized from `Request` to Starlette's
  `HTTPConnection`, which both `Request` and `WebSocket` extend; the checks
  themselves do not change.
- The session expires after a bounded lifetime (900 seconds by default in
  `compose-browser-gateway-app`). The server closes the connection with a
  re-authentication code at expiry, and the client logs in again.

Lifecycle: a disconnect cancels the in-flight run, because a run nobody can
see is unsafe to continue. The draft and any pending question stay in the state
store, and a reconnect re-presents the question from stored state. Lost events
are not replayed. One run per conversation is enforced on the server across
connections and tabs. Bounds: frame size, idle time with a ping, connections per
actor, and a run rate limit.

Costs and unknowns:
- The state store must be shared for more than one worker. The in-memory fake is
  per process, so multi-worker serving needs the PostgreSQL adapter (task 2.10).
- Proxies and load balancers must pass the upgrade and tolerate long idle
  connections; the deployment topology change should say so.
- Slow consumers need backpressure or a drop policy; not designed yet.
- `websockets` 15.0.1 is installed, and Starlette's test client can open a
  WebSocket, so the server can be tested without a browser.

Considered and not chosen for the browser: gRPC. A browser cannot call gRPC
natively; gRPC-Web needs a proxy and supports only unary and server streaming,
and AG-UI's draft transports page does not list gRPC. It stays a candidate for
the local tool talking to the org gateway, decided in `build-org-connector`.
The seam in both cases is the Python interfaces for the agent, tools and state
store, which take plain typed values.

### Migration
The router is replaced in steps, with tests passing at each:
1. Agent loop and registry with a scripted fake model; one `provision` tool that
   wraps today's `ProvisionSubAgent`.
2. State store and state machine; move `OpsAgent.pending` onto it.
3. Authority wrapper and the live re-check on every resume and every tool call.
4. Typed message as a turn.
5. The read tools, then the reviewer.
6. Retire the capability registry, `capabilityId`, the router and the intake
   tiers, once the existing tests pass through the agent.

### Testing
- Scripted fake model for the loop; golden conversations (a scripted chat and
  the expected draft and cards) and attack conversations (an instruction in user
  text or in a tool result, a request for another team's scope, a guest asking
  for a member tool) that must produce no mutation.
- A real-model trial of the golden conversations later. It needs credentials, so
  it is the owner's call, and routing accuracy is unmeasured until then.
- The existing intake labeled set and `workflows/intake/evaluate_catalog.py` can
  score the model's tool choices once a real model is available.

## Risks / Trade-offs
- [Risk] The model chooses every step, so a wrong choice costs a turn. ->
  Fail closed, bounded retries, and the labeled set to measure it.
- [Risk] Prompt injection through user text and tool results. -> Typed results
  treated as data, per-tool allow-lists, and gates that do not depend on the
  model. Not tested against a real model.
- [Risk] One agent holds many tools. -> Authority classes, no mutating class
  reachable by `advise` or `read` tools, and a second check at execution.
- [Risk] Cost and latency of several model calls per turn. -> Budgets and
  calling sub-agents only on demand. Unmeasured.
- [Risk] Two tabs race on one conversation. -> Versioned writes and one run per
  conversation enforced on the server. A race is not yet reproduced.
- [Risk] Cross-site WebSocket hijacking and a CSRF proof that cannot ride in a
  header. -> Exact `Origin` check on the handshake and the proof in the first
  frame, both before any run.
- [Risk] Reconnect or a second tab duplicates a run. -> One active run per
  conversation on the server, and a disconnect cancels the run.
- [Trade-off] A single thread means unrelated work needs a new conversation.
  That is simpler and safer than parallel threads.
- [Trade-off] Replacing the router loses its determinism for free-text routing.
  The agent's choices are bounded by the registry and the gateway, not by the
  model.

## Non-Goals
- Live execution, the browser shell, the review loop, a
  second provisioning profile, and adopting agentgateway or any egress gateway.
