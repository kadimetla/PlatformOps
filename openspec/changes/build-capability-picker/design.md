## Context
Chat has no way to say what the tool can do, and intake guesses a request's
intent from text: a prefix tier, then one model call
(`workflows/intake/nodes.py`). The decision of 2026-12-24 replaces the guess
with a choice. A person picks what to work on, and the conversation for that
flow (`build-guided-provision-conversation` for provisioning) does the rest.
This change defines the choice and the state a conversation needs.

Facts from the code, read before writing this:
- The run input is AG-UI `RunAgentInput`, whose fields include `state`,
  `forwarded_props`, `messages` and `resume`. The transport already reads
  `scopeHint` and `scope` from `forwarded_props` (`transports/http.py`,
  `_extract_scope_hint`), so `capabilityId` follows that precedent.
- The harness keeps pending clarifications in
  `self._pending_intake: dict[str, _PendingClarification]`, keyed by request
  ID, which the HTTP transport takes from the client's `thread_id`. The entry
  has no actor key, no expiry and no eviction, and a new clarification
  overwrites the old one. A resume appends the answer to the raw text and
  re-runs the workflow (`harness/core.py`).
- The provision resume path reuses the scope hint stored when the question was
  asked, and `check_tenant_policy` has a single call site, on fresh
  classification. So a resumed answer is never re-checked against live policy.
  This was read from the code, not exercised.
- The existing tests protect behaviors to keep: separate requests stay
  independent, a wrong interrupt ID does not consume the pending entry, and a
  different actor is refused (`tests/harness/test_core.py`).
- The strict loader in `workflows/intake/request_catalog.py` (allow-listed
  fields, authority-key rejection, audience) is a pattern to reuse. The parked
  matcher is not imported.

## Decisions

### What the list is
One reviewed file with two levels, so the chat has headings and short text:

```yaml
categories:
  - id: provision
    title: Provision infrastructure
    summary: Create cloud resources. Every change is reviewed before anything is built.
capabilities:
  - id: provision.static-site
    category: provision
    title: Request a static website
    description: Host a site on S3 and a CDN. Not for servers or databases.
    status: preview            # live | preview | planned
    audience: member           # guest | member
    intent: provision          # a current Intent
```
The text is for people to read and carries no authority. The strict loader
rejects any other field, including route, scope, grant, principal and approval
names. The route, the profile and the flow come from code, keyed by the
capability ID, never from the file.

`status` is the honest part. `preview` means the flow runs but cannot yet change
anything (provision is a non-mutating preflight today). `planned` is listed so
people can see what is coming, and cannot be chosen. A status changes only
after a check against what is actually built.

### The projection
`projection(viewer) -> list` is a trusted function. A guest receives guest
entries only. A member receives guest and member entries. A member-only entry
is **absent** for a guest, because a greyed-out item would tell a guest that it
exists. The same function backs every client, so the web dropdown, the
empty-state starters, the "what can you do?" answer and the TUI menu cannot
drift apart. "What can you do?" is itself a `live` capability that answers from
this list.

How the client fetches it is open: a read-only `GET /capabilities` with the
cookie session (like the Work projections), or a surface sent when a
conversation opens. The mock labels the first as proposed.

### The selection
The client sends `forwardedProps.capabilityId` with a run. The server:
1. looks the ID up in the **viewer's** projection, not the whole catalog;
2. rejects an unknown, hidden or `planned` ID with no workflow effect;
3. sets the intent directly and skips classification;
4. runs the existing route resolution, tenant gate and approval unchanged.

A selection is a choice, not authority. The same checks that apply to a typed
`provision:` command apply to a selected one. The ID is recorded with the run,
and the user's text is not (see "Audit").

### Fallback
A message with no `capabilityId` goes through today's intake. The picker never
removes free text. The UI can nudge toward the picker, and the existing
clarification offers the three intents as choices.

### One conversation, one flow, sub-flows inside
*Revised 2026-12-24 (same day, before any code). The first draft kept a
separate thread per capability and paused one when the user switched. That was
dropped.* In real ops work the questions that interrupt a provisioning request
are about the request itself: is this secure, does it meet compliance, can it
hold personal data. Answering them needs the draft, and the answer can change
the draft. A separate capability thread cannot see the draft, and splitting
the work across threads loses the context the answer depends on.

