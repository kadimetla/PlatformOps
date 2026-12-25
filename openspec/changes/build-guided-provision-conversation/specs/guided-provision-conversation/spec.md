## ADDED Requirements

### Requirement: The conversation collects typed inputs into a server-owned draft
The system SHALL keep an unsealed provision draft as server-owned state and SHALL update it only through allow-listed draft tools. It SHALL NOT treat transcript text, a model statement or a remembered preference as a decision, an approval or an authorization.

#### Scenario: Model claims approval
- **WHEN** the model's reply says the request is approved
- **THEN** the draft, the plan and every approval record are unchanged

#### Scenario: Conversation resumes after a restart
- **WHEN** a conversation resumes
- **THEN** the draft is read from server state and is not rebuilt from the transcript

### Requirement: Draft patches are validated candidates
The system SHALL validate each patch against the selected profile's typed request schema and SHALL reject any field outside it, including scope, binding, provider, account, policy and approval fields. It SHALL return a structured error to the model and leave the draft unchanged.

#### Scenario: Patch names a scope
- **WHEN** the model submits a patch that sets a scope, provider or approval field
- **THEN** the patch is rejected, the draft is unchanged, and the model receives a structured error

#### Scenario: Patch has an invalid value
- **WHEN** a patch value fails the field's schema
- **THEN** the patch is rejected and the draft is unchanged

### Requirement: Scope comes from the resolved context, not the conversation
The system SHALL take the active scope from the gateway's resolved control-plane context. When a user asks for another environment, the conversation SHALL ask them to change context and SHALL NOT alter the resolved scope or the draft's target.

#### Scenario: User types a different environment
- **WHEN** the resolved context is staging and the user types "use prod"
- **THEN** the conversation asks the user to switch context and the scope stays staging

### Requirement: Code decides completeness and asks for gaps through forms
The system SHALL decide completeness by checking the profile schema's required fields in code, and SHALL ask each missing field through a form card generated from that schema. A model statement that the draft is complete SHALL NOT start preflight.

#### Scenario: A required field is missing
- **WHEN** the draft lacks a required field
- **THEN** a form card for that field is generated from the schema and preflight does not start

#### Scenario: Model says the draft is complete
- **WHEN** the model says it is complete while a required field is missing
- **THEN** the preflight request is refused

### Requirement: Preflight is requested from the draft and stays deterministic
The system SHALL run the existing typed preflight and plan sealing from the completed draft only. The model SHALL NOT supply tasks, resource types, bindings or a plan. On a failed check it SHALL return a non-sensitive reason to the model for a bounded number of revisions, and then end with an honest outcome.

#### Scenario: Validation fails repeatedly
- **WHEN** the draft fails deterministic checks until the retry bound is reached
- **THEN** the run ends with a plain explanation and no plan

#### Scenario: No authorized target
- **WHEN** the user has no authorized target for the draft
- **THEN** the outcome says so, no plan is produced, and no grant or policy detail reaches the model

### Requirement: Corrections after a plan exists use the revision flow
The system SHALL treat a conversational correction after a plan is sealed as a candidate patch for user confirmation and SHALL hand a confirmed correction to the provision revision flow. It SHALL NOT edit a sealed plan, its input snapshot or its approval.

#### Scenario: Environment changed after the plan
- **WHEN** a user asks to change the environment after a plan is sealed
- **THEN** the conversation asks for confirmation and a confirmed change becomes a new revision, and the earlier approval does not apply to it

### Requirement: Each run is bounded and single-flight
The system SHALL cap steps and tokens for each run, SHALL allow one active run per conversation, and SHALL stop with a clear message and the draft preserved when a cap is reached.

#### Scenario: Budget exhausted
- **WHEN** a run reaches its step or token cap
- **THEN** it stops with a clear message and the draft is preserved

#### Scenario: Second submit during a run
- **WHEN** a new message arrives while a run is active
- **THEN** it is refused or queued and no second run starts

### Requirement: The conversation is auditable without storing secrets
The system SHALL record each tool call, accepted and rejected patch, validation outcome, and the name and content hash of each loaded skill. It SHALL NOT record credentials, grants or provider bindings.

#### Scenario: Audit record after a run
- **WHEN** a run finishes
- **THEN** the record lists its tool calls, validation outcomes and loaded skills, and holds no credential or grant

### Requirement: Cross-cutting questions are answered inside the same conversation
The system SHALL answer security, compliance, data-protection and access questions raised during provisioning through the provisioning agent's tools or its reviewer, with the current draft, inside the same conversation. It SHALL leave a pending question pending and answerable, and SHALL treat a typed message as a turn while a question is pending.

#### Scenario: Security question mid-request
- **WHEN** a user asks whether the draft is secure while a hostname question is pending
- **THEN** the reviewer answers from the draft snapshot and the hostname question stays pending and answerable

#### Scenario: Repeated answer
- **WHEN** the same answer to a pending question is submitted twice
- **THEN** the second is refused as already answered and the state advances once

### Requirement: Compliance is a deterministic gate
The system SHALL evaluate compliance with code against the draft through a read-only tool, SHALL show failures with their rule IDs on the plan card, SHALL block preflight while a required check fails, and SHALL NOT let a model judgment pass or fail a check.

#### Scenario: Required check fails
- **WHEN** a compliance rule fails for the draft
- **THEN** preflight is blocked, the rule ID is shown, and no model output can clear it

### Requirement: Access and status lookups are read-only and own-scope
The system SHALL answer access and status questions from existing projections through a read-only tool, SHALL return only the asking actor's own grants and requests, and SHALL NOT disclose another actor's access or an unauthorized target's existence.

#### Scenario: Asking about access
- **WHEN** a user asks what they can access
- **THEN** only their own grants are listed and no other actor's access appears

### Requirement: The reviewer is independent, read-only and typed
The system SHALL run the reviewer in its own context with only the draft snapshot, a skill name and the question, SHALL give it no mutating tool, no script execution and a step and token budget, and SHALL accept only a schema-validated result of findings, open questions and an optional candidate patch.

#### Scenario: Output tries to instruct
- **WHEN** a reviewer result contains text that asks the conversation to approve or apply
- **THEN** it is treated as data, shown as a finding, and changes nothing

#### Scenario: Budget exceeded
- **WHEN** the reviewer reaches its step or token cap
- **THEN** it stops with a clear message and the draft is unchanged

### Requirement: Advice is cited, labeled, and never approval
The system SHALL cite a curated source for each advisory finding or state that none exists, SHALL label advisory results as advice and not authorization, and SHALL apply a candidate patch only through the same validation as a user edit.

#### Scenario: No curated source
- **WHEN** the reviewer has no source for a question
- **THEN** it says so and makes no claim of policy

#### Scenario: Candidate patch
- **WHEN** the reviewer proposes a patch
- **THEN** the patch is validated like a user edit and is applied only if valid

### Requirement: Consult calls are recorded
The system SHALL record each tool call and each reviewer call with its name, the skill and version for a review, an input digest and an output digest with the conversation, and SHALL NOT record secrets or credentials.

#### Scenario: Plan traced to advice
- **WHEN** a plan is sealed after a consult
- **THEN** the record lists the consults with their digests
