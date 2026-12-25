## 1. Catalog

- [ ] 1.1 Add the capability catalog schema and strict loader (stable ID, display text, status, audience, current `Intent`; reject route, scope, grant, principal and approval fields); verify each rejection case fails startup and names the entry.
- [ ] 1.2 Add the initial catalog file (static website as `preview`, "What can you do?" as `live`, the rest `planned`); verify every entry loads and each status matches what is actually built.

## 2. Projection

- [ ] 2.1 Add the viewer projection; verify a guest never receives a member-only entry, title, count or hint, and a member receives both audiences.
- [ ] 2.2 Verify a `planned` entry is listed with its status and is refused as a selection.
- [ ] 2.3 Expose the projection to clients (a read-only route or a surface, as decided); verify an unauthenticated or expired viewer gets the guest list.

## 3. Selection

- [ ] 3.1 Parse `capabilityId` from `forwardedProps` beside `scopeHint`; verify an unknown, hidden or planned ID is rejected with no workflow effect. *(partial 2026-12-24: unknown and malformed IDs are rejected in tests/harness/test_ops_agent.py::test_unknown_capability_is_rejected_before_any_model_call and tests/transports/test_http.py::test_unknown_or_malformed_capability_id_returns_400; hidden and planned are not covered because no catalog or projection exists yet, so a registered ID is accepted for any signed-in actor)*
- [x] 3.2 Set the intent directly from a valid selection and skip classification; verify route resolution, the tenant gate and approval still run unchanged. — evidence: tests/harness/test_ops_agent.py::test_explicit_capability_reaches_the_sub_agent_without_classifying, tests/harness/test_ops_agent.py::test_a_selected_capability_still_passes_the_tenant_gate
- [x] 3.3 Verify a message with no `capabilityId` takes today's intake path, with the existing intake tests unchanged. — evidence: tests/harness/test_core.py (all existing intake and resume tests, unchanged) and tests/transports/test_http.py
- [ ] 3.4 Record the capability ID with each run; verify the record holds no message text or credential.

## 4. Conversation state

- [ ] 4.1 Add `ConversationStateStore` and an in-memory fake (keyed by actor and conversation, versioned writes, expiry); verify two actors with the same conversation ID stay isolated and a stale write is refused.
- [ ] 4.2 Add the state machine (idle, running, waiting, done, expired) with a model-based test that applies random sequences of start, answer, double submit, expire and a second actor, and asserts the invariants after every step.
- [ ] 4.3 Move `_pending_intake` onto the store; verify every existing test in `tests/harness/test_core.py` passes unchanged.
- [ ] 4.4 Re-check the live session, tenant policy and resolved context before continuing from a pending question; add a failing test first that shows the current resume path skips the tenant check, then fix it. *(partial 2026-12-24: the tenant-policy re-check on resume is proven by tests/harness/test_ops_agent.py::test_an_answer_re_checks_live_tenant_policy, which failed before the fix; re-resolving a changed control-plane context is not separately tested)*
- [ ] 4.5 Enforce one active run per conversation on the server; verify a second message or answer during a run is refused with an explanation and the draft and pending question are unchanged.
- [ ] 4.6 Accept an answer once; verify a double submit advances the state once and the second is refused as already answered.
- [ ] 4.7 Bind a conversation to the first flow chosen; verify selecting a different flow capability offers a new conversation and leaves the current one unchanged, and that an answer-only capability is answered in place without binding. *(partial 2026-12-24: a conversation binds to its first sub-agent and refuses another capability with a message to start a new conversation (tests/harness/test_ops_agent.py::test_a_conversation_bound_to_one_flow_refuses_another_capability); the new-conversation offer and the answer-only capability are not built)*

## 5. Shared list

- [ ] 5.1 Add the "What can you do?" capability, answered from the projection; verify its answer matches the list shown to the same viewer.
- [ ] 5.2 Add a TUI menu from the same projection; verify the web and TUI receive identical entries, order and status.

## 6. Verification

- [ ] 6.1 Run focused tests with fakes and no credentials, then `uv run pytest -q` and `openspec validate build-capability-picker --strict`.
- [ ] 6.2 Add a dated note to `docs/` and an entry in `docs/HARNESS_DESIGN.md`; state what is real and what is designed only.

## 7. Deferred (not in this change)

- The dropdown component and the new-conversation offer, which live in `build-workflow-chat-ui` tasks 1.6 and 3.7.
- The guided conversation and its sub-flows (`build-guided-provision-conversation`), more workflows behind `planned` items, per-organization catalogs, and localization.
- The Postgres adapter for the state store, which follows `compose-browser-gateway-app`.
- Parallel capability threads in one conversation, if a real need appears.

## 8. Disposition *(added 2026-12-25: parked)*
Nothing below is built unless noted; no task here is ticked beyond 3.2 and 3.3.
- Sections 1, 2 and 5 (catalog, projection, shared list): not built, parked.
- Task 3.1 (`capabilityId` parsing): partial and kept until `build-ops-agent`
  7.1 removes it.
- Tasks 3.2 and 3.3: done; evidence stays.
- Tasks 4.1 to 4.7 (state store, state machine, one run, live re-check,
  answer-once, expiry, bind to first flow): moved to `build-ops-agent`
  sections 2 and 3, where they are not tied to a capability.
- Section 6 (verification): superseded by `build-ops-agent` section 8.
