# Local harness, organization database

## Status
Agreed with the owner 2026-12-31 as the design to start from and change as it is tried. Built: the local web
and terminal chat with read-only cloud tools. Conversations are still in memory; everything about the
organization database is designed only.

## The design
```
your machine                                          organization's cloud
web UI ──> local harness: ops agent ──> sub-agents ──> PostgreSQL
                              └──> your own az / gcloud / aws
```
- The harness runs on the person's machine, so cloud reads use that person's own sign-in.
- The web UI is the main screen; the command line starts it. A desktop window may wrap it later.
- The organization's PostgreSQL holds conversations, preferences and shared conventions.
- One organization per database; business units and teams share it.

This differs from `openspec/changes/define-org-deployment-topology`, where only a gateway reaches the database.
That change needs an amendment before this one is built for a second person.

## Tenancy: org, bu, team, user
| Data | Read | Write |
|---|---|---|
| A person's chats and preferences (private unless shared on purpose) | that person | that person |
| Team conventions | the team | a reviewed change |
| BU and organization rules | everyone under them | a reviewed change |
| Approvals and audit | requester and approvers | a server, never a laptop |

The harness can be altered by its user, so the database must not take its word for org, bu or team. Each
person gets a database login; PostgreSQL derives their membership from a table they cannot edit and filters
rows with row-level security. Approvals are written by a server the organization controls.

## Real vs. designed
| Part | State |
|---|---|
| `platformops web` and `chat`, cloud tools (`transports/local_web.py`, `local_chat.py`, `harness/cloud_tools.py`) | Built; Azure reads tried live, no real model yet |
| Memory tables (`harness/memory/`) | Built; keyed by org, user and thread; no bu or team, no row-level security; not used by the local chat |
| Saving local conversations to PostgreSQL | Designed only; next |
| Per-person logins and row-level security | Designed only; required before a second person shares a database |
| Sub-agents in the local harness | Designed only |
| Desktop window with the terminal chat (`transports/local_app.py`) | Trial, tried on WSL2 only; window and shell keep separate conversations |

## How this relates to the existing docs
Extends `openspec/changes/build-local-first-ops-agent` (the local chat) and `build-ops-agent-context` (memory).
[OPS_AGENT_DIRECTION.md](OPS_AGENT_DIRECTION.md) describes the agent and sub-agents; the gateway path in
[WEB_CHAT_APP.md](WEB_CHAT_APP.md) is unchanged and remains where approval lives.
