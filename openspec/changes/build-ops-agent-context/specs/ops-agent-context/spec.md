## ADDED Requirements

### Requirement: Memory is scoped by trusted keys
The system SHALL key every memory record by organization and user, and conversation context also by thread, taking each from the resolved actor and scope and never from message text or a tool argument, and SHALL refuse a read or write that lacks a required key.

#### Scenario: Same thread id, different people
- **WHEN** two users use the same thread id
- **THEN** neither can read the other's conversation context

#### Scenario: A key supplied by the model
- **WHEN** a tool argument or message names another user or organization
- **THEN** it is ignored or refused and the actor's own keys are used

### Requirement: Conversation context is kept and bounded
The system SHALL store each turn and give the loop the most recent turns that fit a token budget, SHALL replace older turns in the prompt with a summary that records the ids of the turns it covers, and SHALL keep the original turns until retention ends.

#### Scenario: A follow-up
- **WHEN** a person answers a question asked in an earlier turn
- **THEN** the model receives the earlier turn with the answer

#### Scenario: Over budget
- **WHEN** conversation context exceeds the budget
- **THEN** older turns appear as a summary with source ids and the recent turns are verbatim

#### Scenario: Summary fails
- **WHEN** summarising fails
- **THEN** the prompt keeps the recent turns that fit and uses no unverified summary

### Requirement: Conversation context never holds the draft
The system SHALL NOT store the draft or the pending question in memory, and SHALL load no conversation context for a new run on an expired conversation unless the person reopens it.

#### Scenario: A draft exists
- **WHEN** a draft and a pending question exist
- **THEN** they are only in the conversation state store, not in any memory record

### Requirement: Facts are typed, sourced and versioned
The system SHALL store a fact with a kind, a subject, a value, a source level of admin, user-stated or inferred, at least one applicability tag, and a version, SHALL supersede an old value with a new one while keeping the old with who changed it and when, and SHALL refuse a fact with no tag.

#### Scenario: A changed preference
- **WHEN** a person's stored region preference changes
- **THEN** the new value is current and the old value remains in the fact's history

#### Scenario: No tag
- **WHEN** a fact is written without an applicability tag
- **THEN** the write is refused

### Requirement: Only code writes memory
The system SHALL write a user fact only after the person confirms it, SHALL read organization facts only from reviewed repository files, and SHALL register no tool that writes organization memory.

#### Scenario: A proposed preference
- **WHEN** the model proposes a preference
- **THEN** it is stored only after the person confirms it

#### Scenario: Organization memory
- **WHEN** the registry is listed
- **THEN** no tool writes an organization fact

### Requirement: Recall is selective
The system SHALL, for each request, filter memory by resolved scope, person and topic before ranking, SHALL rank only within the filtered set, SHALL return at most a fixed number of items within a token budget, and SHALL return nothing when nothing matches.

#### Scenario: An unrelated fact
- **WHEN** a request concerns a static website and a stored fact concerns a database
- **THEN** the fact is not loaded

#### Scenario: The cap
- **WHEN** more items match than the cap
- **THEN** only the cap is loaded and the rest are listed as considered in the audit log

#### Scenario: Another scope or person
- **WHEN** a fact matches the topic but belongs to another scope or person
- **THEN** it is never returned

### Requirement: Memory is data, never authority
The system SHALL present recalled items as quoted, source-labelled context, and SHALL NOT use any memory to decide access, approval, scope, capability limits or an execution profile.

#### Scenario: A remembered permission
- **WHEN** a stored item says a user may approve production
- **THEN** the gateway's own checks decide and still refuse

#### Scenario: Import boundary
- **WHEN** the gateway and approval modules are inspected
- **THEN** none imports the memory package

### Requirement: Memory holds no credentials
The system SHALL refuse to store a value shaped like a credential, an access key or a bearer token, and SHALL store tool results only as fixed projections.

#### Scenario: A key in a message
- **WHEN** a turn contains an access-key-shaped value
- **THEN** it is not stored in a fact and is redacted in conversation context

### Requirement: The audit log is separate and never a prompt input
The system SHALL append one record per answer with the actor, conversation, memory item ids and skill names used, tool calls and outcomes, and the stop reason, SHALL store ids and outcomes and no message text, and SHALL give the prompt builder no path to read it.

#### Scenario: A run
- **WHEN** a run uses two memory items and one skill
- **THEN** one audit record names those ids and that skill and holds no message text

#### Scenario: Prompt isolation
- **WHEN** the prompt builder's imports are inspected
- **THEN** the audit log is not among them

### Requirement: Skills load from reviewed sources and only narrow
The system SHALL list skill names and descriptions from `skills/` at a pinned revision, SHALL load a body only when selected by code from the request topic or by a read-only tool naming a listed skill, SHALL let a skill remove tools for a run and never add one, and SHALL refuse an unlisted name.

#### Scenario: An unlisted skill
- **WHEN** the model names a skill that is not listed
- **THEN** the call is refused and nothing loads

#### Scenario: A skill naming a tool
- **WHEN** a skill's allowed tools include one not in the registry
- **THEN** the registry is unchanged

### Requirement: Skill candidates are proposed, never self-activated
The system SHALL write a candidate skill with its evidence to a review location from repeated successful runs, and SHALL NOT load a candidate until a person has merged it into `skills/`.

#### Scenario: A candidate exists
- **WHEN** a candidate skill is written
- **THEN** no run loads it

#### Scenario: After review
- **WHEN** the candidate is merged into `skills/`
- **THEN** it is listed on the next run

### Requirement: Retention and deletion are defined
The system SHALL expire each memory kind after a configured time to live, SHALL delete a person's user-level conversation context and facts on request, and SHALL keep audit records with ids and outcomes but no content after such a deletion.

#### Scenario: A deletion request
- **WHEN** a person asks to delete their memory
- **THEN** their conversation context and facts are gone and the audit records remain without content
