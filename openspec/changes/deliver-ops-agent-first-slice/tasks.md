## 1. S0: make the loop safe to expose

- [ ] 1.1 Add step, token and time budgets and a bounded retry count as settings (`build-ops-agent` 1.3); verify a run that hits a cap stops with a clear message and leaves state unchanged.
- [ ] 1.2 Fail closed (`build-ops-agent` 1.4); verify a missing tool call, malformed arguments, an unregistered name and a model error each produce a message or question, no default tool and no side effect, and never an unhandled exception.

## 2. S1: the `provision` tool and agent mode

- [ ] 2.1 Add the `provision` registry entry wrapping `ProvisionSubAgent` (`build-ops-agent` 1.5); verify the existing `tests/harness/test_core.py` and `tests/transports/test_http.py` pass unchanged.
- [x] 2.2 Add the agent-mode setting, off by default, and the harness path that runs `AgentLoop` with the registry when on; verify the default configuration is unchanged and the mode is stated at startup. *(the setting is `agent_mode` on `PlatformOpsHarness` and `create_app`; reading it from the environment belongs to the gateway settings in S2. The agent's own prose needed a new event kind, `AGENT_MESSAGE`, with no card. The loop sees one message: there is no memory across messages yet, only the pending question.)* — evidence: `tests/harness/test_agent_mode.py::test_the_default_is_the_router_and_agent_mode_is_explicit`, `::test_a_message_that_needs_no_tool_gets_the_agents_own_text_and_nothing_pends`, `tests/transports/test_http_agent_mode.py::test_the_mode_is_stated_when_the_app_is_built`, `::test_a_client_selected_capability_does_not_bring_back_the_router`; the 503 existing tests pass unchanged
- [x] 2.3 Connect a question from `provision` to the existing pending-question path; verify the form card renders and the answer resumes the same request once. — evidence: `tests/transports/test_http_agent_mode.py::test_a_question_is_asked_over_runs_and_the_answer_resumes_the_same_request`, `tests/harness/test_agent_mode.py::test_the_same_answer_twice_is_refused_the_second_time`
- [ ] 2.4 Verify scope comes from the resolved context: a scripted model that passes a scope the actor does not hold widens nothing.
- [ ] 2.5 Add a scripted conversation through `create_app`'s test client: request, question, answer, outcome; verify the events are recorded as a fixture.

## 3. S2: serve the gateway

- [ ] 3.1 Add frozen gateway settings and the app factory with a `uvicorn --factory` entry point (`compose-browser-gateway-app` 1.1 and 1.2); verify `/info` answers from a started process and an unconfigured command returns 404.
- [ ] 3.2 Record that the served app uses PostgreSQL in local development and production (decided 2026-12-25, replacing "decide whether an in-memory local profile is allowed"); verify the app refuses to start without `PLATFORMOPS_DATABASE_URL`, names the database host and name but never the password at startup, and that in-memory stores are used only by tests.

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
