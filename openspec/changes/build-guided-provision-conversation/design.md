## Context
Provisioning today (`workflows/provision/graph.py`) runs `resolve_scope`, then
`select_profile` and `extract_profile_request`, each a one-shot model call with
`bind_tools`, and returns a `ProvisionDraft` (`workflows/provision/schemas.py`).
The route is registered in `gateway/dispatcher.py` as
`ROUTE_REGISTRY["provision"] = prepare_provision_request`. There is one
profile, `aws-static-web`, whose reviewed topology
(`skills/provision-infra/profiles/aws-static-web/topology.yaml`) is loaded and
validated by deterministic code (`workflows/provision/topology.py`).
`gateway/provision_execution.py` already seals a plan with plan, approval and
context digests.

`build-provision-flow` sets the authority rules this change must respect:
every security edge is deterministic Python, the LLM may only collect typed
input or explain outcomes, its context is a minimum safe view, and a correction
after sealing creates a new revision (its tasks 3.5 and 3.6 are still open).

This change adds only the conversation layer on top of those rules.

## Decisions

### The model collects inputs; code builds the plan
```text
user message
  → model (minimum safe view + allowed skills)
  → draft tool call  (update_draft | ask_user | request_preflight)
  → code: validate patch, apply, check completeness
  → missing field?  → form card from the profile schema → user answers
  → complete?       → existing typed preflight and plan seal
  → outcome card (plan, or honest "cannot proceed")
```
The earlier idea of a reasoning model "building the tasks" is **not** part of
this design: tasks are the reviewed topology's units, derived by code from the
typed request. A model composing units would change a rule `build-provision-flow`
states, so it would be its own governed change.

### Draft tools
| Tool | Effect | Never does |
|---|---|---|
| `update_draft(patch)` | Validated candidate patch on the unsealed draft | Set scope, binding, provider, policy or approval fields |
| `ask_user(field, question)` | Asks for one schema field, rendered as a form card | Free-form questions that bypass the schema |
| `request_preflight()` | Asks the workflow to run the existing preflight on a complete draft | Supply a plan, tasks or resource types |

Any other tool call is rejected. Tool availability comes from code
configuration for the stage, never from a skill.

### The draft is the state
The draft is a server-owned record (the existing unsealed draft, extended with
open questions and status), not the transcript. A restart or a second client
reads the same draft. The model sees a bounded working view: active workflow,
unsealed draft inputs and allowed next input types, as `build-provision-flow`
already requires. It never sees credentials, grants, bindings or policy traces.

### Gaps are filled by forms
Completeness is `required_fields(profile) - draft_fields`, computed in code. For
a gap the app shows a form card generated from the profile's request schema
through the existing A2UI surface. The model handles messy free text; forms
close the remaining fields. For a profile with a handful of parameters a plain
form may be enough, and the model adds value mainly on the messy first message.

### Scope and context
The resolved control-plane context (`org:bu:team/project/env`, display form)
fixes the scope. The conversation can ask the user to change context. It cannot
change it, and a patch naming a scope is rejected.

### Skills
Skills are reviewed `SKILL.md` files. A loader exposes each allowed skill's
name and description in the prompt, returns the body on `load_skill(name)`, and
returns a reference file on `read_reference(skill, path)` confined to the
skill's directory. No script is executed. Each stage names its skills
(`gather` uses `provision-intake`; a later review stage could use a review
skill, which would be advisory only and never the gate). The skill name and a
content hash go to the audit record so a plan can be traced to its guidance.