So a conversation is bound to one flow and has one thread: one draft, at most
one pending question, one active run. Cross-cutting concerns are **sub-flows
owned by the flow**, called with a snapshot of the draft. They are specified
with provisioning in `build-guided-provision-conversation`, not here, because
each flow decides which sub-flows it has.

What the picker adds is the choice of flow. Selecting a different **flow**
capability inside a bound conversation offers "start a new conversation" and
changes nothing in the current one. A capability that only answers from the
projection (such as "what can you do?") is answered in place and does not bind
or rebind the conversation. Independent work means a new conversation, which is
the simple rule.

### The state store
Conversation state moves out of the in-process dict into one store behind a
`Protocol`, with an in-memory fake first, the same pattern as
`BrowserSessionRepository` and its Postgres adapter. The Postgres adapter
follows with the gateway app.

```python
class ConversationStateStore(Protocol):
    def get(self, actor_id: str, conversation_id: str) -> ConversationState | None: ...
    def put(self, state: ConversationState, *, expected_version: int | None) -> None: ...
    def expire_idle(self, *, now: datetime) -> int: ...
```
A state holds the flow ID, the capability ID, the status, the draft, at most one
pending question (interrupt ID, kind, round), a version and an expiry. Writes
compare the version, so a stale writer loses cleanly. An answer consumes its
interrupt in the same write that records the next state, so a double click
advances once. State is keyed by actor and conversation, so actor B can never
reach actor A's state.

| Status | Meaning |
|---|---|
| `idle` | No pending question |
| `running` | A run is in flight |
| `waiting` | One pending question with an interrupt ID |
| `done`, `expired` | Finished, or timed out and the user was told |

Invariants, to be checked by a model-based test:
1. At most one run is `running` per conversation.
2. At most one pending question, answerable once.
3. An answer is accepted only if the state is `waiting` and the actor,
   conversation and interrupt ID all match.
4. Before continuing from `waiting`, the live session, tenant policy and
   resolved context are re-checked, and a stored scope hint is never proof.
5. Actor B can never read or answer actor A's state.
6. Expired state is gone, and the user is told.
7. A write on a stale version is refused.

### One active run
The server enforces one active run per conversation. A second message or answer
while a run is active is refused with an explanation, and the draft and pending
question are unchanged. The client guard in `frontend/src/lib/agui.ts` stays,
but it is not the control.

### Context
The resolved control-plane context (`org:bu:team/project/env`, display form) is
set in the header and is independent of the picker. Choosing a flow does not
change it. A context that differs from the one a question was asked under is
re-resolved or refused on resume, never continued under the old scope.

### Audit
Each run records the capability ID. It does not record the message text or any
credential.

### What this replaces
The parked intake matcher was the way to find the capability from text. The
picker moves that decision to the person. The labeled request set and the
evaluation script remain available to score the fallback path.

## Risks / Trade-offs
- [Risk] A client sends a hidden or tampered ID. -> The server validates against
  the viewer's projection on every run.
- [Risk] The list leaks the existence of member-only capabilities. -> They are
  absent for a guest, not disabled, and counts are not returned.
- [Risk] A status claims more than is built. -> A status changes only with a
  check against the code and its tests.
- [Risk] A resumed answer runs under stale authority. -> Live re-check on every
  resume; a stored scope hint is never proof.
- [Risk] Two tabs race on one conversation. -> Versioned writes and one run per
  conversation, enforced on the server. A race is not yet reproduced.
- [Risk] Pending state is lost on restart. -> The store is durable once the
  Postgres adapter exists; the in-memory fake is for tests only.
- [Trade-off] The picker is less fluid than free text. -> Free text still works.
- [Trade-off] It scales to dozens of items, not hundreds.
- [Trade-off] Independent work needs a new conversation. That is simpler and
  safer than parallel threads, and parallel threads can be added later behind the
  same store.

## Migration Plan
1. Catalog file and strict loader, tested without a server.
2. The viewer projection and its guest and member tests.
3. `capabilityId` parsing and validation in the run path, with free text
   unchanged.
4. The state store with its in-memory fake, the state machine and a model-based
   test; move `_pending_intake` onto it with the existing harness tests
   unchanged.
5. The live re-check on resume and the server-side one-run rule.
6. The projection route and the "what can you do?" capability.
7. The web dropdown and new-conversation offer (in `build-workflow-chat-ui`) and
   the TUI menu.

## Non-Goals
- The guided conversation, the sub-flows, additional workflows, a matcher,
  embeddings, per-organization catalogs, parallel capability threads, or
  localization.
