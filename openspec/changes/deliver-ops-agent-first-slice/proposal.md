## Why
Everything so far is tested in pieces: the registry and loop with a scripted
model, the router in a test client, a login that does not yet exist in the
browser. Nothing proves that a person can sign in, talk to the LLM-driven ops
agent, and have it call the provision sub-agent through the gateway. The web
app today returns 401 on every call because nothing sets the CSRF proof, and the
agent loop (`build-ops-agent` 1.1, 1.2) is not connected to `transports/http.py`.

This change delivers one thin vertical slice, end to end, in small steps, each
ending in something that can be shown or tested: sign in, say what you want,
answer the agent's question, see an honest outcome. It adds no new capability of
its own; it composes pieces that other changes specify, and it is the first time
they run together.

## What Changes
- Wire the **ops agent loop** into the gateway behind an explicit setting that is
  **off by default**; with it off, today's behavior is unchanged.
- Add the **`provision` tool** as the first registry entry (`build-ops-agent` 1.5)
  and connect a question from it to the existing pending-question path, so the
  web UI's current form card and answer flow keep working.
- Serve the gateway with **real login**: the minimal path from
  `compose-browser-gateway-app` (settings, factory, confirmation endpoints,
  console mail adapter) plus the frontend confirmation page. **No unauthenticated
  login route is added to the repository.**
- Define the **model contract** for a real trial: any model reachable through the
  existing `PLATFORMOPS_MODEL` and `PLATFORMOPS_LITELLM_API_BASE` settings that
  supports tool calling.
- Prove the slice with a **recorded conversation** and a browser-flow test over a
  mock transport, then a manual trial with a real model.

## Non-Goals
- The WebSocket transport (`build-ops-agent` section 6): this slice uses the
  existing HTTP stream.
- The new shell, assistant-ui and the mock's other scenarios
  (`build-workflow-chat-ui`): the slice uses the current web app.
- Reviewer, `check_compliance`, `lookup_access`, the state store and the live
  re-check on every tool call: later steps of `build-ops-agent`.
- A preflight plan card: it waits on grants (`unify-resource-scope-model`).
- Live cloud execution, approval and the review loop.

## Capabilities

### New Capabilities
- `ops-agent-first-slice`: the end-to-end behavior of the first slice: agent
  mode off by default, real sign-in with no bypass, the agent routing a request
  to provision, an answered question resuming it, honest outcomes, bounded and
  fail-closed behavior visible to the user, and a recorded proof.

### Modified Capabilities
None.

## Impact
- `transports/http.py` and `harness/` gain an agent mode; `harness/` gains the
  `provision` tool entry; a settings object and a `uvicorn --factory` entry
  point come from `compose-browser-gateway-app`.
- The frontend gains a login-confirmation page and sets the CSRF proof from it.
- Depends on: `build-ops-agent` 1.3, 1.4, 1.5 (budgets, fail-closed, `provision`
  tool); `compose-browser-gateway-app` 1.1, 1.2, 2.1, 3.1, 3.2, 3b.1;
  `build-chat-workflow-context` 3.8 (the page); a PostgreSQL development
  database (`deploy/platformops-postgres/README.md`). If the database is too
  heavy for a first trial, an in-memory local profile is a design question
  below, not an assumption. *(Amended 2026-12-25: decided: PostgreSQL for local and
  production, so there is no in-memory profile.)*
- Out of scope here and owned elsewhere: the state store, the WebSocket
  transport, the reviewer and the other tools.

## Open questions
- Is an explicit in-memory local profile acceptable for the first trial, or must
  the slice run on PostgreSQL from the start? An in-memory profile would need
  its own refusal to start in production, and it is not specified anywhere yet.
  *(Amended 2026-12-25: answered: PostgreSQL from the start, using `deploy/platformops-postgres`;
  the served app has no in-memory profile.)*
- Which real model, and who supplies credentials. No model setting is present in
  this environment, so the real-model trial is manual and not part of CI.
- How a user registers before first sign-in (`/login` command and registration
  already exist; the first-user bootstrap does not).
- Whether the first slice shows the agent's text only or also its tool calls;
  the existing text and card output is assumed.
