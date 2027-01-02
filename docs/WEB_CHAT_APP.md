## Status
Real, Milestone 1. `interaction/a2ui.py`, `transports/http.py`, and
`interaction/agui.py`'s `platformops_event_to_run_finished` are real code
(`openspec/changes/build-agui-a2ui-transport/`), backed by tests and a
real running smoke test (uvicorn + Vite dev server + curl through the
proxy). `frontend/` is real, `npm install`/`tsc -b`/`npm run build` all
verified clean against the actually-installed `@ag-ui/client`/
`@a2ui/react`/`@a2ui/web_core` packages -- but no browser ever rendered
it in the environment this was built in (no browser available), so
in-browser rendering is the one remaining manual verification step.

**Corrected 2026-08-07 (review pass)**: a review of the first version of
this milestone found five real gaps, all fixed in place, not left as
follow-ups: (1) A2UI rendered clickable approval verdict buttons the
backend could never actually resolve (no `resume_approval` exists) --
approval events now render message-only; (2) resume didn't validate
`interruptId` or actor identity, so any resume for a known thread would
succeed regardless of which interrupt or which actor it claimed --
`harness/core.py`'s `_pending_intake` now stores both and
`resume_clarification` verifies them before consuming the pending entry;
(3) the A2UI button-click handler had no in-flight guard and dropped
errors via `void` -- `frontend/src/lib/agui.ts` now owns a shared
`isSubmitting` guard between text-send and button actions, and surfaces
errors into a log instead of swallowing them; (4) the chat had no
conversation transcript -- `App.tsx` now renders one, built from the
same log; (6) `frontend/`'s Node requirement wasn't enforced without
Volta active -- `package.json` gained an `engines` field, a `.nvmrc`,
and a `frontend/README.md`. (5), the local-dev-only session model, was
already a documented Non-Goal, reinforced with a stronger docstring note
in `transports/http.py`. See `openspec/changes/build-agui-a2ui-transport/design.md`'s
matching correction section for the full reasoning per fix.

**Corrected 2026-10-01 by `openspec/changes/archive/2026-10-01-unify-browser-agui-control-plane/`**: the file-session model
described below (status paragraph, Session Handling, the smoke test) is
superseded. `transports/http.py` no longer reads `PLATFORMOPS_SESSION_PATH`
or any CLI session file; browser requests authenticate with an HttpOnly
session cookie + same-origin + CSRF proof, and the runtime actor comes from
an injected resolver. The history below is kept as the reason the first
slice looked the way it did.

## Real vs. Designed
| Area | Status |
|---|---|
| `interaction/a2ui.py` (A2UI message building) | Real, tested against the real `@a2ui/web_core` wire schema |
| `interaction/agui.py`'s `platformops_event_to_run_finished` | Real, tested |
| `transports/http.py` (`GET /info`, `POST /runs`) | Real, tested. *Corrected 2026-10-01:* browser-session cookie + CSRF auth and injected `BrowserRuntimeActorResolver`; no file session. No module-level `app` -- the caller composes `create_app(model, authenticator, actor_resolver, command_router=None)` |
| `transports/http.py` `POST /commands` | Real, tested. Typed action -> `ControlPlaneCommandRouter` as the cookie principal -> A2UI outcome; authority-bearing payload keys rejected with 400 |
| Onboarding-review A2UI surfaces (`interaction/a2ui.py`) | Real, tested; rendered only from allow-listed projections |
| `frontend/src/lib/browserSession.ts` | Real; same-origin credentials + in-memory CSRF proof, never persisted |
| Production composition of authenticator / resolver / router | **Not implemented** -- tests build them in memory; `uvicorn transports.http:app` no longer exists *Corrected 2026-12-29 by `deliver-ops-agent-first-slice`:* the local composition now exists, `transports/gateway_app.py` served with `uvicorn --factory`, on PostgreSQL (see "Run it locally"). The production key provider and SMTP delivery are still not built. |
| Frontend acquisition of the CSRF proof (login-confirmation page) | **Not implemented** -- nothing calls `setCsrfProof` yet; browser calls 401 until it does *Corrected 2026-12-29:* the confirmation page exists (`src/components/ConfirmLogin.tsx`, mounted by `src/main.tsx` at `/login`; logic in `src/lib/confirmation.ts`) and calls `setCsrfProof`; it is tested over a mock `fetch` and was not seen in a browser. |
| `frontend/` (Vite + React + `@ag-ui/client` + `@a2ui/react`) | Real, compiles and builds clean; not yet verified in an actual browser |
| Browser-based OIDC login | Not implemented as a UI. *Corrected 2026-10-01:* the server side (session issuance, cookie, CSRF) exists; it no longer reuses `platformops login`'s on-disk session file |
| Approval-gate / execution UI | Not implemented -- no real workflow exists to route `provision`/`inquiry` into yet |
| CopilotKit Node Runtime / chat chrome | Not implemented, deliberately deferred (see Scope Decision below) |
| Multi-user session routing | Not implemented, deliberately deferred |

