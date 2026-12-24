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
