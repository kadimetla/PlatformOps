## Why
A local ops tool and an org control plane need a portable, tamper-evident
unit to exchange: what is being asked, and what the org decided. Today the
pieces exist but are not portable. `gateway/provision_plan.py` seals a plan
with `plan_digest` and `approval_digest`; `gateway/approval.py` has an
`ApprovalRecord` that is "evidence only"; `ProvisionExecutionGate` reads a
trusted `ProvisionApprovalReceiptRepository`. None of it crosses a trust
boundary, and `remediate-control-plane-review` task 2.6 remains open: no
durable approver receipt bound to the sealed plan is verified at execution,
and the current fake-only execution evidence "is not an executor
authorization proof".

## What Changes
- Add a **request bundle**: a canonical, hashed, credential-free envelope
  around a sealed plan, identified by its content digest.
- Add a **signed approval receipt**: the org's decision, bound to the bundle
  digest, the plan digest and the approval digest, with an approver
  reference, expiry and key ID.
- Add receipt issuance in the gateway only after live authorization and a
  separation-of-duties check (the requester cannot approve their own bundle).
- Persist receipts durably (in-memory fake plus PostgreSQL) and make the
  provision execution gate verify a durable receipt bound to the sealed
  plan, closing task 2.6.
- Define offline verification so a local tool or CI can check a receipt with
  a public key without trusting the transport.

## Capabilities
### New Capabilities
- `request-bundle`: canonical envelope, digest identity, authority-free payload.
- `approval-receipt`: issuance, binding, signing, expiry, revocation, verification.

### Modified Capabilities
- `provision-workflow` (baseline is
  `openspec/changes/build-provision-flow/specs/provision-workflow/spec.md`,
  not yet archived): execution requires a verified durable receipt bound to
  the sealed plan.

## Impact
- New `gateway/request_bundle.py` and `gateway/approval_receipt.py`, a
  Postgres migration for receipts, and a small change to
  `gateway/provision_execution.py`.
- No change to browser auth, transports or the UI.
- Bundle kinds beyond `provision_plan` (onboarding, access) are out of
  scope; the envelope is versioned to allow them later.
- A production signing key provider is a dependency (see
  `define-org-deployment-topology`); this change defines the interface and a
  local-environment provider that refuses production.
