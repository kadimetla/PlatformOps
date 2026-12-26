## Status
Created 2026-12-24 during a brainstorming session. A record of the direction
chosen so far and what is still open; `openspec/changes/build-ops-agent` (proposed
2026-12-24) is the change that specifies it, and `build-capability-picker` is parked,
`build-guided-provision-conversation` is the provision sub-agent's spec, and the
chat UI picker is removed because of it (see "What changes when this settles"). Each decision below is
marked Decided, Direction (chosen, not yet specified) or Open.

## Decisions so far
| # | Decision | State | Reason |
|---|---|---|---|
| 1 | One **ops agent**, LLM-driven, owns the conversation: one thread, one draft, one active run. Sub-agents are its tools. | Direction (user, 2026-12-24) | Replaces routing to separate flows and the capability dropdown. |
| 2 | A sub-agent exists only for a stated reason: different authority or tools, independence from the main agent, a large or unrelated context, a different model or cost, or reuse across flows. Compliance and access lookups are **code tools**, not agents. Security and data-protection review are **skills of one read-only reviewer**. | Decided in discussion | Each agent adds a model call, latency, an injection surface and test cost. |
| 3 | **Our own lightweight `gateway/` stays the trusted boundary.** agentgateway was evaluated and is not adopted now. | Decided 2026-12-24 | See "agentgateway evaluation". |
| 4 | Plans stay deterministic; the model only collects typed input and explains outcomes. | Decided (`build-provision-flow`), unchanged | A model never approves, seals or applies. |
| 5 | Python everywhere; a single-file Python binary later; no Bun or TypeScript rewrite. The browser frontend stays TypeScript. | Decided earlier | Avoids a second implementation of security logic. |
| 6 | The capability catalog, `capabilityId` selection, dropdown and intake matcher are parked or under review. The **state store, one-run-per-conversation rule and live re-check on resume** are kept. | Direction | They fix real gaps whatever the agent shape. |
| 7 | The browser chat talks to the gateway over a **WebSocket** carrying AG-UI events (a custom transport). The HTTP stream with SSE stays for the CLI, the terminal client and tests. gRPC is not used for the browser. | Decided 2026-12-25 | Bidirectional: cancel, answer and later server push without new requests. See `build-ops-agent` design, "Transport". |
| 8 | **PostgreSQL for local development and production**; SQLite is dropped. In-memory stores are test doubles. The ops agent's state store is a PostgreSQL adapter behind the same `Protocol` (`build-ops-agent` 2.10). | Decided 2026-12-25 (user) | A shared SQLite and PostgreSQL schema is not realistic: the gateway has 6 PostgreSQL-only adapters and 21 tables using `timestamptz`, `FOR UPDATE`, `ON CONFLICT` and `text[]`. `build-user-registration` rejected SQLite-local on 2026-10-01 for the same reason. |

