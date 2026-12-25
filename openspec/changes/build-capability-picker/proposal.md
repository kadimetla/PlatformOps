## Why
Decision 2026-12-24: chat starts from an explicit choice of what to work on,
and then becomes a guided conversation for that flow. Until now intake guessed
the intent from free text (a prefix tier and one model call in
`workflows/intake/nodes.py`), and nothing in the app tells a person what the
tool can do. The semantic request matcher (`build-intake-request-catalog`) is
parked because a choice removes the guess.

No document specifies the choice itself. `build-guided-provision-conversation`
lists "the capability dropdown" as out of scope, so it has no entry point, and
`build-workflow-chat-ui` has no picker in its spec or mocks. Nothing says what
the list contains, who may see which item, how a selection reaches the server,
or where a conversation's state lives. Today the harness keeps one pending
clarification per request in an in-process dict (`self._pending_intake` in
`harness/core.py`) with no actor key, no expiry, and no live re-check on
resume, so it cannot carry a multi-turn conversation safely.

## What Changes
- Add a reviewed **capability catalog**: categories and capabilities with a
  stable ID, short display text (title and a one-line description), a status
  (`live`, `preview`, `planned`), an audience (`guest` or `member`) and the
  existing `Intent` each one leads to. It carries no route, scope, grant or
  approval outcome.
- Add a **viewer-specific projection** of that catalog. The server returns only
  what the viewer may see. A member-only capability is **absent** for a guest,
  not greyed out. A `planned` capability is listed but cannot be chosen.
- Add the **selection**: the client sends a `capabilityId` with a run, in the
  AG-UI `forwardedProps` where `scopeHint` already travels
  (`transports/http.py`). The server validates it against the viewer's list on
  every run. A valid selection sets the intent directly and skips
  classification; routing, the tenant gate and approval are unchanged.
- Keep **free text without a selection** on today's intake path.
- **Bind a conversation to one flow.** A conversation has one thread, one
  draft, one pending question and one active run. Questions that arise during
  the work, such as security, compliance and data protection, are **sub-flows
  owned by that flow** (`build-guided-provision-conversation`), not separate
  capabilities to switch to. Choosing a different flow offers a new
  conversation and leaves the current one unchanged.
- Add a **durable, versioned, actor-scoped, expiring** conversation state store
  with an in-memory fake, and **re-check live authorization on every resume**.
- Serve **every client from one list**: the web dropdown, the empty-state
  starters, the "what can you do?" answer and a TUI menu.

## Capabilities
### New Capabilities
- `capability-picker`: the catalog, the viewer projection, selection
  validation, conversation binding, durable state, and the single-list rule.

### Modified Capabilities
- None. Intake classification is unchanged and remains the fallback.

## Impact
- New code: a capability catalog file and strict loader, a projection function
  in the trusted boundary, a `capabilityId` check in the run path, and a
  conversation state store behind a `Protocol` with an in-memory fake (a
  Postgres adapter follows with the gateway app).
- `build-workflow-chat-ui` gains the picker in the composer and the new-chat
  offer (amended in place). `build-guided-provision-conversation` gets its entry
  point and owns the sub-flows.
- Closes a gap that exists today: the provision resume path reuses a stored
  scope hint and does not re-run the tenant policy check
  (`check_tenant_policy` has one call site, in `harness/core.py`).
- No change to authentication, approval, plan sealing or execution.
- Depends on: `build-chat-workflow-context` for the resolved context; the chat
  UI shell for the dropdown itself (the server side can be built and tested
  first); `build-chat-conversations` is a soft dependency for the durable
  conversation list.
- Out of scope: the guided conversation itself, the sub-flows, additional
  workflows behind `planned` items, a matcher or embeddings, per-organization
  catalogs, and localization of display text.

## Open questions
- How the client fetches the list: a read-only `GET /capabilities` (proposed in
  the mock) or a surface sent when a conversation opens.
- Whether the state store is a table of its own or part of
  `build-chat-conversations`.
- The expiry period for an idle conversation's pending question.
- The reviewed wording of each capability's description, and the first status
  of each item. The statuses in the mock are illustrative.
- Whether a guest may use any capability beyond "what can you do?".
- Whether a capability that only answers from the projection (such as "what can
  you do?") may be asked inside a bound conversation without starting a new one.
  The design says yes.

## Status: parked 2026-12-25
*The text above is kept as written; this section supersedes it.*
Direction change (`docs/OPS_AGENT_DIRECTION.md`): one LLM-driven ops agent owns
the conversation and calls sub-agents and tools, specified by `build-ops-agent`.
A reviewed capability catalog, a per-viewer projection and a picker are no
longer the entry point, so this change is **parked**, not archived.

What survives, and where it lives now:
- **Conversation state store, one run per conversation, answer-once, the live
  re-check on resume, and typed-message-is-a-turn** are `build-ops-agent`
  sections 2 and 3. Tasks 4.1 to 4.7 here are the source text for those.
- **The built code stays.** `harness/ops_agent.py` and `capabilityId` parsing
  in `transports/http.py` are on `main`; `build-ops-agent` section 7 retires
  them once the agent passes the existing tests. Tasks 3.2 and 3.3 remain
  ticked with their evidence because the code and tests exist.
- **The catalog, projection and shared list (sections 1, 2 and 5) are not
  built.** They return only if the open question "does the user need a
  dropdown for discoverability" is answered yes; the viewer-projection idea
  would then be reopened as a small change of its own.
