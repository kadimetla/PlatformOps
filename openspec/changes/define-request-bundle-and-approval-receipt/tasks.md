## 1. Bundle

- [ ] 1.1 Add `gateway/request_bundle.py`: schema, canonical digest excluding timestamps, authority-key rejection; verify identical payloads share a digest and each authority key is rejected.
- [ ] 1.2 Verify digest recomputation rejects a tampered payload and a mismatched embedded plan/approval digest.

## 2. Receipt

- [ ] 2.1 Add `gateway/approval_receipt.py`: schema, canonical body, sign/verify with a key-provider interface and published key IDs.
- [ ] 2.2 Add the local-environment key provider that refuses production; verify the refusal.
- [ ] 2.3 Add an in-memory receipt repository with expiry, revocation and distinct-approver counting.

## 3. Issuance

- [ ] 3.1 Issue receipts only after live authorization; verify an ineligible approver gets none.
- [ ] 3.2 Enforce approver != requester; first verify whether any existing path already does, then add tests that fail without it.
- [ ] 3.3 Verify reject/cancel are final and a re-sealed plan invalidates earlier receipts.

## 4. Durability and execution

- [ ] 4.1 Add the PostgreSQL migration and repository; tests skip without `PLATFORMOPS_DATABASE_URL` and a fake-connection unit test always runs.
- [ ] 4.2 Make `ProvisionExecutionGate` read the durable receipt, verify binding and signature, and ignore caller-supplied receipts; verify denial with no receipt, expired, revoked and wrong-digest receipts.
- [ ] 4.3 Mark `remediate-control-plane-review` task 2.6 complete with a dated note.

## 5. Documentation and verification

- [ ] 5.1 Add the bundle/receipt contract to `docs/EXECUTION_CREDENTIALS.md` and `docs/APPROVAL_GATE.md` as dated notes and index it in `docs/HARNESS_DESIGN.md`.
- [ ] 5.2 Run focused gateway tests with fakes and `openspec validate define-request-bundle-and-approval-receipt --strict`.
