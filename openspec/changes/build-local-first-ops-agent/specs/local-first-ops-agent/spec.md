## ADDED Requirements

### Requirement: Local mode needs only a model and a named profile
The system SHALL start a local chat with no gateway, database or PlatformOps sign-in, SHALL support AWS, Azure and GCP through the person's own command-line sign-in, SHALL refuse to start without an explicitly named profile, subscription or project, and SHALL print the identity it will use before the first prompt.

#### Scenario: No profile named
- **WHEN** local chat starts without a profile setting
- **THEN** it exits with a message that names the setting and starts no model call

#### Scenario: Identity shown
- **WHEN** the profile resolves
- **THEN** the signed-in account and target are printed before the first prompt

### Requirement: The local web page is for this machine only
The system SHALL serve the local web chat on the loopback address only, SHALL require a one-time token for every run, and SHALL refuse a request that names another host or origin.

#### Scenario: Another website
- **WHEN** a page from another origin, or a request without the token, asks for a run
- **THEN** it is refused and no model or cloud command runs

### Requirement: The person can switch cloud and target
The system SHALL let the person change a conversation's cloud and target by a typed command, SHALL keep the current one when the new one cannot be read, SHALL give the model no way to change it, and SHALL NOT carry earlier turns from one target into questions about another.

#### Scenario: A switch
- **WHEN** the person switches a conversation to another subscription
- **THEN** later tool calls use it and other conversations keep theirs

### Requirement: Read-only is enforced in code
The system SHALL expose only tools for an explicit, fixed set of read operations, SHALL register no tool that creates, changes or deletes, SHALL offer no generic API-call tool, and SHALL keep this true however broad the profile is.

#### Scenario: A broad profile
- **WHEN** the profile could delete a bucket
- **THEN** no registered tool can request it and the model cannot name one

### Requirement: The model cannot widen what is called
The system SHALL validate every tool call against typed inputs, SHALL refuse unknown names and extra fields, and SHALL return only a fixed projection of each result, capped in size.

#### Scenario: Extra field
- **WHEN** the model passes an argument a tool does not define
- **THEN** the call is refused and nothing is requested from the cloud

### Requirement: The cloud's permissions are the authority
The system SHALL grant nothing the profile lacks, SHALL show a cloud refusal as a short message, and SHALL tell the person to sign in to the cloud again when its session has expired.

#### Scenario: Access denied
- **WHEN** the cloud refuses a read
- **THEN** the chat says the profile cannot read that and the next message works

#### Scenario: Expired cloud session
- **WHEN** the profile's session has expired
- **THEN** the chat names the sign-in command to run

### Requirement: Nothing is stored or sent to an organization
The system SHALL keep the conversation in memory only, SHALL make no call to a gateway, and SHALL itself start only the configured model endpoint, the chosen cloud's fixed read commands, and that cloud's sign-in command when the person asks for it.

#### Scenario: Sign in
- **WHEN** the person types the sign-in command
- **THEN** the cloud's own sign-in runs and PlatformOps receives no password or token

#### Scenario: Exit
- **WHEN** the person quits
- **THEN** no transcript, credential or state remains

### Requirement: Local mode is honest about its limits
The system SHALL state at start that local mode is read-only with no approval or audit, SHALL say which model endpoint receives the conversation and tool results, and SHALL answer a request to change something by saying it cannot and that the organization path is needed.

#### Scenario: A change request
- **WHEN** the person asks to create a bucket
- **THEN** the agent says local mode is read-only and nothing is changed

### Requirement: Failures end with a short message
The system SHALL answer a model error, a cap or a cloud error with one short message that contains no credential, and the next message SHALL work.

#### Scenario: Model error
- **WHEN** the model call fails
- **THEN** one short message appears and the next message works
