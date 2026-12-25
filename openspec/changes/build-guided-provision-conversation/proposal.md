## Why
The provision workflow collects input in one shot: two model calls, one to
select a profile and one to extract a typed request
(`workflows/provision/nodes.py`), with a clarification when something is
missing. Real requests arrive as a conversation ("put the docs site in the
docs project, with the usual CDN"), and the browser chat and the TUI need a
guided, multi-turn way to turn that into a complete typed request.

`build-provision-flow` already fixes the authority boundary: graph decisions
are deterministic Python, an optional LLM may only collect typed input or
explain outcomes, and a correction after a plan is sealed creates a new
revision. What is missing is the conversation layer itself: a multi-turn loop,
the tools the model may use, a way to ask for missing fields, and a way to give
the model reviewed procedural guidance (skills) without giving it authority.

## What Changes
- Add a **guided provision conversation**: an optional LLM updates a
  server-owned, unsealed draft through allow-listed draft tools. Code validates
  every patch against the selected profile's typed request schema, decides
  completeness, and asks each missing field through a form card generated from
  that schema.
- Keep the **plan deterministic**. The conversation requests the existing typed
  preflight and plan sealing from the finished draft. The model never proposes
  tasks, resource types, provider bindings or a plan.
- Add a **workflow skill loader**: reviewed `SKILL.md` files, allow-listed per
  stage, progressive disclosure, read-only and confined references, no script
  execution, and the skill name and content hash recorded for audit.
- Add a `provision-intake` skill (how to gather inputs for each profile) and
  decide the fate of `skills/provision-infra`, whose current text tells an agent
  to call mutating MCP tools and so contradicts the gateway design.
- Bound each run (steps, tokens, one active run per conversation) and record an
  audit trail of tool calls, validations and loaded skills.

## Capabilities
### New Capabilities
- `guided-provision-conversation`: the draft, the draft tools, form-card gap
  filling, the preflight request, run bounds, and the audit trail.
- `workflow-skill-loading`: how skills are discovered, exposed, read and
  recorded.

### Modified Capabilities
- None. `provision-workflow` (in `build-provision-flow`) is unchanged: it still
  owns context resolution, sealing, approval, execution and revisions.

## Impact
- New code: a provision conversation module (draft, tools, loop) beside
  `workflows/provision/`, a skill loader, a `harness/core.py` entry that runs
  the loop and streams its events, form cards through `interaction/a2ui.py`,
  and `skills/provision-intake/`.
- No change to gateway authorization, plan or approval digests, the approval
  graph, or execution.
- Depends on: `build-provision-flow` tasks 3.5 and 3.6 for post-seal
  corrections; `compose-browser-gateway-app` and `unify-resource-scope-model`
  before a browser user has any authorized target (until then the honest
  outcome is "no authorized target"); `build-workflow-chat-ui` to render the
  form cards and plan card.
- Out of scope: the executor, the reviewer inbox, a model composing units from
  a registry (that would amend `build-provision-flow`'s deterministic-plan
  rule), additional deployment profiles, the capability dropdown, the intake
  request matcher (parked in `build-intake-request-catalog`), and any trial
  against a real model, which needs credentials.

## Open questions
- Which model, and is a reasoning model needed at all? With one fixed profile
  the model only extracts inputs and asks questions, so a cheaper model may
  suffice. A stronger model pays off only if plans are later composed.
- The bound on validation retries, and the step and token budgets.
- Whether the existing one-shot extraction path stays for the explicit
  `/provision` command.
- How the UI offers a context switch when the user asks for another
  environment.

## Amended 2026-12-24: entry point and sub-flows
The capability picker is specified in `build-capability-picker`. This
conversation starts when a run carries a valid `capabilityId` for provisioning,
or when the existing intake resolves the `provision` route from free text. The
"capability dropdown" listed as out of scope above refers to that change.

**Provisioning owns its sub-flows.** Questions that arise during a provisioning
request, such as security, compliance and data protection, are answered inside
the same conversation by **sub-flows** called with a snapshot of the draft, not
by switching to another capability. A switch would lose the draft the answer
depends on. The sub-flows are bounded, typed and read-only: they return
findings with citations, open questions and candidate patches, and they never
approve, apply or change the draft directly. Compliance is deterministic code
and acts as a gate at preflight; security and data protection are advisory.
A different flow selected in the picker starts a new conversation.

## Amended 2026-12-24 (later): a smaller set
*Replaces the four-sub-flow list in the amendment above; that text is kept.*
Not every concern needs its own agent, and each one adds a model call,
latency, an injection surface and a larger test matrix. The set is now:
- **One provisioning agent** with tools for the draft, the form questions and
  preflight.
- **`check_compliance`**: deterministic code over the draft, a gate that blocks
  preflight. It is a tool, not an agent, and uses no model.
- **`lookup_access`**: read-only answers about the actor's own access and
  requests from existing projections. A tool, not an agent.
- **One reviewer sub-agent**, read-only, in its own context. It takes a draft
  snapshot and a skill name (security and data protection first) and returns
  validated findings with citations. This is the one place an independent
  second look earns a model call.
A further split is made only when a test or a real conversation shows a
concrete reason: different authority or tools, a need for independence, a large
or unrelated context, a different model or cost, or reuse across flows.

## Amended 2026-12-25: this is the provision sub-agent's spec
*Supersedes the entry-point wording in the 2026-12-24 amendments; their text is
kept.* `build-ops-agent` now owns the conversation: one ops agent, one thread,
one draft, one active run. The provisioning conversation specified here becomes
a **sub-agent the ops agent calls**, not a capability reached through a picker,
and the ops agent routes to it from the user's request, so "a run that carries
a valid `capabilityId`" no longer describes the entry. What stays unchanged:
the typed draft, validated patches, completeness by code with form cards,
preflight, sealing and corrections, skills per stage, and the two tools and one
reviewer from the smaller set. `check_compliance` and `lookup_access` are
registered in the ops agent's tool registry (`build-ops-agent` section 4), and
the reviewer is a sub-agent with the same authority class (`advise`).
Authority is unchanged: this sub-agent has `propose` only, and nothing here
applies, seals or executes without the existing approval gate.
