## ADDED Requirements

### Requirement: The capability catalog is reviewed and authority-free
The system SHALL load categories and capabilities from a reviewed file in which each entry has a stable ID, display text, a status of live, preview or planned, an audience, and a current `Intent`. It SHALL reject an entry that names a route, scope, grant, principal or approval outcome, and SHALL refuse to start with an invalid file.

#### Scenario: Entry names a route
- **WHEN** a capability entry contains a route, scope, grant or approval field
- **THEN** loading fails and the entry is named

#### Scenario: Unknown status or intent
- **WHEN** an entry has a status outside the allowed set or an intent that is not a current `Intent`
- **THEN** loading fails

### Requirement: The list is projected for the viewer
The system SHALL return only the capabilities visible to the viewer's audience, and SHALL omit a member-only capability for a guest instead of marking it disabled. It SHALL list a planned capability with its status and SHALL NOT allow it to be selected.

#### Scenario: Guest requests the list
- **WHEN** a guest requests the capability list
- **THEN** only guest-visible entries are returned and no member-only title, count or hint appears

#### Scenario: Planned capability
- **WHEN** a member requests the list
- **THEN** a planned entry is listed with its status and is not selectable

### Requirement: A selection is validated on every run
The system SHALL accept a `capabilityId` only if it is in the viewer's projected list and its status is not planned, and SHALL otherwise reject the run with no workflow effect. A valid selection SHALL set the intent directly and SHALL NOT grant authority, change scope or skip route resolution, the tenant gate or approval.

#### Scenario: Guest sends a member-only ID
- **WHEN** a guest run carries the ID of a member-only capability
- **THEN** the run is rejected and no workflow starts

#### Scenario: Valid selection
- **WHEN** a member sends a live capability ID
- **THEN** classification is skipped and the existing route, tenant and approval checks still run

### Requirement: Free text without a selection uses the existing intake
The system SHALL NOT require a selection, and SHALL send a message that carries no `capabilityId` through the existing intake path unchanged.

#### Scenario: No capability chosen
- **WHEN** a member sends text with no `capabilityId`
- **THEN** the prefix tier and the model tier classify it as they do today

### Requirement: A conversation is bound to one flow
The system SHALL give a conversation one thread holding one draft and at most one pending question, bound to the flow first chosen. It SHALL handle questions raised during the work as sub-flows of that flow, and SHALL offer a new conversation when a different flow is selected, leaving the current conversation unchanged.

#### Scenario: Different flow selected
- **WHEN** a user selects a different flow capability inside a bound conversation
- **THEN** a new conversation is offered and the current draft and pending question are unchanged

#### Scenario: Answer-only capability
- **WHEN** a user asks a capability that only answers from the projection, such as "what can you do?"
- **THEN** it is answered in place and the conversation stays bound to its flow

### Requirement: One run is active per conversation
The system SHALL allow one active run per conversation and SHALL refuse a second run with an explanation, enforced on the server and not only in the client, leaving the draft and the pending question unchanged.

#### Scenario: Second submit during a run
- **WHEN** a run is active and another message or answer arrives for the same conversation
- **THEN** it is refused with an explanation and the active run is unaffected

### Requirement: A resumed answer re-checks live authorization
The system SHALL re-check the live session, the tenant policy and the resolved context before continuing from a pending question, and SHALL NOT reuse a scope hint stored when the question was asked as proof of authority.

#### Scenario: Policy changed while waiting
- **WHEN** the tenant policy no longer allows the route when an answer arrives
- **THEN** the answer is refused with an explanation and the draft does not advance

#### Scenario: Context changed while waiting
- **WHEN** the resolved context differs from the one the question was asked under
- **THEN** the system re-resolves it or refuses, and never continues under the old scope

### Requirement: Conversation state is durable, versioned, actor-scoped and expiring
The system SHALL store a conversation's state behind an interface keyed by actor and conversation, SHALL accept a write only against the version it read, SHALL accept an answer once per pending question, and SHALL expire idle state and say so.

#### Scenario: Same conversation ID, different actor
- **WHEN** two actors use the same conversation ID
- **THEN** each sees only their own state and neither can answer the other's question

#### Scenario: Double submit of one answer
- **WHEN** the same answer is submitted twice
- **THEN** the second is refused as already answered and the state advances once

### Requirement: Every client uses the same projected list
The system SHALL serve the web dropdown, the empty-state starters, the "what can you do?" answer and the TUI menu from the one viewer projection, and clients SHALL NOT keep or extend their own list.

#### Scenario: Two clients, one viewer
- **WHEN** the web client and the TUI request the list for the same viewer
- **THEN** they receive the same entries, order and status

### Requirement: Selections are recorded without request text
The system SHALL record the selected capability ID with each run and SHALL NOT include the user's message text or any credential in that record.

#### Scenario: Audit record of a run
- **WHEN** a run with a selection finishes
- **THEN** the record names the capability ID and holds no message text
