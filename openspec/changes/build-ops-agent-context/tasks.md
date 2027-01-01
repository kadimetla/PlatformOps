## 1. Scope keys and the store

- [x] 1.1 Define the memory scope (organization, user, thread) taken from the resolved actor and context, and refuse a read or write missing a required key; verify two users with one thread id are isolated and a model-supplied key is ignored. — evidence: `tests/harness/test_memory_scope.py::test_the_user_comes_from_the_actor`, `::test_nothing_but_the_actor_can_set_the_user_through_for_actor`, `::test_a_missing_or_blank_key_is_refused`, `tests/harness/test_memory_store.py::test_two_users_with_the_same_thread_id_do_not_see_each_others_turns` (on the fake and on PostgreSQL). "A model-supplied key is ignored" holds structurally: no function takes a user from text or a tool argument; `MemoryScope.for_actor` takes only the actor, an org id and a thread id. Done 2026-12-31 on `feature/ops-agent-memory-store`.
- [ ] 1.2 Add a `MemoryStore` `Protocol` and an in-memory fake covering turns, summaries, facts, fact history and audit; verify the fake obeys the same isolation tests the adapter will. *(Progress 2026-12-31, turns only: the `MemoryStore` Protocol and `InMemoryMemoryStore` exist in `harness/memory/store.py` for conversation turns, with a contract suite that also runs against PostgreSQL — `tests/harness/test_memory_store.py`. Summaries, facts, fact history and audit join the Protocol with tasks 2.3, 3.1 and 5.1, so this stays unticked until they do.)*
- [ ] 1.3 Add the PostgreSQL adapter and a numbered migration, recorded like the other adapters, with a schema check at startup; verify against an isolated development database, and verify the tests skip cleanly without `PLATFORMOPS_DATABASE_URL`. *(Progress 2026-12-31, turns only: `harness/memory/migrations/001_memory_turns.sql`, `apply_memory_migrations`, `require_memory_migrated` and `PostgresMemoryStore` in `harness/memory/postgres.py`, tested in `tests/harness/test_memory_store_postgres.py` against a real database, each test in a throwaway schema. Not done: running the migration from `python -m transports.gateway_app migrate` and the startup check, which come with 9.1 when the store is first used; later tables are later migrations. Stays unticked until then.)*

## 2. Conversation context and summaries

- [x] 2.1 Add the optional `context` argument to `AgentLoop.run`, backward compatible; write the failing test first (an answer in turn two is understood only with turn one) and verify every existing loop test still passes. Shared with `build-local-first-ops-agent`; whichever lands first adds it. — evidence: `tests/harness/test_agent_loop_context.py::test_earlier_turns_reach_the_model_between_the_system_prompt_and_the_new_message`, `::test_without_context_the_messages_are_exactly_what_they_were`, `::test_a_turn_that_is_not_user_or_assistant_is_refused_before_the_model_is_called`, `::test_context_can_only_be_passed_by_name`; the existing loop tests pass unchanged. Done 2026-12-31 on `feature/ops-agent-loop-context`; also satisfies `build-local-first-ops-agent` 3.1.
- [x] 2.2 Store each turn and load the most recent turns within a token budget; verify the budget holds and the order is stable. — evidence: `tests/harness/test_memory_context.py::test_the_budget_always_holds_and_the_choice_is_the_longest_that_fits`, `::test_the_budget_boundary_is_exact`, `::test_the_context_never_starts_with_an_assistant_turn`, `::test_a_long_thread_is_read_with_a_bounded_limit_and_gives_the_same_answer_as_a_full_read`; storing and stable order: `tests/harness/test_memory_store.py` (both stores). Done 2026-12-31 on `feature/ops-agent-context-budget`. Size is estimated, not counted: UTF-8 bytes over three, rounded up, plus 4 per turn; no tokenizer is a dependency, so the budget is a guard rail to tune. The context is the longest recent run that fits, never skips a turn, and drops a leading assistant turn (that providers reject one is unverified). Not done here: the size cap on a single stored turn, the summary, and calling `load_context` from `harness/agent_mode.py` (9.1).
- [x] 2.3 Summarise older turns through the existing model setting, recording the covered turn ids, and keep the originals; verify the prompt shows a summary with source ids and recent turns verbatim. — evidence: `tests/harness/test_memory_summary.py::test_over_budget_the_prompt_is_a_summary_with_source_ids_and_the_recent_turns`, `::test_the_original_turns_are_kept`, `::test_a_later_summary_builds_on_the_earlier_one_and_covers_all_the_ids`; storing: `tests/harness/test_memory_store.py` (both stores). Done 2026-12-31 on `feature/ops-agent-context-summary`, with a scripted model; the caller passes the model in, and passing the configured one is 9.1.
- [x] 2.4 Fall back when summarising fails; verify the prompt keeps recent turns that fit and uses no unverified summary. — evidence: `tests/harness/test_memory_summary.py::test_a_summary_that_fails_leaves_only_the_recent_turns_and_stores_nothing`, `::test_a_summary_that_hangs_is_cut_off_and_the_recent_turns_are_used`, `::test_a_failed_update_does_not_fall_back_to_the_stale_summary`. "Unverified" here means a summary that errored, timed out, is blank, is not text or does not fit; nothing checks that an accepted summary is faithful to its turns.
- [ ] 2.5 Verify conversation context never holds the draft or pending question, and that an expired conversation's context is not loaded for a new run.

