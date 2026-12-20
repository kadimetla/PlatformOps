## ADDED Requirements

### Requirement: A receipt is bound to one bundle, plan and approval digest
The system SHALL issue each receipt bound to a bundle digest, plan digest and
approval digest, an approver reference, a verdict, an issue time, an expiry,
and a signing key ID, signed over its canonical body.

#### Scenario: Plan changes after approval
- **WHEN** a plan is modified and re-sealed
- **THEN** its new digest differs and the earlier receipt does not apply to it

### Requirement: Receipts are issued only after live authorization and separation of duties
The system SHALL issue an approval receipt only when the approver is
currently authorized for the plan's scope and capability and is not the
requester.

#### Scenario: Requester approves own bundle
- **WHEN** the requester attempts to approve their own bundle
- **THEN** no approve receipt is issued

#### Scenario: Approver lost eligibility
- **WHEN** an approver is no longer authorized at decision time
- **THEN** no receipt is issued

### Requirement: Receipts expire, can be revoked, and count distinct approvers
The system SHALL treat an expired or revoked receipt as unusable and SHALL
satisfy a required-approvals threshold only with distinct approvers holding
valid approve receipts for the same bundle digest. A reject or cancel receipt
SHALL be final for that bundle.

#### Scenario: Same approver twice
- **WHEN** one approver holds two approve receipts for a bundle requiring two approvals
- **THEN** the threshold is not met

#### Scenario: Expired receipt
- **WHEN** execution is attempted after the receipt's expiry
- **THEN** it is denied

### Requirement: Receipts are verifiable offline without signing authority
The system SHALL allow a verifier to check a receipt's signature and binding
using only the published public key identified by the receipt's key ID.
Verification by a local tool SHALL be informational and SHALL NOT grant
authority.

#### Scenario: Unknown or retired key
- **WHEN** a receipt names a key ID that is not published as valid
- **THEN** verification fails

### Requirement: Production refuses a local-environment signing key
The system SHALL refuse to issue receipts in a production environment with a
development-only key provider.

#### Scenario: Local key in production
- **WHEN** the environment is production and the local-environment provider is selected
- **THEN** startup fails and no receipt is signed
