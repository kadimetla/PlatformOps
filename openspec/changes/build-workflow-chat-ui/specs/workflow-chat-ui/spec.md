# Workflow chat UI

## ADDED Requirements

### Requirement: The UI presents workflow context without authority

The system SHALL render identity, selected organization, and active workflow
context from a safe server projection. It SHALL NOT render tokens, grants,
provider accounts, or authorization decisions as client-controlled state.

#### Scenario: Guest opens chat

- **WHEN** no validated browser session exists
- **THEN** the header shows Guest and only public workflow choices
- **AND THEN** those choices are the ones the server marks for the guest
  audience, not a list held by the client

#### Scenario: Context shows the canonical display form

- **WHEN** a member has an authorized context selected
- **THEN** the header shows the server-projected `org:bu:team/project/env`
  form, truncated at the deepest resolved level
- **AND THEN** the client never parses that string back into a target

### Requirement: Workflow interactions use typed surfaces

The system SHALL render only allow-listed message, status, form, selector,
review, Work-row, and findings surfaces from validated server events.

#### Scenario: Provision workflow needs a target

- **WHEN** a workflow returns a scope selector
- **THEN** the UI submits only a server-provided scope ID through the workflow
  resume boundary

### Requirement: Work UI does not create approval authority

The system SHALL route work actions to the existing workflow-owned handler and
SHALL not approve, assign, or complete an item based on opening a Work row or
rendering a card.

#### Scenario: Reviewer opens a Work item

- **WHEN** an authorized reviewer opens a pending item
- **THEN** the underlying workflow re-evaluates reviewer authorization before
  accepting any decision

### Requirement: Work queues are server-projected

The system SHALL present My requests, Needs my review, Needs my action,
Architecture reviews, and Completed only from a safe server projection. It
SHALL NOT derive queue membership from local conversation history, browser role
claims, or client-side filters.

#### Scenario: A reviewer loses eligibility while Work is open

- **WHEN** a previously visible review item is opened after eligibility changes
- **THEN** the server withholds the item or the workflow denies the action
- **AND THEN** the UI does not report a completed decision

#### Scenario: The queue projection is unavailable

- **WHEN** the Work projection cannot be loaded
- **THEN** the UI shows an unavailable state
- **AND THEN** it lists no items derived from local conversation history

### Requirement: Context display does not claim an unresolved target

The system SHALL distinguish a selected organization/project context from a
resolved provisioning environment or Resource Scope. While the workflow awaits
environment selection, the UI MAY show the authorized project context but
SHALL NOT display an environment as selected.

#### Scenario: Provisioning requires environment selection

- **WHEN** a provision workflow is waiting for the user to choose an
  environment
- **THEN** the header and compact workflow projection show that environment
  selection is still needed
- **AND THEN** they do not claim that production or another environment is
  resolved

### Requirement: Connection and session states are distinct and safe

The system SHALL present distinct loading, empty, error, disconnected, and
session-expired states and SHALL keep an unsent draft across a session expiry.
After re-authentication it SHALL re-read pending workflow state from the server
and SHALL NOT resume an interrupt from client memory.

#### Scenario: The stream drops mid-run

- **WHEN** the connection is lost while a run is in flight
- **THEN** the UI shows a disconnected state with a retry action
- **AND THEN** it does not report the run as completed

#### Scenario: The session expires with a draft

- **WHEN** the session expires while the composer holds an unsent draft
- **THEN** the UI prompts for sign-in and keeps the draft
- **AND THEN** after sign-in the pending interrupt is re-read from the server

### Requirement: Unknown or malformed surfaces fail closed

The system SHALL render nothing actionable for a surface whose type, schema, or
action is not on the allow-list, SHALL show a safe notice that the content
cannot be displayed, and SHALL NOT forward an action it does not recognize.

#### Scenario: An unknown surface type arrives

- **WHEN** a server event carries a surface type the UI does not know
- **THEN** the UI shows the cannot-be-displayed notice and no controls

#### Scenario: An action the interrupt did not offer

- **WHEN** a surface offers an action that is not part of the pending interrupt
- **THEN** the UI does not submit it

### Requirement: Conversations are server-owned and resumable

The system SHALL list, create, and resume conversations from server projections
and SHALL treat browser storage as a cache with no authority over membership,
queue, or interrupt state.

#### Scenario: Reload during a pending clarification

- **WHEN** the page is reloaded while a clarification is pending
- **THEN** the conversation reopens and the clarification is shown again from
  server state
