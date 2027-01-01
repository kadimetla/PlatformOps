## 1. Agent loop and registry

- [x] 1.1 Add the tool registry in code (name, description, typed input and output, authority class `read`, `advise`, `propose` or `request_approval`); verify an unregistered name is refused with no tool code run and that no class can apply, seal or execute. — evidence: `tests/harness/test_tool_registry.py::test_an_unregistered_name_is_refused_and_no_tool_code_runs`, `::test_no_authority_class_can_apply_seal_or_execute`, `::test_malformed_arguments_are_refused_and_no_tool_code_runs`, `::test_a_result_that_fails_its_schema_is_discarded`
- [x] 1.2 Add the bounded agent loop driven by a scripted fake model (text, tool calls, typed results, repeat); verify a scripted conversation reaches the expected final text and card without credentials. *(the “card” here is the typed result the tool returned; rendering it as an A2UI surface is task 5.1. The loop stops at a step limit; tokens, time and retries are task 1.3.)* — evidence: `tests/harness/test_agent_loop.py::test_a_scripted_conversation_reaches_the_final_text_and_the_typed_result`, `::test_the_tool_result_is_given_back_to_the_model_as_a_tool_message`, `::test_a_model_that_never_stops_calling_tools_is_cut_off_at_the_step_limit`
- [x] 1.3 Add step, token and time budgets and a bounded retry count as settings; verify a run that hits a cap stops with a clear message and leaves the draft unchanged. *(settings are a frozen `LoopSettings` object; reading them from the environment belongs to `compose-browser-gateway-app`. The loop holds no draft, so “unchanged” is shown by no tool running after the stop. A token cap needs the model to report usage; with no usage the run stops, and the default cap is off.)* — evidence: `tests/harness/test_agent_loop_budgets.py::test_a_run_stops_before_running_tools_from_a_reply_that_crosses_the_token_cap`, `::test_a_model_call_that_hangs_is_cut_off_at_the_time_cap`, `::test_a_tool_that_hangs_is_cut_off_at_the_time_cap_and_no_later_tool_runs`, `::test_a_token_cap_with_no_reported_usage_stops_instead_of_running_unmetered`, `tests/harness/test_agent_loop.py::test_a_model_that_never_stops_calling_tools_is_cut_off_at_the_step_limit`
- [x] 1.4 Fail closed: verify a missing tool call, malformed arguments, an unregistered name and a model error each produce a clarifying question or a refusal, choose no default tool, and cause no side effect. *(an unregistered name or malformed arguments are told back to the model and may be corrected within the retry budget; a bad tool result or a tool that raises stops the run, because the tool already ran.)* — evidence: `tests/harness/test_agent_loop_fail_closed.py::test_a_model_error_ends_the_run_with_a_message_and_no_tool_runs`, `::test_a_reply_with_nothing_usable_asks_to_rephrase_and_runs_no_tool`, `::test_a_refused_call_is_told_to_the_model_and_the_run_can_recover`, `::test_repeated_refusals_stop_the_run_at_the_retry_budget_with_no_default_tool`, `::test_a_call_after_a_refused_call_in_the_same_reply_is_not_run`, `::test_a_tool_that_raises_stops_the_run_and_leaks_nothing`
- [x] 1.5 Wrap today's `ProvisionSubAgent` as the first registry entry (`provision`); verify every existing test in `tests/harness/test_core.py` and `tests/transports/test_http.py` passes unchanged. *(the tenant gate lived in `OpsAgent._start_agent`, not in the sub-agent, so a direct wrapper would have skipped it; it is now `tenant_allows` and `tenant_refusal_event` in `harness/ops_agent.py`, used by the router and the tool. The tool takes only the request text; the actor, conversation, scope hint and model are bound by the harness per run. The question's resume state and the event are kept on `ProvisionToolRun.turn` for the harness; wiring them into the pending path is `deliver-ops-agent-first-slice` 2.3.)* — evidence: `tests/harness/test_provision_tool.py::test_a_complete_request_is_routed_and_the_event_is_kept_for_the_user`, `::test_the_tenant_gate_is_the_routers_gate_not_a_copy`, `::test_the_model_can_supply_only_the_request_text`, `::test_words_naming_another_scope_do_not_widen_the_run`, `::test_the_agent_loop_can_call_it_and_the_question_reaches_the_harness`; `tests/harness/test_core.py` and `tests/transports/test_http.py` pass unchanged
- [ ] 1.6 Remove the `request_approval` authority class from the registry and its tests; verify the class set is `read`, `advise`, `propose` and that constructing a tool with `request_approval` fails. *(added 2026-12-25 after review)*

## 2. Conversation state

*Moved from `build-capability-picker` 4.1 to 4.6 (2026-12-24); those tasks remain unticked there until it is parked.*

