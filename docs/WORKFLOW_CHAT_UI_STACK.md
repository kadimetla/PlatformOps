## Status
Decision recorded 2026-12-20; **nothing adopted in `frontend/` on `main`
yet.** The choice is backed by a throwaway spike (branch
`spike/assistant-ui-agui`, uncommitted, in a scratchpad worktree that may
be cleared — the findings below are the durable record, not that
branch). Verification was a headless Node probe and a vitest/jsdom mount
of the real adapter against a fake-model dev server; **no real browser**
was used.

## Decision
| Layer | Choice | Why |
|---|---|---|
| Wire protocol | AG-UI (unchanged) | Backend already speaks it (`interaction/agui.py`, `transports/http.py`); it is the one boundary a TUI, web UI, or other client can share |
| Workflow UI (forms, selectors, review cards) | A2UI surfaces (unchanged) | Workflow-owned and typed; no workflow-specific React (`openspec/changes/build-workflow-chat-ui/design.md`) |
| Chat layer (thread, messages, composer, interrupts) | **assistant-ui** via `@assistant-ui/react-ag-ui` | AG-UI-native adapter with interrupt hooks; replaces the hand-built store in `frontend/src/lib/agui.ts` + `threadManager.ts` |
| Design system (buttons, rail, dialogs, theme) | **shadcn/ui** (+ Tailwind) | Copy-in components we own; one themed component set for Work, inbox, onboarding screens. **Not yet evaluated** — see Not verified |
| prompt-kit | Not adopted | Covers only input/message pieces that assistant-ui primitives + shadcn already cover |
| CopilotKit Runtime | Still not adopted | `WEB_CHAT_APP.md` Scope Decision stands; assistant-ui is a client library, not a runtime server |

**MCP stays server-side.** assistant-ui's MCP support is documented for the
AI SDK runtime (server route handler or `@assistant-ui/react-mcp`
browser connectors), not the AG-UI runtime. A browser-direct MCP
connector would also bypass the gateway boundary (session, CSRF, scope,
approval gate) and break the rule that no cloud credential or JWT
reaches the browser. MCP servers are called by LangGraph workflows
after approval (`docs/TERRAFORM_MCP_SERVER.md`); the browser only sees
results as AG-UI events and A2UI surfaces.

## Spike findings
Evidence is the unmodified backend (`/runs`) plus the adapter's own
source under `node_modules/@assistant-ui/react-ag-ui`.

| Question | Finding | Evidence |
|---|---|---|
| Interrupt shape accepted? | Yes. `RUN_FINISHED` with `outcome: {type: "interrupt", interrupts: [...]}` matches the adapter's `AgUiRunFinishedOutcome` | `interaction/agui.py:96-108`; adapter `runtime/types.ts:223` |
| Cookie + CSRF fetch usable? | Yes. `HttpAgent({fetch: browserFetch})` is accepted and authenticated requests succeed | `frontend/src/lib/browserSession.ts`; probe against fake backend |
| `a2ui.*` `CUSTOM` events? | **Dropped by the adapter** (parsed in `event-parser.ts:416`, consumed nowhere). Recoverable: `agent.subscribe({onCustomEvent})` on the same agent delivers them to our existing A2UI `MessageProcessor` | probe + jsdom mount rendered the card ("Input needed", choice buttons) |
| Pending interrupt visible to chat layer? | Yes, `useAgUiInterrupts()` returned 1 | jsdom mount |
| Card button resumes the run? | A new `POST /runs` and a new message followed the click, via `useAgUiSubmitInterruptResponses`. The fake model re-asked, so interrupt *clearing* was not observed | jsdom mount + server log |
| Assistant text appears? | **No.** `/runs` emits only `RUN_STARTED`, `CUSTOM a2ui.*`, `RUN_FINISHED` (`transports/http.py` `event_stream`); no `TEXT_MESSAGE_*`, so assistant bubbles are empty | probe: 0 assistant messages |
| Client version compatible? | **No.** App has `@ag-ui/client` 0.0.57; adapter needs ^1.0.3 (1.0.5). Types are not assignable across the two | `tsc` error; adapter README |

## Real vs. designed
| Item | State |
|---|---|
| AG-UI endpoints, A2UI surfaces, session auth | Real (on `main`) |
| assistant-ui chat shell in `frontend/` | Designed only (spike code is not on `main`) |
| shadcn/ui adoption | Designed only; not evaluated |
| Server `TEXT_MESSAGE_*` events | Designed only (required, see below) |
| `@ag-ui/client` ^1.0.3 upgrade | Designed only; known breakage `frontend/src/lib/agui.ts:274` (new `cancelled` outcome has no `interrupts`) |
| Clickable mockup | Real: `openspec/changes/build-workflow-chat-ui/mockup/shell.html` |

## Required changes if adopted
1. Upgrade `@ag-ui/client` to ^1.0.3; narrow the `cancelled` outcome at `agui.ts:274`.
2. Server emits a short `TEXT_MESSAGE_*` per run ("Input needed", "Routed to provision"). This also gives a TUI the same readable stream.
3. Feed A2UI from `agent.subscribe`; keep action name == interrupt id (`interaction/a2ui.py`), resumed through `useAgUiSubmitInterruptResponses`.
4. Retire `threadManager.ts` and most of `agui.ts`. `/commands` handling (`runCommand`) is not covered by the adapter and must be kept or re-homed.
5. Update `openspec/changes/build-workflow-chat-ui/design.md` and tasks (1.1, 1.2, 3.1).

## Not verified
- Real browser behavior, including the always-`Secure` session cookie on `http://localhost`.
- Multi-thread behavior and persistence. The adapter exposes a thread-list adapter type (`UseAgUiThreadListAdapter`); whether it can sit on `build-chat-conversations`' server-owned projections is open — conversation durability must stay server-side.
- shadcn/ui and Tailwind specifics (theming, registry, Tailwind version): no research done this session; confirm against current docs before adopting.
- Whether `/commands` (non-agent SSE) can be shown inside the assistant-ui thread.

## Sources
- [assistant-ui AG-UI runtime](https://www.assistant-ui.com/docs/runtimes/ag-ui) — package `@assistant-ui/react-ag-ui`, `HttpAgent` input
- [assistant-ui MCP](https://www.assistant-ui.com/docs/tools/mcp), [user-managed MCP](https://www.assistant-ui.com/docs/tools/user-managed-mcp) — AI SDK runtime only
- [Assistant-UI alternatives (third-party comparison)](https://designrevision.com/alternatives/assistant-ui) — prompt-kit characterization; vendor-adjacent, treat as approximate
- `@assistant-ui/react-ag-ui@0.1.17` README and source (read locally from the installed package)

## How this relates to the existing docs
Refines [WEB_CHAT_APP.md](WEB_CHAT_APP.md)'s Scope Decision (AG-UI +
A2UI directly, no CopilotKit Runtime): that still holds; this adds a
client chat library on top. Extends [TRANSPORTS.md](TRANSPORTS.md) and
[INTERACTION_LAYER.md](INTERACTION_LAYER.md) without changing the
protocol. The UI shape itself lives in
`openspec/changes/build-workflow-chat-ui/` (design + the
[mockup](../openspec/changes/build-workflow-chat-ui/mockup/shell.html));
this doc only fixes the libraries. Indexed from
[HARNESS_DESIGN.md](HARNESS_DESIGN.md).
