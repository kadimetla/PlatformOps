## Context
| Piece | State |
|---|---|
| Local Postgres Compose service | Real (`deploy/platformops-postgres/`) |
| Production database location, roles, backups | Undefined |
| Gateway composition root and settings | Proposed (`compose-browser-gateway-app`, not built) |
| Production signing-key provider | Not implemented; the local provider refuses production |
| Where the local tool connects | Gateway API only (`build-org-connector`) |

## Decisions

### One deployment per organization
Each organization runs its own gateway and PostgreSQL. A shared multi-org
deployment is deferred: the existing org and scope tables could hold several
organizations, but tenant isolation has not been designed or tested.

### The database is private and owned by the org
The database runs in the organization's cloud account on a private network
with no public endpoint. Only the gateway can reach it, and only the gateway
holds a credential. Connections use TLS. Approvals, audit evidence and
identity records therefore stay in the org's account.

### Two ways to host it
| Variant | Use | Notes |
|---|---|---|
| Managed PostgreSQL service | Production | Provider-managed backups, patching, point-in-time recovery |
| Container beside the gateway | Pilot | Same network and secret rules; the operator owns backups and upgrades |

### Secrets
The database DSN and the signing and HMAC keys (browser CSRF, registration
tokens, receipt signing) are read from a secret manager at startup through a
provider interface. Development-only providers refuse a production
environment. No secret appears in logs, error text or health output.

### Database roles
- **Runtime role:** data access only; no ability to alter schema or create
  roles.
- **Migration role:** used by the deploy step to apply
  `gateway/migrations/` and `gateway/auth/migrations/`, then not available to
  the running gateway.

### Recovery and operations
- Automated backups with point-in-time recovery enabled.
- A documented, periodically rehearsed restore into an isolated database.
- Readiness check that verifies database connectivity and applied migration
  level without returning internals; liveness separate from readiness.
- Structured logs with request IDs; no request bodies, tokens or plan
  contents.

### Startup checks
The gateway refuses to start if required settings are missing, a
development provider is selected in production, the database connection is
not TLS where required by configuration, or migrations are behind the code.

## Risks / Trade-offs
- [Risk] Secret manager outage at startup. -> Mitigation: fail closed with a
  clear error; no fallback to environment files in production.
- [Risk] Pilot container treated as production. -> Mitigation: the pilot
  variant is labeled and the same startup checks apply.
- [Trade-off] One deployment per org costs more to run than a shared one,
  in exchange for a simpler trust boundary.

## Open Questions
- Which secret managers to support first (provider interface keeps this open).
- Whether the org gateway is reachable from developer laptops directly or
  through a VPN or identity-aware proxy.

## Migration Plan
1. Write the topology doc and the pilot reference.
2. Add the production key-provider interface and startup checks.
3. Add the role and migration procedure.
4. Rehearse backup and restore; record the runbook.