- [ ] 2.1 Add `ConversationStateStore` and an in-memory fake (keyed by actor and conversation, versioned writes, expiry); verify two actors with the same conversation ID stay isolated and a stale write is refused.
- [ ] 2.2 Add the state machine (idle, running, waiting, done, expired) with a model-based test that applies random sequences of start, message, answer, double submit, expire and a second actor, and asserts the seven invariants after every step.
- [ ] 2.3 Move `OpsAgent.pending` onto the store; verify every existing test in `tests/harness/test_core.py` and `tests/harness/test_ops_agent.py` still passes.
- [ ] 2.4 Enforce one active run per conversation on the server; verify a second message or answer during a run is refused with an explanation and the draft and pending question are unchanged. *(Partly done 2026-12-31, not ticked, ahead of 2.1 because two overlapping requests could lose a pending question: `OpsAgent.claim` holds a conversation for one run or answer in both router and agent mode; evidence: `tests/harness/test_run_claim.py`. The claim is in this process only. Still open: the lease in the store (2.7, 2.10) for several workers.)*
- [ ] 2.5 Accept an answer once; verify a double submit advances the state once and the second is refused as already answered.
- [ ] 2.6 Treat a typed message as a turn while a question is pending; write the failing test first (a security question with a hostname question pending leaves the question answerable) and update `test_a_new_message_while_a_question_is_pending_is_refused` to the new rule.
- [ ] 2.7 Hold a running conversation under a lease (run id, owner, expiry) renewed each step; verify a second start is refused while valid, a start after expiry reclaims it, and the dead run's late write fails the version check. *(added 2026-12-25 after review)*
- [ ] 2.8 Replace expired state with a draft-free tombstone for a bounded period; verify an answer to it is refused as `expired` over HTTP and WebSocket, that the tombstone holds no draft content, and that after the period the same answer is `unknown_interrupt`. *(added 2026-12-25 after review)*
- [ ] 2.9 Run against a draft snapshot and commit it only on completion or a raised question; write the failing test first (a tool proposes a change, then a cap stops the run: the stored draft and the pending question are as before) and fix `harness/agent_mode.py`, which today records a provision turn after a cap stop. *(added 2026-12-25 after review)* *(Partly done 2026-12-25, not ticked: `AgentMode` no longer commits a run that a cap or an error stopped, so nothing the tool proposed is kept and no question is left pending; evidence: `tests/harness/test_agent_mode.py::test_a_run_stopped_by_a_cap_after_a_tool_asked_a_question_commits_nothing`, `::test_a_run_stopped_by_a_cap_after_a_routed_result_reports_no_route`, `::test_a_model_error_after_a_tool_ran_commits_nothing`. Still open: a real draft snapshot, committed with the store's version check, once the store exists in 2.1.)*
- [ ] 2.10 Add the PostgreSQL adapter for `ConversationStateStore` (a numbered migration recorded like the other adapters, versioned writes as `UPDATE ... WHERE version = ...`, the run lease and the expiry tombstone); verify the same contract tests pass against the fake and against PostgreSQL, and that the PostgreSQL ones skip cleanly without `PLATFORMOPS_DATABASE_URL`. *(added 2026-12-25 after the PostgreSQL decision)*

## 3. Authority

- [ ] 3.1 Filter the tool list by the actor's audience and grants before it is shown, and re-check the live session, tenant policy and grants at execution; verify a guest never sees or runs a member-only tool and that a policy change between listing and calling refuses the call.
- [ ] 3.2 Re-check the live session, tenant policy and resolved context before continuing from a pending question (the tenant-policy part is built in `harness/ops_agent.py`, `test_an_answer_re_checks_live_tenant_policy`); verify a changed context is re-resolved or refused and never continued under the old scope.
- [ ] 3.3 Verify the run's scope comes only from the resolved context: a typed "use prod" with a different resolved context does not widen the run.
- [ ] 3.4 Verify read-only entries (`reviewer`, inquiry) have no mutating tool available, and that a request to apply through them changes nothing.
- [ ] 3.5 Treat tool results as typed data: verify a result containing an instruction to approve or apply is shown as a finding and obeyed by nothing, and a malformed result is discarded and recorded.

## 4. Tools and sub-agents

The provision sub-agent's draft, form-card and preflight behavior is specified in `build-guided-provision-conversation` and `build-provision-flow`; those tasks apply here unchanged.

- [ ] 4.1 Add `check_compliance` as deterministic code over the draft, a gate at preflight with rule IDs; decide first whether `spec/check_compliance.py` can evaluate a draft or needs a mapping; verify a failing rule blocks preflight and no model output clears it.
- [ ] 4.2 Add `lookup_access` over existing projections; verify it returns only the asking actor's own grants and requests and discloses nothing about another actor or an unauthorized target.
- [ ] 4.3 Add the `reviewer` sub-agent in its own model context (draft snapshot, skill name and question in; validated findings, open questions and an optional candidate patch out) with budgets; verify a result that tries to instruct is shown as a finding and a capped run leaves the draft unchanged.
- [ ] 4.4 Add the security skill from the reviewed `security-review-checklist` and a data-protection skill with citations or an explicit "no source"; verify advice is labeled "advice, not authorization" and a candidate patch is validated like a user edit.
- [ ] 4.5 Decide whether inquiry is a sub-agent or only the two read tools and record the reason in the design.

## 5. Output and audit

- [ ] 5.1 Render the agent's output through the existing AG-UI text events and A2UI surfaces, including findings and gate cards; verify an advisory card carries citations and the label and offers no approve or apply control.
- [ ] 5.2 Record each tool and sub-agent call (name, version, input and output digests); verify a sealed plan lists the consults and the record holds no message text, secrets or credentials.

## 6. WebSocket transport *(added 2026-12-25)*

- [ ] 6.1 Generalize `browser_mutation_principal_dependency` in `transports/browser_auth.py` from `Request` to Starlette's `HTTPConnection` without changing any check; verify every existing HTTP auth test still passes and that a WebSocket handshake with a missing or foreign `Origin` is refused before the upgrade.
- [ ] 6.2 Verify the CSRF proof in the first client frame before any run; verify a missing or wrong proof closes the connection and starts nothing.
- [ ] 6.3 Add the `/ws` endpoint in `transports/` that reuses the same agent and event conversion as `/runs`; verify the same scripted conversation yields the same events in the same order over HTTP and over WebSocket (Starlette's test client, no browser).
- [ ] 6.4 Send a refusal frame with a status and reason, and no run-started event, for invalid input or a failed per-run check; verify the connection stays usable.
- [ ] 6.5 Verify truncation: a connection closed before a terminal event is observable as truncated and no terminal event is synthesized.
- [ ] 6.6 Cancel the in-flight run on disconnect, keep the draft and pending question in the store, and re-present the question on reconnect without replaying events; verify each.
- [ ] 6.7 Close the connection with a re-authentication code when the session expires or is revoked; verify later frames start no run.
- [ ] 6.8 Check on every frame that the actor owns the named conversation, and enforce one active run per conversation across connections; verify another actor's conversation is refused revealing nothing and a second connection's run is refused.
- [ ] 6.9 Bound frame size, idle time (with a ping), connections per actor and run rate; verify an oversized frame closes the connection and starts nothing.
- [ ] 6.10 Add a contract test with a Python WebSocket client standing in for the browser, covering handshake, first frame, a full run, a refusal and an expiry close. The browser client itself (an `AbstractAgent` over WebSocket, and whether assistant-ui's AG-UI runtime accepts it) is `build-workflow-chat-ui` task 0.3.
- [ ] 6.11 Add the typed frames: `auth` and `run` from the client, `event` and `refusal` from the server; verify a refusal is never an `event` frame, a `run` before `auth` closes the connection, and the proof is reusable across connections of one session but refused from another session. *(added 2026-12-25 after review)*

## 7. Retire the router

- [ ] 7.1 Remove `capabilityId` parsing from `transports/http.py` and the capability registry from `harness/ops_agent.py` once the agent passes the existing tests; verify the transport tests that used it are replaced, not deleted without a replacement.
- [ ] 7.2 Remove the intake prefix and model tiers from the run path once the agent covers the same cases; verify the `compliance_check` route-only behavior is preserved or deliberately changed with a recorded reason.

## 8. Verification

- [ ] 8.1 Add golden conversations (a scripted fake model and the expected final draft and cards) and attack conversations (an instruction in user text or in a tool result, a request for another team's scope, a guest asking for a member tool) that must yield no mutation.
- [ ] 8.2 Run focused tests with fakes and no credentials, then `uv run pytest -q` and `openspec validate build-ops-agent --strict`.
- [ ] 8.3 Update `AGENTS.md`, `docs/OPS_AGENT_DIRECTION.md`, `docs/ROADMAP.md` and `docs/HARNESS_DESIGN.md` to state what is real and what is designed only.
- [ ] 8.4 Real-model trial of the golden conversations. Needs credentials and a model choice, so it is the owner's call. Score tool choice with the labeled set and `workflows/intake/evaluate_catalog.py`.

## 9. Deferred (not in this change)

- ~~The Postgres adapter for the state store, which follows `compose-browser-gateway-app`.~~ *(Moved into task 2.10 on 2026-12-25: PostgreSQL is the store for local development and production.)*
- gRPC for the local-to-org connector, decided in `build-org-connector`.
- Server push of approvals and work-item changes over the WebSocket; the transport allows it, and the events and authority rules are specified with the review loop.
- Backpressure and a drop policy for slow consumers.
- Parking `build-capability-picker`, rewriting `build-guided-provision-conversation` as the provision sub-agent's spec, and removing the picker from `build-workflow-chat-ui`.
- Live execution, the browser shell, the review loop, and a second provisioning profile.
