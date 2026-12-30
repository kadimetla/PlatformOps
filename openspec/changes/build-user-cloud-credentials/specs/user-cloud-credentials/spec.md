## ADDED Requirements

### Requirement: Connection is on demand and consented in the cloud's own sign-in
The system SHALL ask a person to connect only when an approved action needs a cloud credential, SHALL send them to the cloud's own device sign-in with a short code, and SHALL NOT see, ask for or store their cloud password, MFA response or long-lived keys.

#### Scenario: No credential needed
- **WHEN** a conversation needs no cloud action
- **THEN** no connect prompt appears

#### Scenario: Connection requested
- **WHEN** an approved action needs a credential and none is held
- **THEN** the chat shows a short code and the cloud's sign-in link

### Requirement: A credential lives in memory only
The system SHALL hold a user's cloud credential only in gateway process memory, bound to one session, one person and one cloud account, SHALL discard it at expiry, disconnect, session end or restart, and SHALL NOT write it to the database, a log, graph state, an event, a transcript or an error message.

#### Scenario: Restart
- **WHEN** the gateway restarts
- **THEN** no credential is held and the next action asks to connect again

#### Scenario: Secret hygiene
- **WHEN** a full connect and use flow runs with fakes
- **THEN** no credential, token or client secret appears in any log, event, state or message

### Requirement: Holding a credential grants nothing
The system SHALL use a user credential only for an action that already has a recorded approval and has passed scope and policy checks, and SHALL refuse when the credential belongs to a different person than the requester.

#### Scenario: No approval
- **WHEN** a credential is held but the action has no recorded approval
- **THEN** the action is refused and the credential is not used

#### Scenario: Another person's credential
- **WHEN** the held credential belongs to someone other than the requester
- **THEN** the action is refused

### Requirement: The account must match the scope
The system SHALL use a credential only for the cloud account attached to the request's resource scope, and SHALL refuse a credential for any other account.

#### Scenario: Wrong account
- **WHEN** the credential is for an account other than the scope's attached container
- **THEN** the action is refused with a short message

### Requirement: Expiry and revocation are honest
The system SHALL treat an expired or rejected credential as not connected and ask to reconnect once, and SHALL state that ending a person's cloud access does not cut role sessions already issued until they expire.

#### Scenario: Expired credential
- **WHEN** a held credential has expired
- **THEN** it is discarded and the person is asked to connect again

### Requirement: Connect and disconnect are visible and reversible
The system SHALL allow at most one pending device authorization per session, SHALL honor the cloud's polling interval and slow-down answers, SHALL stop at the code's expiry, and SHALL let the person disconnect at any time.

#### Scenario: Disconnect
- **WHEN** the person disconnects
- **THEN** the credential is discarded and a later action asks to connect again

### Requirement: Failures end with a short message
The system SHALL answer a denied sign-in, an expired code or an unreachable cloud with one short message that contains no secret, and the next message SHALL work.

#### Scenario: Denied
- **WHEN** the person denies the sign-in in the cloud
- **THEN** the chat says the connection was not approved and the next message works
