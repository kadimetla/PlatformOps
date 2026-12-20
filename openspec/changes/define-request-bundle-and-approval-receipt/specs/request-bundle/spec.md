## ADDED Requirements

### Requirement: A request bundle is a canonical, content-identified, authority-free envelope
The system SHALL represent a request as a versioned bundle whose identity is
the SHA-256 digest of its canonical schema version, kind and payload, and
SHALL exclude timestamps from that digest. A bundle SHALL NOT contain
credentials, tokens, a principal, a grant, an approval outcome, or a
caller-asserted organization.

#### Scenario: Same plan submitted twice
- **WHEN** two bundles carry the same kind and payload with different creation times
- **THEN** they have the same bundle digest

#### Scenario: Bundle carries an authority field
- **WHEN** a bundle contains a credential, grant, principal, or approval field at any depth
- **THEN** validation rejects it before any storage or review

### Requirement: Bundle digests are recomputed, never trusted
The system SHALL recompute the bundle digest and the embedded plan and
approval digests from the payload on receipt and SHALL reject a mismatch.

#### Scenario: Tampered payload
- **WHEN** a bundle's payload no longer matches its declared digests
- **THEN** the bundle is rejected and no review record is created

### Requirement: The requester is derived by the receiver
The system SHALL derive the requester from the receiving server's
authenticated session and SHALL ignore any requester identity inside the
bundle.

#### Scenario: Bundle names a different requester
- **WHEN** a bundle claims a requester other than the authenticated principal
- **THEN** the claim is rejected or ignored and the authenticated principal is recorded
