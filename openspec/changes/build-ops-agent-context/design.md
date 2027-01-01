## Context
"Conversation context" here means the earlier turns of one conversation, given to the model on each
turn. This repository also uses "chat context" for something else: `gateway/chat_workflow_context.py`
(`ActiveChatContext`) is the workspace a chat targets, it carries authority, and scope comes from it and
never from the conversation. The two share a word and nothing else. Conversation context is only earlier
text and is never used to decide access, approval or scope.

*Amended 2026-12-31:* this change first called conversation context "history". The owner chose
"context", so the loop argument, the requirement titles and the tasks now say conversation context. The
word "history" is kept only for **fact history** (the superseded values of a fact), which is a different
thing.

What exists, from the code on `main`:
- `harness/agent_loop.py`: a bounded loop, single-turn; `run(system, user)` builds
  `[("system", system), ("user", user)]`.
- `harness/tool_registry.py`: typed tools with an authority class; the only thing the model can call.
- `build-ops-agent` 2.x (not built): `ConversationStateStore` for the draft, the pending question,
  a run lease and an expiry tombstone. That is state, and this change does not touch it.
- `skills/*/SKILL.md`: three skills, loaded by name and description with the body on demand; per
  `AGENTS.md` they are not wired to any agent.

What the reference courses teach (read as READMEs and notebook headings, not every cell):

| Idea | Taken here | Differs here |
|---|---|---|
| Three scope keys, the user id from trusted host state | Yes: org, user and thread, from the resolved actor | We add org because the gateway is multi-organization |
| Typed memory kinds (episodic, entity facts, knowledge base, tool log) | Conversation context, facts, and an audit log | No persona, no cache, no shared memory |
| Facts carry a source level; a new value supersedes and keeps history | Yes | A fact must also carry applicability tags |
| Summaries keep links to their source turns | Yes | A summary is advisory; the turns remain until retention |
| Tool log kept out of the prompt | Yes: the audit log | It also records which memory and skills were used |
| An offline pass promotes skills from repeated successful runs | As candidates only | A person reviews and merges; nothing self-activates |
| A limit read from memory at check time (their example) | **No** | Authority never comes from memory |
| MemoRizz as the library, on Oracle, MongoDB or local files | **No** | See "Do not depend on MemoRizz" |

## Goals / Non-Goals
Goals: a second turn that understands the first; preferences that carry between conversations;
organization conventions the agent can use; skills that tell the agent how, loaded only when relevant;
a record of what influenced each answer. Non-goals are in the proposal.

## Decisions

