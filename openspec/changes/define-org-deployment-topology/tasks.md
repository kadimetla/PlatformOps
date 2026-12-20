## 1. Topology documentation

- [ ] 1.1 Write `docs/ORG_DEPLOYMENT_TOPOLOGY.md` (status line, real-vs-designed table, boundary diagram, one-deployment-per-org, deferred multi-org); index it in `docs/HARNESS_DESIGN.md`.
- [ ] 1.2 Add a pilot reference under `deploy/` (gateway plus container database with the same network and secret rules) clearly labeled non-production.

## 2. Secrets and startup checks

- [ ] 2.1 Define the production key/secret provider interface; verify a development provider is refused in production and a missing secret fails closed.
- [ ] 2.2 Add startup checks in the gateway composition root for required settings, TLS configuration and migration level; verify each failure stops startup (coordinate with `compose-browser-gateway-app` 1.1-1.2).

## 3. Database roles and migrations

- [ ] 3.1 Document and script the runtime role (no DDL) and migration role; verify the runtime role cannot alter schema against a disposable database.
- [ ] 3.2 Add a deploy-step migration command that applies `gateway/migrations/` and `gateway/auth/migrations/` with the migration role.

## 4. Operations

- [ ] 4.1 Add separate liveness and readiness endpoints that expose no internals; verify readiness with the database down.
- [ ] 4.2 Verify logs contain no request bodies, tokens or plan contents.
- [ ] 4.3 Write the backup and point-in-time-recovery runbook and rehearse a restore into an isolated database; record the date and result.

## 5. Verification

- [ ] 5.1 Run focused gateway tests with fakes and `openspec validate define-org-deployment-topology --strict`.