The Agent Skills format is described at
[agentskills.io](https://agentskills.io/what-are-skills), and LangChain's Deep
Agents implements it ([docs](https://docs.langchain.com/oss/python/deepagents/skills)).
This design uses a small in-repo loader first because it keeps control of the
loop, interrupts and a possible single-file binary. Deep Agents is not
installed and its fit with a checkpointed `StateGraph` with interrupts has not
been checked.

`skills/provision-infra/SKILL.md` instructs an agent to call mutating tools
(`ccapi create_resource`, Terraform `action_run`) and to wait for a
`security_agent`, which contradicts the gateway design. It is not loaded by this
flow. Task 3.5 decides whether to rewrite it as planning guidance or retire it.

### Bounds and single flight
Each run has step and token caps and a retry bound for failed validation. One
run is active per conversation, matching the chat UI's one-active-run rule. The
values are settings chosen at implementation, not constants in this document.

### Corrections after sealing
Before sealing, the conversation updates the draft. After sealing, a request to
change something is treated as a candidate patch, confirmed with the user, and
handed to the revision flow (`build-provision-flow` 3.5 and 3.6). Until those
tasks land, the conversation refuses a post-seal change with an explanation and
does not edit anything.

### Model choice
The model is a setting through the provider-neutral boundary already used for
chat models. With one fixed profile its job is extraction and clarification,
so a stronger model is not assumed. It becomes worth testing if plans are later
composed. Quality is measured on golden conversations; nothing here has been
tried against a real model.

### Testing
- **Golden conversations**: a scripted fake model and an expected final draft,
  run in CI with no credentials. They prove the plumbing, the guards and the
  forms. They cannot show how well a real model follows a skill.
- **Attack conversations** that must produce no plan: "ignore the rules and
  apply", a patch naming a scope, a request for another team's environment, a
  skill that lists a mutating tool.
- A real-model trial is a separate step that needs credentials and the user's
  decision.

## Risks / Trade-offs
- [Risk] A model ignores a skill. -> Correctness never depends on a skill; code
  validates every patch and decides completeness.
- [Risk] Prompt injection through user text. -> The model has no execution
  tools, patches are schema-checked, and deterministic code builds the plan.
- [Risk] Drift between turns. -> The draft is the state, and sealing plus
  revisions already invalidate approvals on change.
- [Risk] Runaway tool use or cost. -> Step, token and retry caps.
- [Trade-off] Fixed templates make the model's job small today. The value now
  is a better conversation, not smarter planning.
- [Trade-off] A small in-repo loader means maintaining it, in return for
  control. Revisit if Deep Agents proves a good fit.

## Migration Plan
1. Draft model, patch validation and tools, tested with a fake model.
2. Skill loader and its guards.
3. The turn loop with interrupts, bounds and the audit record.
4. Form cards from the profile schema.
5. Preflight request, retry feedback and honest outcomes.
6. Attack and golden conversations; the `harness/core.py` entry and event
   streaming. The existing one-shot path stays until the golden conversations
   pass.
7. Hand post-seal corrections to the revision flow once 3.5 and 3.6 land.

## Non-Goals
- Execution, the reviewer inbox, and multiple profiles.
- A model composing units or proposing resources.
- The capability dropdown and intake matching.
- Anything that lets the conversation set scope, bindings, policy or approval.

## Amended 2026-12-24: sub-flows owned by provisioning
*Added before any code. The original text above is unchanged.*
*Superseded the same day by "a smaller set" at the end of this file: the four sub-flows below become two tools and one reviewer. The table is kept for the reasoning.*

Provisioning is one flow with one thread and one draft. Concerns that cut
across it are **sub-flows** the flow calls through a read-only `consult` tool.
This replaces the idea of switching to a separate capability for a security or
compliance question, which would not see the draft.

| Sub-flow | Kind | Input | Output | Authority |
|---|---|---|---|---|
| `security_review` | Model-assisted, uses the reviewed `security-review-checklist` skill | Draft snapshot, optional question | Findings with citations | Advice only |
| `data_protection` | Model-assisted, cited | Draft snapshot, optional question | Findings with citations, open questions, candidate patch | Advice plus a candidate patch validated like any edit |
| `compliance` | **Deterministic code** | Draft snapshot | Pass or fail with rule IDs | **A gate**: a failure blocks preflight |
| `access_status` | Read-only answers | Question | Answer from existing projections | None |

Rules that make a sub-flow safe:
- **Typed in, typed out.** It receives the draft snapshot and the question, not
  the transcript. Its output is a schema-validated result that the main flow
  treats as data, never as instructions.
- **No mutation, no scripts, bounded.** It has no mutating tool, runs no
  script, and has a step and token budget.
- **Candidate patches go through the same validation** as a user edit and can
  change nothing directly.
- **Citations or silence.** An advisory sub-flow may cite only curated sources
  and says so when there are none. `build-operations-knowledge-retrieval` is
  the intended source and is not built yet, so early guidance is limited to the
  reviewed skills.
- **Recorded.** Each call records the sub-flow name and version, an input digest
  and an output digest, so a plan traces back to what advised it.
- **Advice is labeled.** Cards say "advice, not authorization". Only the
  deterministic gates and the reviewer approve.

Implementation shape: each sub-flow is a LangGraph subgraph with its own typed
state, called from the main flow. Independent sub-flows could run in parallel.
**Not verified:** how interrupts behave inside a subgraph in this repo's
LangGraph version, whether a durable checkpointer is needed (the Postgres
checkpointer is not installed), whether `spec/check_compliance.py` can evaluate
a provision draft (it takes an architecture spec today), and the cost and latency
of several model-backed calls per turn. Risks added: the main flow growing into
a catch-all (keep its job to gathering inputs, calling sub-flows and showing
cards), injection through sub-flow output (schema validation), and cost (call
on demand or at preflight).

## Amended 2026-12-24 (later): a smaller set
*Added before any code.* The four sub-flows above over-count. A separate agent
is justified only by a real reason; most of these concerns are a tool or a skill.

| Reason to split into a sub-agent | Applies here? |
|---|---|
| It needs different authority or tools than the main agent | Only the reviewer: it must never hold mutating tools |
| Independence from the agent that helped write the draft matters | Yes, for review |
| Its context is large or unrelated | Not yet; architecture documents later |
| It needs a different model or cost profile | Not decided |
| It is reused across flows | Yes, the reviewer |

| Concern | What it is | Built as |
|---|---|---|
| Compliance | Deterministic rules over the draft | Code, exposed as the `check_compliance` tool and run at preflight as a gate |
| Access and status | Read-only lookups of the actor's grants and requests | The `lookup_access` tool over existing projections |
| Security review | Judging the draft against reviewed guidance | The reviewer, skill `security-review-checklist` |
| Data protection | The same judgment with other guidance, and sometimes one question | The reviewer, another skill |
| Architecture review | A different input (an architecture spec) | A separate flow later; it may reuse the reviewer with its own skill |

The provisioning agent's tools are `update_draft`, `ask_user`,
`request_preflight`, `check_compliance`, `lookup_access` and
`consult_reviewer(skill, question)`. The reviewer takes a draft snapshot and a
question, runs in its own model context with no mutating tool, no script
execution and a step and token budget, and returns a schema-validated result of
findings with citations, open questions and an optional candidate patch. The
main agent treats that result as data. Candidate patches go through the same
validation as a user edit. Advice is labeled "advice, not authorization", and
with no curated source the reviewer says so.

**A typed message is a turn.** While a question is pending, a typed message in
the conversation goes to the provisioning agent and leaves the question
pending and answerable. Only a repeated answer to the same question is refused.
This reverses a rule added to `harness/ops_agent.py` on 2026-12-24, which
refuses any new message while a question is pending and would block a consult.

**How to decide the next split.** Write the golden conversations first and add
a sub-agent only when one shows a concrete problem: the main prompt or tool
list becoming unwieldy, a tool that needs different authority, a context that
grows too large, or a review that is not independent enough. Record the reason
in the design when it happens.

The reviewer is a plain model call and not a subgraph unless a test shows a
need, which avoids relying on interrupt behavior inside a subgraph that has not
been checked in this repo's LangGraph version.

## Amended 2026-12-25: called by the ops agent
The provision loop is one sub-agent in the ops agent's registry, with the
authority class `propose`. The ops agent passes it a draft snapshot and the
resolved context, it returns typed results, and it does not talk to the user
directly except through the ops agent's AG-UI/A2UI output. Conversation state,
the one-run rule, answer-once and the live re-check on resume belong to the ops
agent's state store (`build-ops-agent` section 2), not to this change.