### 1. Memory is scoped by trusted keys and filtered before it is ranked
Every record carries `org`, `user` and, for conversation context, `thread`, taken from the resolved actor and
context (the gateway's own values) and never from message text or a tool argument. A read or write
without the keys it needs is refused. Selection is then a pipeline:

```
resolved context (scope, person, request topic)
  -> filter: kind, scope and topic tags must match          (deterministic)
  -> rank inside the survivors                              (recency, then source level)
  -> cap: at most N items and a token budget
  -> quote as labelled data into the prompt
  -> record which items were used (audit)
```
No memory matching means none shown. Ranking is by code in version 1; a semantic ranker is deferred.

### 2. Topics come from the request's resolved type, not from the model's words
A fact is tagged with a topic from a small fixed list: the allowed resource types
(`infra/allowed-resource-types.json`) plus a few general topics (naming, region, tagging). The topic of
a request is derived by code from the structured intent. A wrong or missing tag hides a fact (a safe
miss, and visible in the audit log's "considered, not used" list), it never exposes one.

### 3. Memory is data, never authority
Recalled items enter the prompt quoted, with their source and who wrote them. No code path that
decides access, approval, scope, limits or an execution profile reads memory; a test asserts the
gateway and approval modules do not import the memory package. A remembered "this user may approve
prod" is text, and the gateway refuses anyway.

### 4. Only code writes memory, and the person or a reviewed file is the source
- **Conversation context** is written by the harness on every turn.
- **User facts** are written only after the person confirms a proposed fact. The model may propose
  through a typed tool of authority `propose`; the write is code, after a confirmation turn.
- **Organization facts** are read from reviewed files in the repository, versioned by git, in version 1.
  There is no admin write path yet: it would need role bindings and a recorded change process that
  do not exist (`docs/OPS_AGENT_USER_JOURNEY.md`, gaps 9 and 10).
- No tool in the registry writes organization memory.

### 5. Conversation context and conversation state stay separate
Conversation context is the messages. The draft, the pending question, the lease and the tombstone stay in
`ConversationStateStore`. Conversation context never contains the draft, and deleting or expiring one does not change
the other. A new run on an expired conversation does not load its old context unless the person reopens it.

*Amended 2026-12-31 (task 2.1 built):* the loop accepts `context` as a keyword-only sequence of
`(role, text)` tuples with role `user` or `assistant`, and refuses anything else with a `ValueError`
before any model call, so a stored line can never arrive as a system or tool message. Conversation context carries
text only: earlier tool calls and tool results are not carried across turns. The audit log keeps them,
they are untrusted and can be large, and an assistant tool-call message without its matching result is
likely to be rejected by model providers (not verified here). The loop stays stateless; the caller
fetches context by scope from the store and passes it in.

### 6. Summaries are advisory and link to their sources
When conversation context exceeds its budget, the oldest turns are replaced in the prompt by a summary produced
through the existing model setting. The summary stores the ids and time bounds of the turns it covers; the
turns stay until retention. If summarising fails, the prompt keeps the most recent turns that fit and drops
the rest, never an unverified summary.

*Amended 2026-12-31 (tasks 2.3 and 2.4 built):* a stored summary records the covered turn ids, not their time
bounds; the turns are kept, so their times can be read from them. The summary reaches the model as a `user`
turn labelled as background, because the loop accepts only user and assistant context. The recent turns are
chosen from three quarters of the budget and the summary must fit in what they leave. A later summary builds on
the stored one plus the newly dropped turns, so it can drift over a long thread. Once a thread is over budget,
a new turn usually costs a model call, and the whole thread is read. Retention and deletion (8.x) must cover
summaries as well as turns.

### 7. Facts are typed, sourced and versioned
A fact has a kind (`preference`, `convention`), a subject, a value, a source level (`admin`,
`user_stated`, `inferred`), applicability tags, a version, and a history of superseded values with who and
when. Inferred facts are shown to the model as lower confidence and never used for anything but wording
and defaults the person can change.

*Amended 2026-12-31 (task 3.1 built):* a fact is identified by organization, user, kind and subject (exact
text), not by thread. A change inserts the next version and updates nothing. The store refuses the `admin`
source, since organization facts come from reviewed files (decision 4) and a stored user fact must not rank as
one. "Who" is the fact's own user, the only writer of a user fact. Tags must come from the topic list in
decision 2. Open for 3.2: whether an `inferred` write may supersede a `user_stated` value; the store allows it.

### 8. The audit log is separate and never fed back
One append-only record per answer: the actor, the conversation, the memory item ids and skill names
used, the tool calls and their outcomes, and the stop reason. It holds ids and outcomes, not message text
or tool results. Nothing builds a prompt from it; a test asserts the prompt builder has no path to it.

### 9. Skills: reviewed sources, narrow only, loaded on selection
The loader lists each skill's name and description from `skills/` at the pinned revision. The body loads
when code pre-selects it from the request topic, or when the model calls a read-only `use_skill` tool
with a listed name. A skill's `allowed-tools` can remove tools from the registry for that run and can
never add one. A skill carries no scope, credential or approval rule. An unknown name is refused. The
known `allowed-tools` schema issue in `AGENTS.md` is fixed first, with a real frontmatter parse.

### 10. Skill candidates are proposed, never self-activated
An offline step may read the audit log, find a tool sequence that succeeded repeatedly for one kind of
request, and write a candidate `SKILL.md` to a review folder with its evidence. It is not loaded by
anything. A person reviews it and merges it into `skills/` through a pull request.

### 11. Storage: PostgreSQL, with an in-memory fake
Per the data-store decision, the durable store is PostgreSQL in development and production, behind a
`Protocol` with an in-memory fake for unit tests. Tables (names illustrative): turns, summaries, facts,
fact history, audit. A numbered migration, recorded like the other adapters. Local chat
(`build-local-first-ops-agent`) has no database; there conversation context stays in process and nothing else applies.

*Amended 2026-12-31 (tasks 1.1 to 1.3 built for turns):* the store lives in `harness/memory/`, not under
`gateway/`, so the import boundary in decision 3 is a package boundary. Only the turns table exists
(`001_memory_turns`); summaries, facts and audit arrive as later numbered migrations with their tasks. Order is
the database's own sequence (`turn_id`), never the wall clock, which on this development machine jumps by seconds. The
store refuses the same roles as the loop and any text containing a NUL character, which PostgreSQL cannot hold,
so the fake and the real store agree. Tests for the PostgreSQL store each run in a throwaway schema so the
migration file is applied fresh every time.

### 12. Do not depend on MemoRizz
It is a reference. The READMEs name Oracle, MongoDB and local-file providers; no PostgreSQL provider was
seen, and the courses say they need a release that is not yet published. The licenses of the course
repositories and of MemoRizz were not read, so no code is copied. This change builds a small typed layer
on our own store and compares against the library only for ideas.

### 13. Retention and deletion
A time-to-live per kind, set in configuration. A person can delete their user-level conversation context and facts;
audit rows keep ids and outcomes but no content. Superseded organization fact history is kept for audit.

## Risks / Trade-offs
- **Memory poisoning and injection.** A stored line can carry an instruction. Mitigations: items enter the
  prompt quoted and labelled; no memory decides authority; user facts need confirmation; organization
  facts come from reviewed files; an item has a size cap. Not a guarantee against a model following
  quoted text, so authority never depends on the model resisting it.
- **A wrong tag hides a useful fact.** The cost of selectivity. Considered-not-used items are in the audit
  log so tuning is possible.
- **A summary can lose or distort a detail.** It is advisory, links to its sources, and the recent turns
  are always verbatim.
- **Secrets in memory.** A write containing a credential-shaped value is refused. This is a heuristic
  backstop, not a guarantee; the real rule is that tools return projections and no secret is meant to
  reach a turn.
- **Personal data.** Conversation context and facts hold personal and organizational information, so retention,
  deletion and scope isolation are requirements here, not later work.
- **Latency and cost.** Summaries add a model call, only when a budget is exceeded.
- **Two paths to the same prompt.** Code pre-selection and a `use_skill` or recall tool could drift. Both
  go through one selector and one cap.

## Migration Plan
Additive. With no store configured, the agent behaves as today (single turn). Conversation context lands first, then
facts, recall and audit, then skills. Existing tests do not change.

## Open Questions
1. **Where do local-mode facts live?** In process only, or a local file. `build-local-first-ops-agent`
   says nothing is stored; this decides whether that stays true.
2. **Who may write organization facts after version 1?** It depends on role bindings and a recorded change
   process that do not exist.
3. **Retention periods.** The defaults and who sets them.
4. **How is a topic assigned to a request?** From the resolved capability and resource type; whether a
   small fixed intent list is also needed is open.
5. **Whether candidate skills need any model call.** Version 1 uses counts of repeated tool sequences,
   which needs none.
6. **Which organization id keys a scope?** The resolved `Actor` carries a `user_id` but no organization id, and
   today the organization comes from the `ScopeHint` the UI supplies, which the gateway re-checks. A person may
   belong to several organizations. The scope's `org_id` must come from the verified, active chat context
   (`gateway/chat_workflow_context.py`), never from the unchecked hint, or one person could write memory into an
   organization they do not belong to. To settle before task 9.1 wires the store in.
