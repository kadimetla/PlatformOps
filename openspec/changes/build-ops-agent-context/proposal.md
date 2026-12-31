## Why
The ops agent's loop is stateless: `AgentLoop.run(system, user)` builds its messages fresh on
every call, so a follow-up such as "invoices.example.com" arrives with no sign of the question it
answers. The agent also has nothing that carries across conversations (a person's preferences, an
organization's conventions), and its skills (`skills/`) are not wired into any agent.

The agent should be driven by two inputs that do different jobs: **skills**, which say how to do a
kind of task, and **memory**, which says what is true here. Both must be selective, loaded because
this request needs them and never because they exist, and neither may carry authority.

Two courses by Richmond Alake, kept as companion repositories under the owner's account
(`agent_memory_course`, `continual_learning`), teach a memory design built on the open-source
MemoRizz library: typed memory kinds, three scope keys, facts that are superseded with their history
kept, summaries that link back to their sources, a tool log kept out of the prompt, and an offline
pass that proposes skills from repeated successful runs. This change takes that design and
differs from it where an ops agent must (see design).

## What Changes
- Add **conversation context**: each turn stored per conversation and given to the loop within a
  token budget, older turns replaced by a summary that keeps links to its source turns.
- Add **facts memory**: typed, sourced, versioned facts for user preferences and organization
  conventions. A new value supersedes the old and the old is kept.
- Add **selective recall**: for each request, filter by resolved scope, person and topic first,
  rank only within that set, cap the count and size, and return nothing when nothing matches.
- Add an **audit log**: append-only, records what memory and skills were used and what tools ran,
  and is never put in a prompt.
- Add **skill loading**: names and descriptions listed, a body loaded only when selected, only from
  reviewed `skills/` at a pinned revision, and a skill can narrow the tool registry but never widen it.
- Add **skill candidates**: a proposal of a skill from repeated successful runs, written for review
  and never loaded until a person merges it.
- Add an optional `context` argument to `AgentLoop.run`, backward compatible.

## Non-Goals
- Authority of any kind from memory: access, approval, scope and limits come from gateway checks.
- Semantic or vector recall, embeddings, a semantic answer cache, and shared multi-agent memory.
- Learning that changes a model's weights, or any model training.
- Persona memory.
- Letting the model write organization memory, or write user memory without the person confirming.
- Conversation state (draft, pending question, lease, tombstone): that is `build-ops-agent` 2.x.
- Depending on MemoRizz. It is a reference; see design.
- An admin interface for organization facts. Version 1 reads reviewed files from the repository.

## Capabilities

### New Capabilities
- `ops-agent-context`: scoped, selective memory (conversation context, facts), an audit log, and reviewed skill
  loading, none of which grants authority.

### Modified Capabilities
None.

## Impact
Adds a memory package with a store `Protocol`, an in-memory fake and a PostgreSQL adapter (a
numbered migration), a recall selector, a skill loader and an audit writer. Changes
`AgentLoop.run` to accept `context`, and changes how `harness/agent_mode.py` builds the prompt.
Overlaps: the `context` argument is also task 3.x of `build-local-first-ops-agent` (whichever
lands first adds it); conversation state stays in `build-ops-agent` 2.x; the topic list reuses the
allowed resource types in `infra/allowed-resource-types.json`. Needs no new model credentials: tests
use fakes, and summaries are produced through the existing model setting.
