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