## Scope Decision: AG-UI + A2UI directly, no CopilotKit Runtime
The ask was AG-UI + A2UI with dynamic rendering from day one -- not
CopilotKit specifically. CopilotKit's chat chrome and Node Runtime sit
*on top of* AG-UI, not as part of the protocol itself. For this
milestone, `frontend/` uses `@ag-ui/client`'s `HttpAgent` directly
against `transports/http.py`, with `@a2ui/react`'s built-in
`basicCatalog` for dynamic rendering -- no CopilotKit Runtime, no
Next.js, no `selfManagedAgents` proxy layer. Reasons:
- A second unverified integration surface (CopilotKit Runtime's own
  `/info` discovery contract and SSE-proxying behavior) stacked on an
  already-new hand-verified AG-UI/A2UI backend buys nothing for M1 --
  nothing here needs CopilotKit's action system or provider abstraction.
- Avoids the Node-version problem entirely: this machine's system Node
  is v16.20.2 (too old for modern React tooling); `frontend/`'s own
  `volta pin node@22.23.1 npm@11.12.0` (in `frontend/package.json`)
  scopes a newer Node to that directory only, with no second Node
  process needed for a Runtime.
- CopilotKit's chat chrome can be layered on later without touching
  `transports/http.py` at all -- that decoupling is the point of AG-UI
  being transport-agnostic in the first place.

> **Note 2026-12-20 -- extended by
> [WORKFLOW_CHAT_UI_STACK.md](WORKFLOW_CHAT_UI_STACK.md).** The decision
> above (no CopilotKit Runtime, AG-UI + A2UI directly) still holds. The
> hand-built chat store in `frontend/` is now planned to give way to
> assistant-ui's AG-UI adapter (a client library, not a runtime server);
> see that doc for the spike findings and required changes.

## Verified Wire Shapes
Two corrections were made mid-session after inspecting the actually
installed npm packages' real type declarations/Zod schemas/example
fixtures, rather than trusting prose documentation alone -- both are
already reflected in the shipped code, recorded here for the trail:

**AG-UI's `RunFinishedEvent`** (`ag_ui.core`, confirmed via the
installed package's Pydantic `model_fields`): the success outcome's
`result` payload sits on the event itself, not nested under `outcome` --
`RunFinishedSuccessOutcome` carries only `type`.
```json
{"type": "RUN_FINISHED", "threadId": "...", "runId": "...",
 "result": {"intent": "compliance_check", "route": "compliance_check"},
 "outcome": {"type": "success"}}
```
The interrupt case matches what `interaction/agui.py` already built
before this change:
```json
{"type": "RUN_FINISHED", "threadId": "...", "runId": "...",
 "outcome": {"type": "interrupt", "interrupts": [{"id": "...", "reason": "clarification.required", ...}]}}
```

