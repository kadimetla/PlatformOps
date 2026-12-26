## ADDED Requirements

### Requirement: The WebSocket handshake authenticates like a mutation
The system SHALL validate the session cookie and the exact `Origin` on the WebSocket handshake and the CSRF proof in the first client frame before accepting any run, SHALL refuse a missing or foreign `Origin` without upgrading, and SHALL NOT weaken any check the HTTP transport applies.

#### Scenario: Foreign origin
- **WHEN** a handshake arrives with a foreign or missing `Origin`
- **THEN** it is refused before the upgrade and no run starts

#### Scenario: Missing or wrong CSRF proof
- **WHEN** the first frame carries no valid CSRF proof
- **THEN** the connection is closed and no run starts

### Requirement: Frames are typed and the CSRF proof is session-bound
The system SHALL send every frame as a JSON object with a `type`, SHALL send AG-UI events as `event` frames and refusals as `refusal` frames with a status and code, SHALL require an `auth` frame carrying the CSRF proof before any `run` frame on each connection, and SHALL verify the proof against the session and subject without consuming it.

#### Scenario: Refusal is not an event
- **WHEN** a run is refused
- **THEN** the frame has type `refusal`, and no `event` frame is sent for that run

#### Scenario: Run before auth
- **WHEN** a `run` frame arrives before a valid `auth` frame
- **THEN** the connection is closed and no run starts

#### Scenario: Proof reuse
- **WHEN** a second connection of the same session sends the same proof
- **THEN** it is accepted while the session is valid, and a proof from another session is refused

### Requirement: Events keep AG-UI delivery semantics
The system SHALL accept the run input as the first frame of a run, send one JSON event per text frame in emission order, end every run with a terminal event, and SHALL NOT synthesize a terminal event when a connection drops.

#### Scenario: Ordered events
- **WHEN** a scripted run produces events over the WebSocket and over the HTTP stream
- **THEN** the events are the same and in the same order

#### Scenario: Truncated run
- **WHEN** the connection closes before a terminal event
- **THEN** the run is treated as truncated and is never reported as successful

### Requirement: Invalid input is refused before the run starts
The system SHALL answer structurally invalid input or a failed per-run check with a refusal frame carrying a status and reason, and SHALL send no run-started event for it.

#### Scenario: Invalid run input
- **WHEN** the first frame of a run is not valid run input
- **THEN** a refusal frame is sent, no run starts, and the connection stays usable

### Requirement: Conversations are owned and have one active run across connections
The system SHALL verify on every frame that the actor owns the named conversation, SHALL refuse another actor's conversation without revealing it exists, and SHALL allow one active run per conversation across all connections and tabs.

#### Scenario: Another actor's conversation
- **WHEN** a frame names a conversation owned by another actor
- **THEN** it is refused and reveals nothing about that conversation

#### Scenario: Two connections, one conversation
- **WHEN** a run is active and a second connection submits a run for the same conversation
- **THEN** the second run is refused with an explanation

### Requirement: A disconnect cancels the run and keeps the state
The system SHALL cancel an in-flight run when its connection closes, SHALL keep the draft and any pending question in the state store, and SHALL re-present the pending question from stored state when the client reconnects, without replaying lost events.

#### Scenario: Drop during a run
- **WHEN** the connection drops while a run is active
- **THEN** the run is cancelled and the stored draft and pending question are unchanged

#### Scenario: Reconnect
- **WHEN** the client reconnects to a conversation with a pending question
- **THEN** the question is presented again from stored state

### Requirement: Session expiry closes the connection
The system SHALL close a connection with a re-authentication close code when the browser session expires or is revoked, and SHALL accept no further runs on it.

#### Scenario: Expired session
- **WHEN** the session expires while the connection is open
- **THEN** the connection is closed with the re-authentication code and later frames start no run

### Requirement: Connections are bounded
The system SHALL bound frame size, idle time, connections per actor and run rate, and SHALL close a connection that exceeds a bound.

#### Scenario: Oversized frame
- **WHEN** a client sends a frame larger than the limit
- **THEN** the connection is closed and no run starts

### Requirement: The HTTP stream remains for other clients
The system SHALL keep the HTTP streaming transport for the CLI, the terminal client and tests, driven by the same agent and event contracts, so the two transports cannot diverge in behavior.

#### Scenario: Same run, two transports
- **WHEN** the same scripted conversation is run over HTTP and over WebSocket
- **THEN** both produce the same events
