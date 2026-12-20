## ADDED Requirements

### Requirement: A CLI session is exchanged from a verified identity token and held opaque
The system SHALL issue a short-lived opaque bearer credential only after
verifying the client's identity token with the existing claim verification,
SHALL derive the principal and organization affiliation server-side, and
SHALL store only a hash of the credential. It SHALL NOT retain or forward the
identity token and SHALL return a generic failure for any invalid token.

#### Scenario: Valid device-code identity token
- **WHEN** a client exchanges a verified identity token
- **THEN** it receives an opaque bearer and the server records the derived principal

#### Scenario: Invalid or expired identity token
- **WHEN** a client exchanges an unverifiable token
- **THEN** the response is a generic failure with no credential

### Requirement: Bundle submission is validated, authorized and idempotent
The system SHALL re-derive a submitted bundle's digests, reject authority
keys, authorize the authenticated principal for the plan's scope at
submission time, record the authenticated principal as requester, and store
the bundle once per digest.

#### Scenario: Resubmission
- **WHEN** the same bundle digest is submitted again
- **THEN** the existing submission is returned and no duplicate is created

#### Scenario: Principal lacks scope access
- **WHEN** the principal is not authorized for the plan's scope
- **THEN** the submission is denied and nothing is stored

### Requirement: Status and receipt are visible only to the requester and eligible reviewers
The system SHALL return submission status and receipts only to the
requester and currently eligible reviewers and SHALL respond identically for
an unauthorized caller and a nonexistent digest.

#### Scenario: Other member requests a digest
- **WHEN** an unrelated principal requests a bundle's status
- **THEN** the response is the same as for an unknown digest

### Requirement: CLI sessions are revocable and rate-limited
The system SHALL allow a CLI session to be revoked server-side, SHALL reject a
revoked or expired credential, and SHALL rate-limit the exchange route.

#### Scenario: Revoked session
- **WHEN** a revoked credential is presented
- **THEN** the request is rejected and no protected action runs