**A2UI's v0.9 message envelope** (`@a2ui/web_core`, confirmed via its
installed `CreateSurfaceMessageSchema`/`UpdateComponentsMessageSchema`
Zod schemas and its own `00_interactive-button.json` example fixture):
a sibling `version` field with the message kind as a key, not a `type`
field:
```json
{"version": "v0.9", "createSurface": {"surfaceId": "...", "catalogId": "https://a2ui.org/specification/v0_9/catalogs/basic/catalog.json"}}
{"version": "v0.9", "updateComponents": {"surfaceId": "...", "components": [
  {"id": "root", "component": "Column", "children": ["message", "choice-provision"]},
  {"id": "message", "component": "Text", "text": "Which workflow?"},
  {"id": "choice-provision-label", "component": "Text", "text": "provision"},
  {"id": "choice-provision", "component": "Button", "child": "choice-provision-label",
   "action": {"event": {"name": "<interrupt id>", "context": {"selected_choice": "provision"}}}}
]}}
```
Two shape details that don't match a naive reading of the spec prose:
`Button` has no `text` prop (`child` references a sibling `Text`
component's `id` instead), and `Button.action` is
`{"event": {"name", "context"}}`, not a bare `{"name", "context"}`.

**A2UI client action report** (`@a2ui/web_core`'s
`A2uiClientActionSchema`): `{"name": "...", "surfaceId": "...",
"sourceComponentId": "...", "timestamp": "...", "context": {...}}` --
`name` in `interaction/a2ui.py`'s output is always set to the surface's
own id, which is the wrapped `HITLEvent.event_id`, which is also the AG-UI
`Interrupt.id` (`interaction/agui.py`'s `hitl_event_to_interrupt` sets
`"id": event.event_id`). One id ties a Button click back to exactly the
interrupt it should resume, with no separate id-mapping table needed on
either side.

**`@ag-ui/client`'s `HttpAgent`** already implements the pending-interrupt
tracking `transports/remote_tui.py`'s `RemoteTUIState`/`observe_agui_event`
were hand-built to prove out for a future client:
`agent.pendingInterrupts: Interrupt[]` populates on a `RUN_FINISHED`
interrupt outcome and clears on the next successful run, and
`buildResumeArray(interrupts, responses)` builds a spec-correct
`resume[]` array. `frontend/src/lib/agui.ts` uses both directly --
no second hand-rolled protocol-state layer was needed in TypeScript.

## Endpoint Shape
```text
GET  /info    AG-UI/client discovery
POST /runs    one endpoint for both a new turn (messages) and a
              clarification resume (resume) -- matching AG-UI's own
              convention, already proven by transports/remote_tui.py's
              build_user_run_input/build_resume_run_input
```
`request_id` (the `PlatformOpsHarness` contract) is AG-UI's `threadId`;
`runId` only tags SSE frames and never reaches the harness.

## Run it locally
**Added 2026-12-29 by `deliver-ops-agent-first-slice` (tasks 5.3, 3.x, 4.x).** These steps were followed on a real
stack (Postgres in Docker, `uvicorn --factory`, Vite, `curl` through the Vite proxy) and reached a signed-in
`/runs` call. They were not followed in a browser.

```sh
# 1. The database (PostgreSQL is required locally too; see deploy/platformops-postgres/README.md)
export PLATFORMOPS_POSTGRES_PASSWORD='choose-a-local-secret'
docker compose -f deploy/platformops-postgres/docker-compose.yml up -d
export PLATFORMOPS_DATABASE_URL='postgresql://platformops:choose-a-local-secret@localhost:5432/platformops_dev'

# 2. Settings. The browser origin must match the address in your browser bar exactly.
export PLATFORMOPS_BROWSER_ORIGIN='http://localhost:5173'
for v in PLATFORMOPS_CSRF_HMAC_KEY PLATFORMOPS_REGISTRATION_HMAC_KEY PLATFORMOPS_BROWSER_SESSION_LOCAL_SIGNING_KEY; do
  export $v="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
done
export PLATFORMOPS_AGENT_MODE=true      # off by default; on means the ops agent owns the conversation

# 3. Create the tables, then serve the gateway on port 8000 (the Vite proxy expects it there)
python -m transports.gateway_app migrate
uvicorn --factory transports.gateway_app:create_gateway_app --port 8000

# 4. In a second terminal, start the frontend on port 5173
cd frontend && npm install && npm run dev
```

*Corrected 2026-12-30:* the emailed-link sign-in below is a development stand-in, not the intended user journey. The intended one is a device-code SSO sign-in with access derived from the person's own IAM; see [OPS_AGENT_USER_JOURNEY.md](OPS_AGENT_USER_JOURNEY.md).

**Sign in.** There is no sign-in form yet (the in-chat login surface is `build-chat-workflow-context` 3.7, open),
so request the link with one call, through the Vite proxy so the Origin matches:

```sh
curl -s -X POST http://localhost:5173/commands -H 'Origin: http://localhost:5173' \
  -H 'Content-Type: application/json' \
  -d '{"threadId":"t1","runId":"r1","command":"/login","payload":{"email":"you@example.com"}}'
```

The console adapter prints the link on the **gateway's stderr**, as `http://localhost:5173/login#token=...`. Open
that link in the browser. The page removes the token from the address bar, confirms it, keeps the CSRF proof in
memory only, and then shows the chat at `/`. A reload drops the proof, so you need a fresh link. A first confirmation for a new email creates the
account; no seeding step exists. The console adapter refuses `PLATFORMOPS_ENVIRONMENT=production`.

**What to expect, honestly**
- **No model set:** the default model has no credentials here, so a chat message ends with "I could not get an answer
  from the model just now. Please try again." That is the model-error path working, and it was seen on the real stack.
  Set `PLATFORMOPS_MODEL` (and `PLATFORMOPS_LITELLM_API_BASE` if you use a proxy) with credentials from your own
  environment to go further. Never put a key in a file in the repo.
- **With a model:** a new account has no execution grant, so a provisioning request ends with "target not found or
  not accessible" and no plan or approval. Nothing mints a grant yet, so the full hostname-question conversation
  cannot yet be run end to end by a real user; the scripted version is recorded in
  `tests/transports/fixtures/agent_provision_conversation.json` and replayed by `frontend/tests/chatFlow.test.mjs`.
- **A session lasts 15 minutes.** After that, or after a reload, the chat says the session has ended; request and open
  a new link.
- **Not built:** SMTP delivery, the production key provider, an in-chat sign-in form, the WebSocket transport.

## Chat about your own cloud, no gateway
**Added 2026-12-31 by `build-local-first-ops-agent`.** Read-only, in a terminal. No database, gateway or
PlatformOps sign-in. It uses the sign-in of the cloud's own command line.

```sh
# The first run asks for your OpenAI key (hidden) and saves it in ~/.config/platformops/llm.env.
uv run python -m transports.cli chat --cloud azure --subscription "<name or id>"
uv run python -m transports.cli chat --cloud gcp   --project "<project id>"
uv run python -m transports.cli chat --cloud aws   --profile "<profile>"     # needs the AWS CLI
```

**In the web page** instead of the terminal: build the page once (`cd frontend && npm install && npm run
build`), then run the same command with `web` in place of `chat` and open the printed link. It serves this
machine only, and the link's one-time token is kept in the page's memory, so a reload needs the link again.
Sign in to the cloud in a terminal first. The page takes `/help`, `/who`, `/tools` and `/run <tool>`, which need no model; there is no shell. `/accounts <cloud>` lists subscriptions, projects or profiles, and `/use <cloud> <name>` switches this conversation to one; only a typed command switches, never the model. The page's "Target" field is ignored here. Conversations are not
shared with the terminal and are gone when the command stops. Design: [LOCAL_HARNESS_DESIGN.md](LOCAL_HARNESS_DESIGN.md).

**Desktop window (trial, 2026-12-31 design, built 2027-01-01):** `uv sync --all-extras` once, then the same
command with `app` in place of `chat`. A window opens and the terminal chat runs in the same shell; the two
keep separate conversations. `/quit` closes both. Tried on WSL2 with the Qt backend; not on Windows, macOS
or a Linux desktop.

In the terminal chat, type `/login` to sign in to the cloud, `/tools` to list what the agent can do, `/run <tool>` to run one
without a model, `/quit` to leave. `PLATFORMOPS_MODEL` picks another model. Your messages and the tool
results, including resource names, go to the model provider. The tools only read, however much your cloud
sign-in allows.

| Part | State |
|---|---|
| Identity and listing on Azure | Run against a real subscription 2026-12-31, without a model |
| GCP | Run against a real project; its sign-in had expired, so nothing was listed |
| AWS | Tested with a fake only; the CLI is not installed here |
| A real model choosing tools | Not yet run (task 4.1) |
| `/login` | Tested with a fake only |

## Session Handling
**Corrected 2026-10-01 by `openspec/changes/archive/2026-10-01-unify-browser-agui-control-plane/`** -- **current behavior:**
`POST /runs` and `POST /commands` run `browser_mutation_principal_dependency`
(`transports/browser_auth.py`): session cookie, same `Origin`, and
`x-csrf-proof` must all validate or the request is a 401 before any workflow
or model starts. The resulting `ValidatedPrincipal` (issuer, subject only) is
passed to an injected `BrowserRuntimeActorResolver`
(`gateway/browser_runtime_actor.py`), which returns the server-owned runtime
actor; no resolved actor is a 403. Empty execution grants are valid and fail
closed for provisioning -- nothing mints one. The harness still takes an
`ActorSession`, so `transports/http.py` wraps the resolved actor in a
5-minute per-request one that is never persisted. The CSRF proof lives in
browser memory only (`frontend/src/lib/browserSession.ts`).

**Transport:** HTTP request + SSE response is the unified browser transport
for chat (`/runs`), A2UI/HITL resume (`/runs` with `resume`), and typed
control-plane actions (`/commands`). WebSocket is a future optimization, not
required by any of these.

*Original first-slice text (superseded):*
Single-user/local-dev only for this milestone: no browser-based OIDC
login exists. `platformops login` (unchanged, `transports/cli.py`)
still runs in a terminal and writes `.platformops/session.json`;
`transports/http.py` reads that same file fresh on every request via
`PLATFORMOPS_SESSION_PATH` (same env convention as `transports/cli.py`).
Missing or expired session returns 401 before `PlatformOpsHarness` is
ever called.

## Model Provider
`transports/http.py` is the first place in the repo that actually
constructs a model provider -- `workflows/intake/graph.py` and
`harness/core.py` both deliberately refuse to, by design, so a transport
that genuinely needs one is where that decision belongs.
`langchain-litellm`'s `ChatLiteLLM`, with the provider selected by the
`PLATFORMOPS_MODEL` identifier. The default is `openai/gpt-4o-mini`; LiteLLM
model prefixes select other providers, for example `anthropic/...`,
`ollama/...`, or an OpenAI-compatible local endpoint. Set
`PLATFORMOPS_LITELLM_API_BASE` when the selected provider needs a custom base
URL. The old `PLATFORMOPS_ANTHROPIC_MODEL` variable remains a compatibility
fallback and is translated to an `anthropic/...` identifier.

Provider credentials stay in the process environment (`OPENAI_API_KEY`,
`ANTHROPIC_API_KEY`, or the provider's equivalent) and are never put into
LangGraph state, events, or generated artifacts. Model construction does not
make a provider request; the first real `.ainvoke()` does. Therefore importing
`transports.http` and running its tests do not require a live provider key.
The selected model must support the tool-calling behavior required by intake.

## Verification Performed
- `.venv/bin/python -m pytest tests/interaction/ tests/transports/ -q`
  -- passes, zero real model credentials anywhere.
- `npm install && npx tsc -b && npm run build` in `frontend/` -- clean,
  against the real installed `@ag-ui/client`/`@a2ui/react`/
  `@a2ui/web_core` packages.
- *(Superseded 2026-10-01 -- `transports.http:app` no longer exists; the
  file-session smoke test cannot be rerun as written.)* A real running smoke test: `uvicorn transports.http:app` (port 8000)
  + `npm run dev` (Vite, port 5173, proxying `/runs`/`/info` to 8000) +
  `curl` a Tier-2-prefixed message (`"compliance_check: ..."`, zero model
  calls) through the Vite proxy -- confirmed real `RUN_STARTED` ->
  `CUSTOM` (`a2ui.createSurface`/`a2ui.updateComponents`) -> `RUN_FINISHED`
  frames end to end.
- **Not performed**: an actual browser rendering `frontend/`'s UI and a
  real Tier-3 (LLM-backed) clarification round-trip with a live provider
  credential -- this environment has no browser and no key configured. Both
  remain manual acceptance steps before this milestone is considered fully
  proven end-to-end.

## Sources
- [AG-UI: Introduction](https://docs.ag-ui.com/introduction), [Events](https://docs.ag-ui.com/concepts/events), [Interrupts](https://docs.ag-ui.com/concepts/interrupts)
- [A2UI](https://a2ui.org/), [renderer ecosystem](https://a2ui.org/ecosystem/renderers/), [v0.9.1 specification](https://a2ui.org/specification/v0.9.1-a2ui/)
- [LiteLLM](https://docs.litellm.ai/), [LangChain LiteLLM integration](https://docs.langchain.com/oss/python/integrations/providers/litellm)
- [CopilotKit: AG-UI introduction](https://docs.copilotkit.ai/ag-ui/introduction), [self-managed agents](https://docs.copilotkit.ai/backend/self-managed-agents), [connecting a custom AG-UI backend](https://docs.copilotkit.ai/backend/ag-ui)
- [`ag-ui-protocol` on PyPI](https://pypi.org/project/ag-ui-protocol/), [`ag-ui-langgraph` on PyPI](https://pypi.org/project/ag-ui-langgraph/) (evaluated, not used -- see Scope Decision in `openspec/changes/build-agui-a2ui-transport/design.md`)
- Installed package inspection (this session, 2026-08-07): `ag_ui.core`'s
  Pydantic `model_fields`, `@a2ui/web_core`'s Zod schemas and
  `00_interactive-button.json` example fixture, `@ag-ui/client`'s
  `dist/index.d.ts` -- the source of truth for every wire shape in this
  doc, taking precedence over prose documentation where the two
  disagreed.

## How this relates to the existing docs
Extends [TRANSPORTS.md](TRANSPORTS.md)'s HTTP/SSE section from designed-only
to real for `transports/http.py`'s endpoints, and
[INTERACTION_LAYER.md](INTERACTION_LAYER.md)'s "documented future web
path" from designed-only to real for the AG-UI adapter half
(`interaction/agui.py`'s success-outcome function) plus the new
`interaction/a2ui.py` -- see that doc's dated correction of its earlier
"A2UI later, fixed-schema widgets first" recommendation. Consumes
`docs/INTAKE_HITL_ROUTING.md`'s `IntakeDecision`/`resolve_route` (real as
of `openspec/changes/build-intake-dispatcher/`) as the only genuinely
routable content this milestone renders. Indexed from
[HARNESS_DESIGN.md](HARNESS_DESIGN.md). Auth and `/commands` corrected 2026-10-01 per
`openspec/changes/archive/2026-10-01-unify-browser-agui-control-plane/`, building on
[AUTH_BOUNDARY.md](AUTH_BOUNDARY.md)'s browser-session boundary.
