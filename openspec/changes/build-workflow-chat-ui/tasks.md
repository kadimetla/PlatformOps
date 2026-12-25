# Tasks

## 0. Prerequisites from the stack decision (amended 2026-12-20)

Added after the assistant-ui spike (`docs/WORKFLOW_CHAT_UI_STACK.md`); the
original sections below are unchanged.

- [x] 0.1 Emit `TEXT_MESSAGE_START/CONTENT/END` from `/runs` so every AG-UI client shows a line for each run — evidence: `tests/transports/test_http.py::test_run_streams_a_text_message_between_run_started_and_run_finished`, `tests/interaction/test_agui.py::test_run_result_text_for_routed_event_names_the_route`
- [ ] 0.2 Upgrade `@ag-ui/client` to `^1.0.3` and handle the new `cancelled` outcome at `frontend/src/lib/agui.ts:274`; verify `npm run build` and the existing frontend tests pass.
- [ ] 0.3 Add `@assistant-ui/react` and `@assistant-ui/react-ag-ui`, and bridge A2UI `CUSTOM` events through `agent.subscribe({onCustomEvent})`; verify one clarification surface renders in a message and its button resumes the run, with a test that needs no live server. *(amended 2026-12-25: the browser transport is a WebSocket, so the agent is a custom `AbstractAgent` whose `run(input)` returns an observable of events over `/ws` (`build-ops-agent` section 6), not `HttpAgent`. First verify that assistant-ui's AG-UI runtime accepts a custom agent; if it does not, record that and choose an adapter before building the shell.)*

## 1. Shell and navigation

- [ ] 1.1 Inspect current React/AG-UI/A2UI components and define typed view models.
- [ ] 1.2 Build responsive navigation rail, centered transcript, header, and persistent composer.
- [ ] 1.3 Add accessible loading, error, empty, and disconnected states.
- [ ] 1.4 *(added 2026-12-23)* Add distinct disconnected and session-expired states that keep the draft; verify the pending interrupt is re-read from the server after re-authentication.
- [ ] 1.5 *(added 2026-12-23)* Verify keyboard operation, focus return, announced status changes, tablet icon rail, and mobile drawer with a pinned composer.
- [ ] 1.6 *(added 2026-12-24; parked 2026-12-25: the picker is no longer the entry point, see `build-ops-agent`; do not build unless discoverability is later chosen)* Add the capability picker to the composer (grouped list, descriptions, statuses, planned items unselectable, free text still allowed) from the server projection in `build-capability-picker`; verify a guest list shows only returned items with no placeholders and that the picker is keyboard-operable with the current choice announced.

## 2. Conversations and contexts

- [ ] 2.1 Connect server-owned conversation list/create/rename/archive projections.
- [ ] 2.2 Render safe identity/organization/context header projections and context switching.
- [ ] 2.3 Preserve conversation and active context across workflow navigation.
- [ ] 2.4 *(added 2026-12-23)* Reopen a conversation and its pending clarification after a reload from server state; verify local storage is only a cache.

## 3. Typed workflow surfaces

- [ ] 3.1 Render validated status, form, selector, and review-card A2UI surfaces.
- [ ] 3.2 Implement guest/login return-to-conversation without exposing browser credentials.
- [ ] 3.3 Add workflow progress/context side panel and safe failure recovery.
- [ ] 3.4 *(added 2026-12-23)* Fail closed on unknown or malformed surfaces and unoffered actions, and render server text as plain text; verify with a hostile-markup fixture.
- [ ] 3.5 *(added 2026-12-23)* Render intake routed and suggest-band outcomes through existing surfaces and submit only offered choice IDs; verify no score or diagnostic appears. Depends on `build-intake-request-catalog` 3.4 and 3.5. *(amended 2026-12-24: that catalog is parked, so “suggest-band outcomes” means the existing clarification choices and the dependency no longer applies.)*
- [ ] 3.6 *(added 2026-12-23)* Allow one active run per conversation and one answer per interrupt; verify a double click submits once.
- [ ] 3.7 *(added 2026-12-24)* Keep a conversation on its first flow and offer a new conversation when a different flow is chosen; verify the current conversation and its pending question are unchanged and that a late click still answers the right question. *(amended 2026-12-25: read “a different flow is chosen” as the user choosing New conversation; the ops agent, not the user, routes work inside a conversation.)*
- [ ] 3.8 *(added 2026-12-24; “sub-flow” now means tool or sub-agent)* Render sub-flow results as cited advice (labeled "advice, not authorization") or as a gate result with rule IDs on the plan card; verify no sub-flow result renders as an approve or apply control.

## 4. Work and architecture review

- [ ] 4.1 Add Work navigation and server-projected queues for My requests,
  Needs my review, Needs my action, Architecture reviews, and Completed;
  delegate actions to workflow-owned handlers.
- [ ] 4.2 Render architecture-review findings, citations, and request-change actions as non-mutating surfaces.
- [ ] 4.3 *(added 2026-12-23)* Report a request-change only after the owning workflow confirms it. Blocked until that workflow's backend is defined.

## 5. Verification

- [ ] 5.1 Add component and browser-flow tests for guest, authenticated, context, form, and review states.
- [ ] 5.2 *(narrowed by 1.5, 3.4 and 5.4; kept for history)* Verify accessibility, responsive behavior, safe rendering, and AG-UI/A2UI event contracts.
- [ ] 5.3 Run frontend build, focused tests, and `openspec validate build-workflow-chat-ui --strict`.
- [ ] 5.4 *(added 2026-12-23)* Add one browser-flow test per scenario in `mockup/flows.html` that is buildable now (guest sign-in, clear route, suggest band, connection and session states, unknown surface, double submit), using a mock transport. *(amended 2026-12-24: the mock now has ten scenarios; add the pick-then-chat, consult-mid-provisioning and guest-picker flows, and read “suggest band” as the fallback clarification.)* *(amended 2026-12-25: skip the pick-then-chat and guest-picker flows, since the picker is parked; read them as “start a conversation and ask for work”.)*
