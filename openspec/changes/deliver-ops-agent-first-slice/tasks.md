## 1. S0: make the loop safe to expose

- [x] 1.1 Add step, token and time budgets and a bounded retry count as settings (`build-ops-agent` 1.3); verify a run that hits a cap stops with a clear message and leaves state unchanged. — evidence: `tests/harness/test_agent_loop_budgets.py::test_every_stop_reason_gives_a_short_user_message_that_leaks_nothing`, `tests/harness/test_agent_mode.py::test_a_run_stopped_by_a_cap_after_a_tool_asked_a_question_commits_nothing`
- [x] 1.2 Fail closed (`build-ops-agent` 1.4); verify a missing tool call, malformed arguments, an unregistered name and a model error each produce a message or question, no default tool and no side effect, and never an unhandled exception. — evidence: `tests/harness/test_agent_loop_fail_closed.py::test_a_model_error_ends_the_run_with_a_message_and_no_tool_runs`, `::test_a_reply_with_nothing_usable_asks_to_rephrase_and_runs_no_tool`, `::test_a_refused_call_is_told_to_the_model_and_the_run_can_recover`, `::test_repeated_refusals_stop_the_run_at_the_retry_budget_with_no_default_tool`, `tests/harness/test_agent_mode.py::test_a_model_error_is_a_message_not_an_exception`

## 2. S1: the `provision` tool and agent mode

