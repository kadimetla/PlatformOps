## Context
| Piece | State (2026-12-20) |
|---|---|
| `SealedProvisionPlan` with `plan_digest` / `approval_digest` (sha256, validated against inputs) | Real (`gateway/provision_plan.py`) |
| `ApprovalRecord`, `ApprovalRequest` (carries `requester`, `required_approvals`, `approval_expires_at`) | Real (`gateway/approval.py`) |
| `ProvisionApprovalReceiptRepository.find_active_by_plan_digest`, `ProvisionExecutionGate` | Real; fakes only |
| Enforcement that approver differs from requester | Not found in code; treated as a requirement here |
| Receipt persistence, signing, offline verification | None |
| Production signing-key provider | Not implemented |

## Decisions

### Bundle identity is content, not time
```
RequestBundle { schema_version, kind: "provision_plan", payload: SealedProvisionPlan,
                created_at, expires_at }
bundle_digest = sha256(canonical_json({schema_version, kind, payload}))
```
Timestamps are outside the digest, so re-submitting the same plan yields the
same identity and submission is naturally idempotent. Canonical JSON reuses
the sorted-key, compact encoding already used for plan digests.

### The bundle carries no authority
It contains no credentials, tokens, principal, grant, approval outcome or
caller-asserted organization. The requester is derived by the receiving
server from the authenticated session. A bundle with an authority-bearing key
is rejected by the same recursive key check used on the browser command path.

### Receipt shape and signing
```
ApprovalReceipt { receipt_id, bundle_digest, plan_digest, approval_digest,
                  approver: ActorRef, verdict, issued_at, expires_at,
                  key_id, signature }
```
The signature covers the canonical receipt body and uses an asymmetric
signature, so a local tool or CI verifies with a public key and never holds a
signing secret. Public keys are published in org configuration with key IDs
to allow rotation. The signing key comes from a provider interface: a
local-environment provider that refuses production (mirroring
`LocalEnvironmentBrowserSessionSigningKeyProvider`) and a production
provider supplied by the deployment topology change.

### Issuance preconditions (all checked at issue time)
1. The bundle's digests recompute correctly from its payload.
2. The approver is live-authorized for the plan's scope and capability.
3. The approver is not the requester.
4. The receipt has not expired, and the bundle has not been superseded.
Reject, cancel and approve are all receipts; a reject or cancel is final for
that bundle.

### Verification points
- **Gateway execution gate (authoritative):** reads the durable receipt from
  the repository, then also verifies binding and signature (defense in
  depth). Execution never accepts a receipt supplied by a caller, matching
  the existing repository docstring.
- **Local tool (informational):** verifies the signature to display state. A
  local copy is never authority.

### Multi-approver counting
`required_approvals` is satisfied only by distinct approvers with valid,
unexpired approve receipts for the same bundle digest.

### Revocation and change
A changed plan has a new digest, so an old receipt cannot apply. An explicit
revocation record makes a receipt unusable before its expiry.

## Risks / Trade-offs
- [Risk] Signing key compromise. -> Mitigation: key IDs, rotation, short
  receipt lifetimes, revocation; keys in a secret manager in production.
- [Risk] Clock skew on expiry. -> Mitigation: server time is authoritative;
  local checks are advisory.
- [Trade-off] Asymmetric signing adds key management; the alternative (a
  shared secret) would force every verifier to hold signing power.

## Migration Plan
1. Bundle schema, canonical digest, validation.
2. Receipt schema, signing/verification, in-memory repository.
3. Issuance with separation of duties.
4. Postgres repository and migration; gate verifies durable receipts.
5. Docs; mark `remediate-control-plane-review` 2.6 complete.