## 3. Facts memory

- [x] 3.1 Add typed facts (kind, subject, value, source level, tags, version) with supersede-and-keep history; verify a changed value keeps the old with who and when, and a fact with no tag is refused. — evidence: `tests/harness/test_memory_facts.py::test_a_changed_value_is_current_and_the_old_one_stays_with_who_and_when`, `::test_a_fact_that_is_not_well_formed_is_refused_and_nothing_is_stored`, `::test_another_persons_or_organizations_facts_are_never_returned`, `::test_concurrent_changes_to_one_fact_each_get_their_own_version` (PostgreSQL). Done 2026-12-31 on `feature/ops-agent-memory-facts`. No tool or confirm step writes a fact yet (3.2), and credential-shaped values are not yet refused (3.4).
- [ ] 3.2 Add the confirm-then-write path for user facts, with a typed `propose` tool; verify a proposed preference is stored only after confirmation and never from the model alone.
- [ ] 3.3 Read organization facts from reviewed repository files; verify no registered tool writes an organization fact.
- [ ] 3.4 Refuse credential-shaped values and redact them in conversation context; verify with access-key and bearer-token shapes, and record that this is a heuristic backstop.

## 4. Selective recall

- [ ] 4.1 Derive a request's topic from its resolved type, using the allowed resource types plus a small fixed general list; verify the topic comes from structured intent, not message words.
- [ ] 4.2 Add the selector: filter by scope, person and topic, rank within the set, cap by count and tokens, return nothing when nothing matches; verify an unrelated fact is never loaded, the cap holds, and another scope's or person's fact is never returned.
- [ ] 4.3 Quote recalled items with source and author into the prompt; verify the format and that a size cap applies to each item.
- [ ] 4.4 Verify the import boundary: the gateway and approval modules do not import the memory package, and no policy path reads memory.

## 5. Audit log

- [ ] 5.1 Append one audit record per answer (actor, conversation, memory ids, skill names, tool calls and outcomes, stop reason, considered-not-used ids), with no message text; verify the record contents.
- [ ] 5.2 Verify the prompt builder has no path to the audit log, by an import check.

## 6. Skills

- [ ] 6.1 Fix the `allowed-tools` frontmatter issue noted in `AGENTS.md` and parse every `skills/*/SKILL.md` with the real schema; verify each parses, and drop the warning there only when it does.
- [ ] 6.2 Add the loader: list names and descriptions at a pinned revision, load a body on selection, refuse an unlisted name; verify each.
- [ ] 6.3 Add the read-only `use_skill` tool and code pre-selection from the request topic, through the one selector; verify a body loads once per run.
- [ ] 6.4 Apply a skill's allowed tools as a narrowing only; verify a skill naming an unregistered tool leaves the registry unchanged and a skill can remove a tool for a run.

## 7. Skill candidates

- [ ] 7.1 Find a tool sequence that succeeded repeatedly for one kind of request in the audit log and write a candidate `SKILL.md` with its evidence to a review location; verify the candidate and its evidence.
- [ ] 7.2 Verify no run loads a candidate, and that one merged into `skills/` is listed on the next run.

## 8. Retention and deletion

- [ ] 8.1 Add a time to live per memory kind in configuration and expire accordingly; verify with a fake clock.
- [ ] 8.2 Add a person's deletion of their own conversation context and facts; verify they are gone and the audit records keep ids and outcomes with no content.

## 9. Wire it in and close out

- [ ] 9.1 Build the prompt in `harness/agent_mode.py` from the system prompt, the selected skill, recalled items and conversation context; verify with a scripted model that each reaches the model and none reaches a policy path. *(Corrected 2026-12-31: the loop is called from `harness/agent_mode.py`, not `harness/ops_agent.py`.)*
- [ ] 9.2 With no store configured, verify the agent behaves as today and every existing test passes.
- [ ] 9.3 Run `uv run pytest -q` (exit status checked directly) and `openspec validate build-ops-agent-context --strict`, and update the roadmap row and `docs/OPS_AGENT_DIRECTION.md`.
