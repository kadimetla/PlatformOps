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