- [x] 2.1 Add the `provision` registry entry wrapping `ProvisionSubAgent` (`build-ops-agent` 1.5); verify the existing `tests/harness/test_core.py` and `tests/transports/test_http.py` pass unchanged. — evidence: `tests/harness/test_provision_tool.py::test_a_complete_request_is_routed_and_the_event_is_kept_for_the_user`; `tests/harness/test_core.py` and `tests/transports/test_http.py` are unchanged since the loop landed (`git log 982e0cc..HEAD` on both is empty) and pass
- [x] 2.2 Add the agent-mode setting, off by default, and the harness path that runs `AgentLoop` with the registry when on; verify the default configuration is unchanged and the mode is stated at startup. *(the setting is `agent_mode` on `PlatformOpsHarness` and `create_app`; reading it from the environment belongs to the gateway settings in S2. The agent's own prose needed a new event kind, `AGENT_MESSAGE`, with no card. The loop sees one message: there is no memory across messages yet, only the pending question.)* — evidence: `tests/harness/test_agent_mode.py::test_the_default_is_the_router_and_agent_mode_is_explicit`, `::test_a_message_that_needs_no_tool_gets_the_agents_own_text_and_nothing_pends`, `tests/transports/test_http_agent_mode.py::test_the_mode_is_stated_when_the_app_is_built`, `::test_a_client_selected_capability_does_not_bring_back_the_router`; the 503 existing tests pass unchanged
- [x] 2.3 Connect a question from `provision` to the existing pending-question path; verify the form card renders and the answer resumes the same request once. — evidence: `tests/transports/test_http_agent_mode.py::test_a_question_is_asked_over_runs_and_the_answer_resumes_the_same_request`, `tests/harness/test_agent_mode.py::test_the_same_answer_twice_is_refused_the_second_time`
- [x] 2.4 Verify scope comes from the resolved context: a scripted model that passes a scope the actor does not hold widens nothing. *(the tool refuses a call that carries a scope, as invalid arguments, and the model can correct it; the spec scenario said "ignores" and is amended to match)* — evidence: `tests/harness/test_agent_scope.py::test_a_scope_the_model_passes_is_refused_and_the_resolved_scope_is_used`, `::test_words_naming_another_scope_do_not_widen_the_agent_run`, `::test_an_actor_with_no_grant_gets_no_target_and_no_plan_or_approval`, `::test_a_grant_for_one_workspace_does_not_open_another`
- [x] 2.5 Add a scripted conversation through `create_app`'s test client: request, question, answer, outcome; verify the events are recorded as a fixture. *(the fixture is `tests/transports/fixtures/agent_provision_conversation.json`, with ids and times normalized; re-record with `uv run python -m tests.transports.test_agent_conversation_fixture`)* — evidence: `tests/transports/test_agent_conversation_fixture.py::test_the_scripted_conversation_replays_to_the_recorded_events`, `::test_the_recorded_run_asks_one_question_then_routes_once`, `::test_the_recorded_question_card_is_the_interrupt`, `::test_the_fixture_holds_no_real_ids_times_or_credentials`

## 3. S2: serve the gateway

- [x] 3.1 Add frozen gateway settings and the app factory with a `uvicorn --factory` entry point (`compose-browser-gateway-app` 1.1 and 1.2); verify `/info` answers from a started process and an unconfigured command returns 404. *(settings are `gateway/settings.py`, the factory and `migrate` are `transports/gateway_app.py`; a real `uvicorn --factory` process against the compose PostgreSQL answered `/info` 200, `/commands` 404 and `/runs` without a session 401, with agent mode on, 2026-12-25. Not wired yet, so the served app has no sign-in: the PostgreSQL actor store, the issuer and the confirmation endpoints are step S3, and until then every authenticated `/runs` is refused.)* — evidence: `tests/transports/test_gateway_app.py::test_a_configured_app_answers_info_from_the_factory`, `::test_an_unconfigured_command_is_absent_not_stubbed`, `::test_runs_without_a_session_is_refused`, `::test_importing_the_module_opens_no_connection_and_builds_no_model`, `tests/gateway/test_settings.py::test_a_complete_local_environment_parses_with_safe_defaults`
- [x] 3.2 Record that the served app uses PostgreSQL in local development and production (decided 2026-12-25, replacing "decide whether an in-memory local profile is allowed"); verify the app refuses to start without `PLATFORMOPS_DATABASE_URL`, names the database host and name but never the password at startup, and that in-memory stores are used only by tests. *(the startup line was invisible under uvicorn, which configures only its own loggers; a real run showed it, and the factory now adds a handler only when none is configured)* — evidence: `tests/transports/test_gateway_app.py::test_missing_settings_stop_startup_before_any_connection`, `::test_the_startup_line_names_the_database_and_environment_but_never_the_password`, `::test_the_startup_line_reaches_stderr_when_nothing_configured_logging`, `::test_the_served_app_uses_no_in_memory_store`, `tests/gateway/test_settings.py::test_the_database_label_names_host_port_and_name_but_never_the_password_or_user`

## 4. S3: real sign-in

- [ ] 4.1 Add the verification-link construction boundary and the confirmation endpoints (`compose-browser-gateway-app` 3.1 and 3.2).
- [ ] 4.2 Add the console mail adapter for development (`compose-browser-gateway-app` 3b.1); verify it prints the link, never the token in a log line other than the link, and refuses production.
- [ ] 4.3 Add the frontend confirmation page that reads the fragment, removes it with `history.replaceState` before any request, posts to the two same-origin routes, and calls `setCsrfProof` (`build-chat-workflow-context` 3.8); verify with a test that needs no live server.
- [ ] 4.4 Verify no route that issues a session without confirmation exists, by a test that lists the app's routes.
- [ ] 4.5 Verify the full flow with fakes: confirm, cookie and proof, an authenticated `/runs`, and "no authorized target" for an actor with no grants.

## 5. S4: the slice in a browser, scripted

- [ ] 5.1 Add a browser-flow test over a mock transport for: sign in, ask for a static website, answer the hostname question, see the outcome; verify one active run and no double submit.
- [ ] 5.2 Verify the failure messages (model error, step cap, expired session) render and the next message works.
- [ ] 5.3 Write the local run instructions to `frontend/README.md` and `docs/WEB_CHAT_APP.md` as a dated correction, including the console-adapter sign-in.

## 6. S5: a real model, manually

- [ ] 6.1 Run the recorded request against a real model with credentials the user supplies, keeping agent mode local; save the transcript and list every failure honestly.
- [ ] 6.2 Add the findings as a dated note here and decide the next step from them; do not tick this task without a saved transcript.

## 7. Verification

- [ ] 7.1 Run focused tests with fakes and no credentials, then `uv run pytest -q`.
- [ ] 7.2 Run `openspec validate deliver-ops-agent-first-slice --strict`.
- [ ] 7.3 Update `docs/ROADMAP.md` with the step table and each step's result.
