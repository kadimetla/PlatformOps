## Why
`deploy/platformops-postgres/README.md` says PostgreSQL is used "for both
local development and production", but only a local Docker Compose file
exists. No document says where the org's database runs, who may connect,
how secrets arrive, or how it is backed up. `compose-browser-gateway-app`
also lists the production signing-key provider as not implemented, and the
receipt and CLI-session changes need signing and hashing keys in
production. With a local tool connecting to an org, these choices decide
whether approvals and audit records can be trusted.

## What Changes
- Define the org deployment topology: one gateway and one PostgreSQL per
  organization to start, the database in the organization's own cloud
  account on a private network, and the gateway as its only client.
- Define the network boundary: local tools and browsers reach only the
  gateway over HTTPS; nothing but the gateway holds a database credential.
- Define secrets handling: the database DSN and signing/HMAC keys come from a
  secret manager through a production key-provider interface, and
  development-only providers refuse production.
- Define database roles: a least-privilege runtime role without schema
  changes, and a separate migration role used by the deploy step.
- Define operations: backups with point-in-time recovery and a tested
  restore, health and readiness checks, and log hygiene.
- Provide a pilot variant (container beside the gateway) with the same
  boundary rules.

## Capabilities
### New Capabilities
- `org-deployment-topology`: network, identity, secrets, roles and recovery requirements for an org deployment.

### Modified Capabilities
(none)

## Impact
- A topology doc, a `deploy/` reference for the pilot variant, startup
  checks in the gateway composition root, and ops runbook tasks.
- Depends on `compose-browser-gateway-app` (settings and factory).
- Cloud-provider specifics (managed service product, network constructs) are
  deliberately left to the org's platform team; this change states
  requirements, not a vendor design.
- Out of scope: multi-org shared hosting and tenant isolation, high-availability
  design beyond backups, and the local tool's own storage.
