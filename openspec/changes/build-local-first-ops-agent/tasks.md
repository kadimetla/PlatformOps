## 1. Settings and the entry point

- [x] 1.1 Add the `chat` subcommand and local settings (`PLATFORMOPS_AWS_PROFILE` with no default, region optional, model as before); verify it exits naming the setting when the profile is missing, with no model call. *(amended: `--profile`, `--subscription` or `--project`)* — evidence: `tests/transports/test_local_chat.py::test_a_missing_target_names_the_flag_and_starts_nothing`
- [ ] 1.2 *(Not needed after the 2026-12-31 amendment: no boto3. Left unticked.)* Add the optional `local` dependency group for boto3, imported only by the chat; verify the default install and every existing test do not import it.
- [x] 1.3 Print the identity banner (account and ARN) and the limits notice, including which model endpoint receives the conversation; verify with a fake client, and verify an expired session names the sign-in command. *(amended: the identity of the chosen cloud; the notice names the model, not its endpoint URL)* — evidence: `tests/transports/test_local_chat.py::test_the_banner_shows_the_identity_and_the_limits_without_a_model_call`, `::test_a_cloud_failure_is_one_short_message_with_no_error_text`

## 2. The three read tools

- [x] 2.1 Add `aws_identity`, `list_s3_buckets` and `list_cloudfront_distributions` with typed empty inputs and fixed projections against fake clients; verify the projection fields and the size cap. *(amended: three tools per cloud over the command line)* — evidence: `tests/transports/test_local_chat.py::test_every_tool_only_reads_and_returns_its_rows`, `::test_only_the_projected_fields_come_back`, `::test_a_long_list_is_capped_and_says_so`
- [x] 2.2 Verify there is no registered tool that creates, changes or deletes, and no generic API tool, by listing the registry. — evidence: `tests/transports/test_local_chat.py::test_every_tool_only_reads_and_returns_its_rows`
- [x] 2.3 Verify an extra or unknown argument is refused and nothing is requested from the fake cloud. — evidence: `tests/transports/test_local_chat.py::test_the_model_can_pass_no_argument_and_nothing_is_run`
- [x] 2.4 Verify a cloud refusal and a throttle each become one short message with no credential. — evidence: `tests/transports/test_local_chat.py::test_a_cloud_failure_is_one_short_message_with_no_error_text`

## 3. The conversation

- [x] 3.1 Add the optional `context` argument to `AgentLoop.run`; verify existing loop tests pass unchanged and a second turn sees the first. — evidence: `tests/harness/test_agent_loop_context.py::test_earlier_turns_reach_the_model_between_the_system_prompt_and_the_new_message`, `::test_without_context_the_messages_are_exactly_what_they_were`, `::test_a_turn_that_is_not_user_or_assistant_is_refused_before_the_model_is_called`, `::test_context_can_only_be_passed_by_name`; the existing loop tests pass unchanged. Shared with `build-ops-agent-context` 2.1, done 2026-12-31.
- [x] 3.2 Add the in-process chat loop with a bounded in-memory conversation context; verify nothing is written to disk and a model error or cap gives one message and the next turn works. — evidence: `tests/transports/test_local_chat.py::test_a_question_uses_a_tool_and_the_next_turn_sees_the_first`, `::test_a_model_error_is_named_the_next_turn_works_and_nothing_of_it_is_kept`; the store is in memory only
- [ ] 3.3 Verify a request to change something is answered as read-only and nothing is called.
- [ ] 3.4 Verify no network call is made to any gateway and no secret appears in output, with a fake model and fake cloud.

## 4. A live trial (manual, needs a model and a read-capable AWS profile)

- [ ] 4.1 Run the chat against a real model and a real read-only profile with three questions, the identity, buckets and distributions; save the transcript without secrets and list every failure.
- [ ] 4.2 Add a dated findings note and decide the next step; do not tick this without a saved transcript.

## 5. Documents and verification

- [ ] 5.1 Add "Run it locally, no gateway" to `docs/WEB_CHAT_APP.md` or a new short doc, with the three commands to try it.
- [ ] 5.2 Run focused tests with fakes and no credentials, then `uv run pytest -q`.
- [ ] 5.3 Run `openspec validate build-local-first-ops-agent --strict` and add the change to `docs/ROADMAP.md`.
