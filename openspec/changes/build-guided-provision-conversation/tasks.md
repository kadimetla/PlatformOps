## 1. Draft and tools

- [ ] 1.1 Extend the unsealed provision draft with open questions and status as server-owned state; verify it is read from state after a restart and not rebuilt from the transcript.
- [ ] 1.2 Add `update_draft` with schema validation against the selected profile; verify a patch naming scope, binding, provider, account, policy or approval is rejected, the draft is unchanged, and the model receives a structured error.
- [ ] 1.3 Add the tool allow-list for the stage; verify a call to any other tool is rejected with no effect.
- [ ] 1.4 Verify the conversation cannot change the resolved scope: a typed "use prod" while the context is staging leaves the scope unchanged and asks the user to switch context.

## 2. Completeness and forms

- [ ] 2.1 Compute completeness in code as required profile fields minus draft fields; verify a model claim of completeness does not start preflight while a field is missing.
- [ ] 2.2 Generate a form card for a missing field from the profile's request schema through `interaction/a2ui.py`; verify the card matches the schema and no new component is needed.

## 3. Skills

- [ ] 3.1 Add the skill loader (scan reviewed `SKILL.md` files, expose name and description, `load_skill`, `read_reference`); verify descriptions only are in context at the start of a run.
- [ ] 3.2 Verify the guards: an unlisted skill is refused, path traversal and links leaving the skill directory are refused, and a bundled script is never executed or offered as a tool.
- [ ] 3.3 Verify a skill's `allowed-tools` field grants nothing, and that a malformed or description-less allow-listed skill fails startup and is named.
- [ ] 3.4 Add the `provision-intake` skill (what to ask and how to map words to fields for `aws-static-web`) under `skills/`; verify it loads through the loader and that its frontmatter parses.
- [ ] 3.5 Decide the fate of `skills/provision-infra` (rewrite as planning guidance or retire) and update `tests/skills/test_skill_frontmatter.py` accordingly; verify no skill loaded by this flow lists a mutating tool.
- [ ] 3.6 Record each loaded skill's name and content hash in the audit record; verify a changed skill file changes the hash.

## 4. Turn loop

- [ ] 4.1 Add the multi-turn loop with interrupt and resume, driven by a scripted fake model; verify a conversation reaches a complete draft and resumes from a checkpoint.
- [ ] 4.2 Add step, token and retry bounds as settings; verify a run that hits a cap stops with a clear message and the draft preserved.
- [ ] 4.3 Enforce one active run per conversation; verify a second submit during a run is refused or queued and starts no second run.
- [ ] 4.4 Record tool calls, accepted and rejected patches and validation outcomes; verify the record holds no credential, grant or provider binding.

## 5. Preflight and outcomes

- [ ] 5.1 Add `request_preflight` that runs the existing typed preflight and plan sealing from a complete draft only; verify the model cannot supply tasks, resource types or a plan.
- [ ] 5.2 Return a non-sensitive reason to the model on a failed check for a bounded number of revisions; verify the run then ends with a plain explanation and no plan.
- [ ] 5.3 Verify the "no authorized target" outcome explains itself, produces no plan, and leaks no grant or policy detail to the model.
- [ ] 5.4 Refuse a post-seal change with an explanation until `build-provision-flow` 3.5 and 3.6 land, then hand confirmed corrections to the revision flow; verify a sealed plan, its snapshot and its approval are never edited.

## 6. Entry and streaming

- [ ] 6.1 Add the `harness/core.py` entry that runs the loop for the resolved `provision` route and streams its events (text, form cards, outcome) through the existing AG-UI path; verify the existing one-shot `/provision` path still passes its tests. *(amended 2026-12-25: the entry is the ops agent's call to this sub-agent, `build-ops-agent` 4.1; this task builds the sub-agent and its streaming, not a separate route.)*

## 7. Verification

- [ ] 7.1 Add golden conversations (scripted fake model, expected final draft) and attack conversations (ignore-the-rules, scope patch, other team's environment, mutating-tool skill) that must produce no plan.
- [ ] 7.2 Run focused tests with fakes and no credentials, then `uv run pytest -q` and `openspec validate build-guided-provision-conversation --strict`.
- [ ] 7.3 Add a dated note to `docs/` and an entry in `docs/HARNESS_DESIGN.md`; state what is real and what is designed only.
- [ ] 7.4 Real-model trial of the golden conversations, with and without the skill. Needs credentials and the user's decision; do not tick without a report.

## 9. Consults: two tools and one reviewer *(added 2026-12-24, revised the same day to a smaller set)*

- [ ] 9.1 Change `harness/ops_agent.py` so a typed message in a bound conversation is a turn even while a question is pending, and only a repeated answer is refused; add the failing test first (a security question while a hostname question is pending leaves the question answerable) and update `test_a_new_message_while_a_question_is_pending_is_refused` to the new rule. *(amended 2026-12-25: owned by `build-ops-agent` 2.6; do it there and tick this one with the same test as evidence.)*
- [ ] 9.2 Add the `check_compliance` tool as deterministic code over the draft, blocking preflight with rule IDs; decide first whether `spec/check_compliance.py` can evaluate a draft or needs a mapping; verify a failing rule blocks preflight and no model output can clear it.
- [ ] 9.3 Add the `lookup_access` tool over existing projections; verify it returns only the asking actor's own grants and requests and discloses nothing about another actor or an unauthorized target.
- [ ] 9.4 Add the reviewer interface `consult_reviewer(skill, question)` (draft snapshot in; validated findings, open questions and optional candidate patch out) in its own model context with no mutating tool, no script execution and step and token budgets; verify a result that tries to instruct is shown as a finding and obeyed by nothing, and that a capped run stops with the draft unchanged.
- [ ] 9.5 Add the security skill for the reviewer from the reviewed `security-review-checklist`; verify its output is labeled advice and carries citations.
- [ ] 9.6 Add the data-protection skill with citations or an explicit "no source"; verify a candidate patch is validated like a user edit and an invalid one is rejected.
- [ ] 9.7 Record each tool call and reviewer call (name, skill and version, input and output digests); verify a sealed plan lists the consults and the record holds no secrets.
- [ ] 9.8 Add a golden conversation: a security question asked while a field question is pending is answered from the draft snapshot and leaves the field question pending.
- [ ] 9.9 Keep the reviewer a plain model call; check interrupt behavior inside a LangGraph subgraph only if a test shows a subgraph is needed, and record the result in the design.

## 8. Deferred (not in this change)

- A model composing units from a registry, which would amend `build-provision-flow`.
- Additional deployment profiles, the executor, the reviewer inbox, the capability dropdown, and intake matching.
