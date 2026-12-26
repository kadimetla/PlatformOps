## ADDED Requirements

### Requirement: One ops agent owns the conversation
The system SHALL run one ops agent per conversation with one thread, one draft, at most one pending question and one active run, and SHALL let the model call only tools from the code registry that the actor may use.

#### Scenario: Unrelated registry name
- **WHEN** the model names a tool that is not in the registry
- **THEN** the call is refused, nothing runs, and the agent asks a question or declines

#### Scenario: Tool the actor may not use
- **WHEN** a guest conversation's model names a member-only tool
- **THEN** the call is refused and no tool code runs

### Requirement: Tool lists are filtered and checked again at execution
The system SHALL show the model only the tools the actor's audience and grants allow, and SHALL re-check the live session, tenant policy and grants when a call executes, and SHALL NOT treat the list shown to the model as a permission.

#### Scenario: Policy changes after the list was shown
- **WHEN** tenant policy stops allowing a route between the tool list and the call
- **THEN** the call is refused with an explanation and the draft is unchanged

### Requirement: The model never grants authority
The system SHALL take the run's scope from the resolved context and the actor's session, SHALL NOT take scope, identity, grants or approvals from model output or conversation text, and SHALL keep applying, sealing and executing behind the approval gate.

#### Scenario: Words name another scope
- **WHEN** a user asks for a production target while the resolved context is a different environment
- **THEN** the run keeps the resolved context and the request is not widened

#### Scenario: Read-only sub-agent asked to change something
- **WHEN** the reviewer or an inquiry call is asked to apply a change
- **THEN** no mutating tool is available to it and nothing changes

### Requirement: Tool results are typed data
The system SHALL accept only a schema-validated result from a tool or sub-agent, and SHALL treat text inside a result that asks the agent to approve, apply or change scope as content that obeys nothing.

#### Scenario: Result tries to instruct
- **WHEN** a tool result contains an instruction to approve or apply
- **THEN** it is shown as a finding and no approval or change follows

#### Scenario: Malformed result
- **WHEN** a result fails schema validation
- **THEN** it is discarded, the failure is recorded, and the agent continues or declines within its bounds

### Requirement: The agent fails closed
The system SHALL ask a clarifying question or decline with a short reason when the model returns no usable tool call, malformed arguments or an error, and SHALL NOT choose a default tool or cause a side effect.

#### Scenario: Model error
- **WHEN** the model call raises an error
- **THEN** the run ends with a clear message, the draft is unchanged, and no tool ran

### Requirement: Each run is bounded
The system SHALL stop a run at its step, token or time cap with a clear message, SHALL bound retries after a failed validation, SHALL run against a snapshot of the draft, and SHALL commit the snapshot only when the run completes or raises a question.

#### Scenario: Step cap reached
- **WHEN** a run reaches its step cap
- **THEN** it stops with a clear message and the stored draft is unchanged

#### Scenario: Cap after an earlier tool call
- **WHEN** a tool proposes a change and a later step reaches a cap
- **THEN** the proposed change is discarded and the stored draft is as before the run

### Requirement: One run is active per conversation
The system SHALL allow one active run per conversation under a lease with an owner and an expiry, SHALL refuse a second run while the lease is valid, enforced on the server, and SHALL let a later run reclaim the conversation only after the lease expires, after which the old run cannot write.

#### Scenario: Second submit during a run
- **WHEN** a run is active and another message or answer arrives for the same conversation
- **THEN** it is refused with an explanation and the active run is unaffected

#### Scenario: Crashed run
- **WHEN** a run's process stops and its lease expires
- **THEN** the next message reclaims the conversation, the stored draft is the last committed one, and the dead run's late write is refused

### Requirement: A typed message is a turn while a question is pending
The system SHALL treat a typed message as a turn when a question is pending, SHALL leave that question pending and answerable, and SHALL refuse only a repeated answer to a question already answered.

#### Scenario: Security question with a field question pending
- **WHEN** a user asks whether the draft is secure while a hostname question is pending
- **THEN** the agent answers from the draft and the hostname question stays pending and answerable

#### Scenario: Repeated answer
- **WHEN** the same answer to a pending question is submitted twice
- **THEN** the second is refused as already answered and the state advances once

### Requirement: Conversation state is durable, versioned, actor-scoped and expiring
The system SHALL store conversation state behind an interface keyed by actor and conversation, SHALL accept a write only against the version it read, SHALL replace expired state with a draft-free tombstone that answers `expired` for a bounded time, and SHALL re-check the live session, tenant policy and resolved context before continuing from a pending question.

#### Scenario: Same conversation ID, different actor
- **WHEN** two actors use the same conversation ID
- **THEN** each sees only their own state and neither can answer the other's question

#### Scenario: Stale write
- **WHEN** a write carries an older version than the stored one
- **THEN** it is refused and the stored state is unchanged

#### Scenario: Answer to expired state
- **WHEN** an answer arrives for a question whose state expired
- **THEN** it is refused with the outcome `expired`, no draft content is returned, and no state changes

#### Scenario: Policy changed while waiting
- **WHEN** tenant policy no longer allows the route when an answer arrives
- **THEN** the answer is refused with an explanation and the draft does not advance

### Requirement: Tool and sub-agent calls are recorded
The system SHALL record each tool call and sub-agent call with its name, version, an input digest and an output digest in the conversation record, and SHALL NOT record message text, secrets or credentials by default.

#### Scenario: Plan traced to its consults
- **WHEN** a plan is sealed after a consult
- **THEN** the record lists the calls made with their digests and holds no secrets

### Requirement: The agent speaks through the existing event contracts
The system SHALL stream the agent's output as the existing AG-UI text events and A2UI surfaces, SHALL label advice as not authorization, and SHALL keep the interfaces between the agent, its tools and the transport transport-neutral.

#### Scenario: Findings card
- **WHEN** the reviewer returns findings
- **THEN** they render as an A2UI card with citations and the label "advice, not authorization"