- **AND THEN** answering it resumes the same run

### Requirement: One active run per conversation

The system SHALL allow at most one active run per conversation, SHALL block
duplicate submission while a run or resume is in flight, and SHALL submit an
answer to a given interrupt at most once.

#### Scenario: A choice is clicked twice

- **WHEN** a user activates the same choice twice in quick succession
- **THEN** one resume is submitted and the card shows the answer as sent

#### Scenario: A message is sent during a run

- **WHEN** a run is in flight
- **THEN** the composer does not start a second run

### Requirement: Server text is rendered as text

The system SHALL render server-provided message, label, and finding text as
plain text, SHALL NOT interpret it as HTML or script, and SHALL NOT turn
unvalidated URLs into active links.

#### Scenario: A message contains markup

- **WHEN** server text contains HTML tags or a script element
- **THEN** it is shown literally and nothing executes

### Requirement: Intake outcomes show results, not matching internals

The system SHALL show a routed workflow or offered choices through the existing
typed surfaces, SHALL submit only an offered choice identifier, and SHALL NOT
display match scores, thresholds, entry diagnostics, or model details.

#### Scenario: An ambiguous request offers choices

- **WHEN** intake offers up to three choices for an ambiguous request
- **THEN** the UI renders them as one selector and submits only the chosen
  offered identifier

#### Scenario: A request is routed without a question

- **WHEN** intake routes a request with high confidence
- **THEN** the UI shows which workflow it was routed to
- **AND THEN** no score or diagnostic appears

### Requirement: The UI is accessible and responsive

The system SHALL be fully operable by keyboard, SHALL return focus to the
composer or the next actionable element after a submit, SHALL announce status
changes to assistive technology, and SHALL keep the composer reachable at
tablet and mobile widths.

#### Scenario: A clarification answered by keyboard only

- **WHEN** a user answers a selector using only the keyboard
- **THEN** the answer is submitted and focus moves to the next actionable
  element

#### Scenario: Mobile width

- **WHEN** the viewport is mobile width
- **THEN** navigation is a drawer and the composer stays pinned and reachable

### Requirement: Architecture-review findings are read-only

The system SHALL present architecture-review findings with their citations as
read-only surfaces, and SHALL send a request-change action to the owning
workflow and report it only after the workflow confirms it.

#### Scenario: A reviewer requests a change

- **WHEN** a reviewer activates request-change on a finding
- **THEN** the UI shows the request as pending until the workflow confirms it
- **AND THEN** the finding itself is unchanged

### Requirement: The composer offers a capability picker
The system SHALL show a picker in the composer that lists the server-projected capabilities grouped by category with each one's description and status. It SHALL show planned items as unselectable, SHALL NOT add, reorder or hide items on its own, and SHALL still allow free text without a selection.

#### Scenario: Member opens the picker
- **WHEN** a member opens the picker
- **THEN** the items appear grouped with descriptions and statuses, and planned items cannot be chosen

#### Scenario: Guest opens the picker
- **WHEN** a guest opens the picker
- **THEN** only the items the server returned appear, with no disabled placeholders for member-only capabilities

#### Scenario: Nothing is chosen
- **WHEN** a member sends text with no capability chosen
- **THEN** the message is sent without a capability and the existing intake handles it

### Requirement: A conversation stays on one flow and offers a new conversation for another
The system SHALL keep a conversation on the flow chosen first, SHALL answer questions raised during the work inside it, and SHALL offer a new conversation when the user chooses a different flow, leaving the current conversation and its pending question unchanged.

#### Scenario: Different flow chosen
- **WHEN** a user chooses a different flow in the picker during a conversation
- **THEN** a new conversation is offered and the current one is unchanged

#### Scenario: Question during the work
- **WHEN** a user asks a security or compliance question while a field question is pending
- **THEN** the answer appears in the same conversation and the field question stays answerable

### Requirement: Sub-flow results are labeled as advice or as a gate
The system SHALL render a sub-flow result as advice with its citations or as a gate result with its rule IDs, SHALL label advice as not authorization, and SHALL NOT render a sub-flow result as an approval or as a control that applies a change.

#### Scenario: Advisory finding
- **WHEN** a security finding is shown
- **THEN** it carries its citation and the label "advice, not authorization"

#### Scenario: Gate failure
- **WHEN** a compliance check fails
- **THEN** the plan card shows the failing rule IDs and offers no way to proceed past it
