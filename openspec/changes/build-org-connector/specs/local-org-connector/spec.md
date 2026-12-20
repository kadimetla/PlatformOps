## ADDED Requirements

### Requirement: Submissions are delivered from the outbox with idempotent retry
The system SHALL deliver pending outbox submissions to the review channel
with exponential backoff and jitter and SHALL treat a repeated bundle digest
as success without creating a duplicate.

#### Scenario: Network failure mid-submit
- **WHEN** a submit fails before acknowledgement
- **THEN** the submission stays pending and is retried without duplication

#### Scenario: Offline
- **WHEN** the org is unreachable
- **THEN** bundles remain pending and nothing is reported as submitted

### Requirement: Receipts are verified before being shown as approved
The system SHALL verify a receipt's signature and binding to the bundle
digest before presenting the bundle as approved and SHALL treat the local
copy as informational, never as authority.

#### Scenario: Invalid signature
- **WHEN** a returned receipt fails verification
- **THEN** the bundle is not shown as approved and the failure is reported

### Requirement: Client credentials are never stored in the local database
The system SHALL keep bearer credentials in the operating-system keyring or an
owner-only file and SHALL NOT write them to the local store, logs, or
diagnostics.

#### Scenario: Diagnostics for a failed login
- **WHEN** a login or submit fails
- **THEN** logs contain no token or credential value

### Requirement: A rejected session prompts re-login without losing queued work
The system SHALL, on an authorization failure from the gateway, ask the user
to log in again and SHALL keep all queued bundles.

#### Scenario: Expired bearer
- **WHEN** the gateway answers that the credential is invalid
- **THEN** the connector prompts for login and retains the outbox
