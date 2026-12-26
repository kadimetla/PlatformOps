## Context
Facts read from the code, not assumed:
- `transports/http.py` builds `create_app(model, authenticator, actor_resolver,
  command_router)` and routes `/runs` through `PlatformOpsHarness` and
  `OpsAgent` (the router). Nothing in the repository serves it: there is no
  module-level app or `uvicorn` entry point (`frontend/README.md` says so).
- `harness/tool_registry.py` and `harness/agent_loop.py` exist and are tested
  with a scripted model (`build-ops-agent` 1.1, 1.2). They are not imported by
  the transport. A refused tool call currently raises; budgets are not built.
- `frontend/src/lib/browserSession.ts` keeps the CSRF proof in memory and nothing
  calls `setCsrfProof`, so every browser call is a 401.
- `ProvisionSubAgent` already wraps the provision workflow and returns a
  question or a route outcome; the web app renders both.

## Decisions

### Build in small steps, each one demonstrable
| Step | What | Shown by |
|---|---|---|
| S0 | Budgets and fail-closed in the loop (`build-ops-agent` 1.3, 1.4) | Tests: a cap and a bad call end with a message, not an exception |
| S1 | `provision` tool, and agent mode in the harness behind a setting | A scripted-model test through `create_app`'s test client |
| S2 | Settings and factory, served with `uvicorn --factory` | `/info` answers from a real process; an unconfigured route is 404 |
| S3 | Real sign-in: confirmation endpoints, console mail, frontend page | A browser reaches an authenticated `/runs` with no bypass route |
| S4 | The slice in a browser with a scripted model | A recorded conversation and a flow test over a mock transport |
| S5 | A real model trial | A manual transcript, kept out of CI |

Each step is a separate branch and merge. A step does not start until the one
before it passes, so a failure points at one piece.

### Agent mode is a setting, off by default
A setting selects between the router and the agent loop. Off, nothing changes
and every existing test passes unchanged. On, a run goes to `AgentLoop` with
the registry. This keeps the existing behavior available while the agent is
unproven, and it is the first step of retiring the router (`build-ops-agent`
section 7), not the last.

### The `provision` tool wraps today's sub-agent
The tool's input is the user's request text. Its output is typed: a question, or
a routed outcome (including "no authorized target"). The tenant gate and the
grants check stay inside the sub-agent and the dispatcher, so a tool call cannot
skip them.
*(Corrected 2026-12-25: the tenant gate was in the router, `OpsAgent._start_agent`, not
in the sub-agent, so a plain wrapper would have skipped it. It is now a shared
function, `tenant_allows`, that the router and the tool both call; the grants
check is inside the provision workflow's scope resolution.)* The scope of a run comes from the resolved context, never from what
the model passes. A question from the tool is stored with the existing
pending-question path, so the form card and the answer flow behave as they do
now. The state store replaces that path later (`build-ops-agent` section 2).

### No bypass login
The earlier local test used an unauthenticated route that issues a session.
That is not added to the repository. Sign-in is the real magic link from
`compose-browser-gateway-app`, delivered by its console adapter in development,
which prints the link instead of sending mail and refuses to run in production.
The first user and their runtime actor come from the actor store, not from a
request. Whether the store can be in memory for a first trial is an open
question in the proposal; if it is, the profile must refuse to start in
production and say so in startup output.

### The model is a contract, not a product choice
The loop needs tool calling and structured arguments. The model comes from the
existing environment settings. CI uses scripted models only. A real-model trial
is a manual step with credentials the user supplies, and it reports its
transcript; it is not required for a step to be considered done.

### What the slice proves and what it does not
It proves composition: sign in, agent loop, `provision` tool, a question and its
answer, an honest outcome, all through the real gateway checks. It does not
prove the agent's quality on varied requests, concurrency, durability across a
restart, or scale; none of those are built.

## Risks / Trade-offs
- [Risk] A real model misroutes or loops. -> Step budgets and fail-closed come
  first (S0), and the real-model trial is manual and reported honestly.
- [Risk] The in-memory local profile is mistaken for a deployable one. -> If
  adopted, it refuses to start in production and names itself at startup.
  *(Amended 2026-12-25: retired: there is no in-memory profile; the served app requires
  PostgreSQL.)*
- [Risk] The slice grows into a second implementation of other changes. -> Each
  step names the task it implements in another change and adds no behavior of
  its own beyond composition.
- [Risk] The Postgres path blocks the first trial. -> Named as an open
  question; the decision is the user's. *(Amended 2026-12-25: decided: the first trial runs on
  PostgreSQL, from the compose service in `deploy/platformops-postgres`.)*
- [Risk] Prompt injection reaches the model. -> The model can only name a
  registered tool; nothing here applies, seals or executes, and the gateway
  re-checks authorization. Untested with a real model until S5.

## Migration Plan
Steps S0 to S5 above, in order. Agent mode stays off until S1 passes its tests
and is enabled only in the local trial configuration until a later change turns
it on by default.

## Open Questions
See the proposal.
