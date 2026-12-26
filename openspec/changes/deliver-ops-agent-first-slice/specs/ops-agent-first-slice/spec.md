## ADDED Requirements

### Requirement: Agent mode is explicit and off by default
The system SHALL run the LLM-driven ops agent only when a setting enables it, SHALL keep today's router behavior and tests unchanged when it is off, and SHALL state the active mode at startup.

#### Scenario: Default configuration
- **WHEN** the gateway starts with no agent-mode setting
- **THEN** runs use the router and the existing tests pass unchanged

#### Scenario: Agent mode enabled
- **WHEN** the setting is on
- **THEN** runs use the agent loop and startup output says so

### Requirement: Sign-in is real and has no bypass
The system SHALL let a user reach an authenticated run only through the confirmed magic-link flow, SHALL add no unauthenticated route that issues a session, and SHALL refuse the development mail adapter outside development.

#### Scenario: No session
- **WHEN** a request to a run route has no valid cookie, origin or proof
- **THEN** it is refused with no workflow effect

#### Scenario: Production start with the development adapter
- **WHEN** the gateway starts in production configured with the console adapter
- **THEN** startup fails and names the setting

### Requirement: A request reaches the provision sub-agent through the agent
The system SHALL let the agent call the `provision` tool for a provisioning request, SHALL run it under the actor's session and the existing tenant and grant checks, and SHALL take scope from the resolved context and not from the model's output.

#### Scenario: Provisioning request
- **WHEN** a signed-in user asks for a static website
- **THEN** the agent calls `provision` and the user sees its question or outcome

#### Scenario: Words name another scope
- **WHEN** the model passes a scope the actor does not hold
- **THEN** the tool refuses the call as invalid arguments, the resolved context is used, and nothing is widened

### Requirement: An answered question resumes the same request
The system SHALL present a question from the tool through the existing form card, SHALL accept the answer once from the same actor, and SHALL resume the same request with the answer.

#### Scenario: Missing hostname
- **WHEN** the tool asks for a hostname and the user answers
- **THEN** the same request continues with the answer

#### Scenario: Answer repeated
- **WHEN** the same answer is submitted twice
- **THEN** the second is refused and the state advances once

### Requirement: Outcomes are honest
The system SHALL show "no authorized target" when the actor holds no grant for the requested scope, SHALL NOT show a plan or an approval control for it, and SHALL apply, seal or execute nothing in this slice.

#### Scenario: No grant
- **WHEN** a user without a grant asks to provision
- **THEN** the outcome says no authorized target and offers no plan or approve control

### Requirement: Failures end with a message
The system SHALL stop a run that exceeds its budget, receives a malformed tool call, or meets a model error with a short user-visible message, SHALL leave the pending question and draft unchanged, and SHALL NOT return an unhandled server error.

#### Scenario: Model error
- **WHEN** the model call fails during a run
- **THEN** the user sees a short message and the next message works

#### Scenario: Step cap
- **WHEN** the model keeps calling tools past the step limit
- **THEN** the run stops with a message and no further tool runs

### Requirement: The slice is proven by a recorded run
The system SHALL keep a recorded scripted conversation and a browser-flow test over a mock transport as the proof of each step, SHALL keep real-model trials out of the automated suite, and SHALL report a real-model trial with its transcript and what failed.

#### Scenario: Scripted conversation
- **WHEN** the recorded conversation is replayed through the gateway test client
- **THEN** the same events and outcome are produced without credentials

#### Scenario: Real-model trial
- **WHEN** a person runs the manual trial
- **THEN** its transcript is saved and any failure is reported, not hidden
