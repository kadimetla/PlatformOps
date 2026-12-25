# Proposal

## Why

The current browser frontend proves AG-UI/A2UI transport but is not yet a
usable workspace for multiple PlatformOps workflows.

## What Changes

- Build a centered conversation workspace with a compact navigation rail and
  persistent bottom composer.
- Present workflow context, identity state, and workflow-owned typed surfaces.
- Add a role-aware Work entry point and an architecture-review presentation
  path without creating a second approval mechanism.
- Present server-projected work queues while reserving durable work-item
  storage and workflow authorization for `build-work-items`.

## Non-Goals

No cloud execution, client-side authorization, raw workflow JSON, browser JWT
access, generic workflow renderer that can invoke arbitrary actions, or a new
approval mechanism.

## Impact and dependencies
*Amended 2026-12-23. The original text above is unchanged.*

- **Depends on (not yet built):** `build-chat-workflow-context` (workflow-run
  and context metadata), `build-chat-conversations` (server-owned
  conversations), `build-context-and-settings` (context crumb projection) and
  `build-work-items` (Work queues). The shell may ship first with those parts
  showing an explicit unavailable state, never locally derived data.
- **Real login first:** a browser can only be served end to end after
  `compose-browser-gateway-app`; until then the UI is verified with a mock
  transport only, and no development login route is added to `main`
  (`docs/ROADMAP.md`).
- **Stack:** assistant-ui over the existing AG-UI/A2UI protocol, with shadcn/ui
  as the design system (`docs/WORKFLOW_CHAT_UI_STACK.md`). The spec below stays
  library-neutral.
- **Intake:** the chat shows the outcome of intake routing and offered
  choices through existing typed surfaces (`build-intake-request-catalog`).
  It never shows scores, thresholds or model diagnostics.

## Scenarios this change must make work
*Amended 2026-12-23. The spec gained requirements 6-13 and three scenarios on existing requirements after a spec-versus-tasks review; the original requirements keep their wording.* The scenario-driven mock `mockup/flows.html` plays each
one; every scenario names the requirements it exercises and the milestone it
belongs to.

| Scenario | Slice |
|---|---|
| Guest opens chat and signs in, returning to the conversation | First slice |
| A clear request routes to provision; environment selection; honest "no authorized target" | First slice |
| Ambiguous request offers choices; typo tolerance; out-of-scope and instruction-bearing text | First slice |
| Connection loss, session expiry with a kept draft, unknown surface, double submit | First slice |
| A preflight plan card for an authorized target | Waits on grants (`unify-resource-scope-model`) |
| A second person reviews and approves; the requester cannot approve their own | Review loop (M2) |
| Architecture review findings with citations, non-mutating | Breadth (M4) |

## Amended 2026-12-24: capability picker
*The text above is kept as written. This section records the decision that
chat starts from a choice of what to work on; where it conflicts with the text
above, this section wins.*

- The composer gains a **capability picker**: a dropdown beside the text box,
  grouped by category, each item with a short description and a status. A person
  chooses what to work on and then chats. Free text with nothing chosen still
  works through the existing intake. The list and the selection are specified
  in `build-capability-picker`; this change owns how they are shown.
- **One conversation, one flow.** A conversation is bound to the flow chosen
  first. Security, compliance and data-protection questions are answered by
  sub-flows inside it (`build-guided-provision-conversation`) and shown as
  cited advice or as a gate result, labeled as such. Choosing a different flow
  offers a new conversation and leaves the current one unchanged.
- **Intake, as referenced above:** `build-intake-request-catalog` is parked.
  "Offered choices" and "suggest band" now mean the existing clarification that
  offers the three intents, rendered through the same selector surface. The
  rule that no score or diagnostic is ever shown is unchanged.
- **Mocks:** `mockup/flows.html` now has ten scenarios. Added: pick then chat,
  a security, compliance and data-protection question mid-provisioning, and a
  guest sees only public capabilities. Existing notes that described the matcher were corrected.
- **Spec and tasks:** requirements 14 to 16 and tasks 1.6, 3.7 and 3.8 are new;
  tasks 3.5 and 5.4 carry amendment notes.

| Scenario | Slice |
|---|---|
| Pick what to work on, then chat (selector for the environment, a form for the missing field, honest "no authorized target") | First slice |
| A security, compliance and data-protection question mid-provisioning is answered by sub-flows without losing the pending question | First slice |
| A guest sees only public capabilities | First slice |

## Amended 2026-12-25: the picker is parked, the transport is WebSocket
*The sections above are kept as written; this one wins where they conflict.*
- **No picker for now.** A person describes the work in the composer and the
  ops agent (`build-ops-agent`) routes it to a sub-agent or tool. The capability
  picker requirement is removed from the spec and task 1.6 is parked;
  `build-capability-picker` is parked. A starter or "what can you do" list may
  return later if discoverability needs it.
- **One thread, one ops agent.** The “stays on one flow” requirement is now “a
  conversation is one thread with one ops agent”. Questions raised during the
  work are answered inside it, and the user starts independent work with New
  conversation. Sub-flow results are tool and sub-agent results, labeled as
  advice or as a gate.
- **Transport.** The browser connects over a WebSocket carrying AG-UI events
  (`build-ops-agent` section 6). Task 0.3 builds a custom agent over `/ws`.
  The HTTP stream stays for the CLI, the terminal client and tests.
- **Mock.** `mockup/flows.html` still shows the picker in two scenarios; they
  show a parked direction and are not updated here.