## Shape
```
ops agent (one LLM, one conversation, one thread, one draft)
 ├─ provision sub-agent   draft, form questions, preflight, sealed plan
 ├─ review sub-agent      read-only: security and data protection (skills)
 ├─ inquiry sub-agent     read-only: my access, request status   (open: agent or tools)
 └─ code tools            check_compliance (a gate), lookup_access
```
Sub-agents as tools is the default multi-agent pattern in the
[LangChain subagents docs](https://docs.langchain.com/oss/python/langchain/multi-agent/subagents/index.html);
the separate
[`langgraph-supervisor` package is no longer maintained](https://docs.langchain.com/oss/python/migrate/langgraph-supervisor).
Those pages were read as search summaries, not in full; confirm against the
installed LangGraph version before building.

## What stays whatever the agent shape
- Login, sessions, and the gateway re-checking live authorization on every
  action (`docs/AUTH_BOUNDARY.md`).
- The tenant gate and execution grants, moved inside the tools so a sub-agent
  cannot act outside them.
- Deterministic checks (`spec/check_compliance.py`) and the approval gate with
  sealed plans.
- A conversation state store: versioned, actor-scoped, expiring, one active run,
  and a live re-check before continuing from a question.
- AG-UI and A2UI rendering and the chat shell, without the dropdown.

## Real vs. designed
| Piece | State | Where |
|---|---|---|
| Deterministic ops router: routes by selected capability or intake, binds a conversation to its sub-agent, re-checks tenant policy on resume | Built (a stepping stone, not the target) | `harness/ops_agent.py` (`OpsAgent.handle`, `OpsAgent.answer`), 8 tests in `tests/harness/test_ops_agent.py` |
| `capabilityId` read from `forwardedProps` | Built; goes away if the picker is dropped | `transports/http.py` |
| Model access through a configurable base URL | Built | `transports/http.py:82-99` (`ChatLiteLLM`, `PLATFORMOPS_LITELLM_API_BASE`) |
| MCP server launch configs | Built as configs; no non-test Python module imports `mcp_server/` today | `mcp_server/external_servers.py` |
| LLM-driven ops agent, sub-agent interface, reviewer, `check_compliance`, `lookup_access` | Designed only | not started |
| Conversation state store with versioned writes | Designed only; today state is an in-process dict | `harness/ops_agent.py` |
| WebSocket transport for the browser chat | Designed only (`ws` library 15.0.1 is installed; `transports/browser_auth.py` takes a `Request` and reads the cookie, `Origin` and `x-csrf-proof` header today) | `build-ops-agent` tasks 6.1 to 6.10 |
| Serving the gateway and real login | Designed only | `compose-browser-gateway-app` |

## agentgateway evaluation
[agentgateway](https://agentgateway.dev/) is an open source proxy and policy
layer for LLM, MCP and A2A traffic. It is not an agent framework: it does not
run agents, plan or hold conversation state
([introduction](https://agentgateway.dev/docs/about/introduction)). Per its
docs it provides an OpenAI-compatible endpoint across many providers with keys
held in the gateway, federation of several MCP servers behind one endpoint with
CEL rules that can filter `tools/list` and deny `tools/call`
([MCP authz](https://agentgateway.dev/docs/standalone/latest/documentation/mcp/mcp-authz/)),
JWT, OIDC and API-key authentication, and guardrails. It is
[hosted by the Linux Foundation](https://linuxfoundation.org/press/linux-foundation-welcomes-agentgateway-project-to-accelerate-ai-agent-adoption-while-maintaining-security-observability-and-governance).

| Question | Finding |
|---|---|
| Can it replace `gateway/`? | **No.** Our gateway holds domain logic a proxy cannot: the tenant gate, grants, the org and scope hierarchy, approvals and sealed plans, conversation state, the requester-versus-approver rule, and magic-link cookie sessions with CSRF proofs. |
| Where would it fit? | **Egress**: agent to LLM (keys, failover, budgets) and agent to MCP servers (federation, tool filtering by identity), plus optional guardrails and metrics. |
| Why not now? | It is a second process, config surface and policy language to run and secure. The local tool is meant to be a single Python binary. Its docs say a CEL error in a `deny` rule does not match, so it **fails open**; mandatory rules must use `require`. That keeps the source of truth in our own tested code. We have no egress need yet. |
| Unverified | License (a search summary says Apache 2.0; the pages read did not name it), maturity and stability labels, the full CEL variable reference, A2A docs, observability docs, and whether policies apply to stdio MCP targets (the target-policy page says some types do not). |

**Decision:** keep the lightweight gateway. Keep the seams pluggable so adopting
agentgateway later is configuration, not a rewrite: the model endpoint is
already an environment-configured base URL; keep tools behind one MCP endpoint
setting; keep the event transport (AG-UI) separate from the agent.

**Revisit when** any of these is true: per-tool policy by caller identity on MCP
servers is needed, several providers, keys or budgets must be managed, a
guardrail layer is required before the agent, or several agents and clients
share the same egress. The first step would be a short spike: run it locally,
point one model endpoint and one MCP server at it, and filter one tool by a
token claim.

## Risks of this shape
- **The model chooses every step.** A wrong choice costs a turn. The existing
  LLM intake tier has not been scored; the 107-case labeled set and
  `workflows/intake/evaluate_catalog.py` could score it but need credentials.
- **Prompt injection** through user text and tool results. Defense is typed
  tool results treated as data, per-agent tool allow-lists, and gates that do
  not depend on the model. Not tested against a real model.
- **One agent holding every tool.** Mutating tools stay behind the approval
  gate and must be unreachable from the reviewer and inquiry sub-agents.
- **Authority at hand-off.** A sub-agent receives only the authority the actor
  already has, re-checked in the gateway.
- **Cost and latency** of several model calls per turn are unmeasured.

## Open questions
- Which model, and credentials for a real-model trial of the golden
  conversations.
- Whether inquiry is a sub-agent or only tools, and which sub-agents ship first.
- Whether to keep a visible list or dropdown for discoverability, or rely on a
  "what can you do?" answer.
- How the existing intake tests and the `harness/ops_agent.py` router are
  retired or reused once the LLM ops agent exists.
- Whether assistant-ui's AG-UI runtime accepts a custom `AbstractAgent` over
  WebSocket. The JS `HttpAgent` documents only SSE; the runtime options accept an
  `AbstractAgent` per search summaries, but no custom example was found.
- Where the state store lives (its own table or `build-chat-conversations`) and
  the idle expiry period.
- How a single-binary local tool gets a PostgreSQL: the compose service, a
  remote development database, or an embedded PostgreSQL (unverified).
- How a security, compliance or data-protection question is answered when a
  form question is pending (the design says a typed message is a turn; the
  current code refuses it).

## What changes when this settles
| Area | Change |
|---|---|
| New OpenSpec change | `build-ops-agent` (written 2026-12-24; see the roadmap for progress): the agent, the tool registry, the state store |
| `build-capability-picker` | **Done 2026-12-25:** parked; its state-store, one-run and live re-check tasks live in `build-ops-agent` sections 2 and 3 |
| `build-guided-provision-conversation` | **Done 2026-12-25:** amended into the provision sub-agent's spec |
| `build-workflow-chat-ui` | **Done 2026-12-25** except the mock: picker requirement removed, task 1.6 parked, task 0.3 is a WebSocket `AbstractAgent`; `mockup/flows.html` still shows the picker |
| `build-intake-request-catalog` | Stays parked |
| `docs/ROADMAP.md`, `docs/HARNESS_DESIGN.md`, `AGENTS.md` | Update from this note once the change is written |

## How this relates to the existing docs
Extends [`WORKFLOW_CHAT_UI_STACK.md`](WORKFLOW_CHAT_UI_STACK.md) (which kept MCP
server-side; this adds the egress gateway option) and
[`ROADMAP.md`](ROADMAP.md). The trust boundary it keeps is
[`AUTH_BOUNDARY.md`](AUTH_BOUNDARY.md). It does not repeat the provisioning
rules in `openspec/changes/build-provision-flow/`.

## Sources
- [agentgateway](https://agentgateway.dev/), [introduction](https://agentgateway.dev/docs/about/introduction),
  [MCP authorization](https://agentgateway.dev/docs/standalone/latest/documentation/mcp/mcp-authz/),
  [Linux Foundation announcement](https://linuxfoundation.org/press/linux-foundation-welcomes-agentgateway-project-to-accelerate-ai-agent-adoption-while-maintaining-security-observability-and-governance)
- [LangChain subagents](https://docs.langchain.com/oss/python/langchain/multi-agent/subagents/index.html),
  [langgraph-supervisor migration](https://docs.langchain.com/oss/python/migrate/langgraph-supervisor)
