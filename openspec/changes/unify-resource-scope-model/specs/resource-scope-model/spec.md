## ADDED Requirements

### Requirement: Authorization records reference registered scope nodes
The system SHALL express grants, policy ceilings, approval requests and group
mappings in terms of registered Resource Scope nodes referenced by identifier,
and SHALL NOT accept free-text organization, business-unit, project or
workspace segments as an authorization target.

#### Scenario: Grant names a registered node
- **WHEN** a grant is created for a registered team
- **THEN** it applies to that team and its registered descendants
- **AND THEN** it does not apply to a sibling team

#### Scenario: Free-text segments are rejected
- **WHEN** a record names a scope only by free-text segments
- **THEN** the system rejects it and grants nothing

### Requirement: Ancestor matching replaces segment wildcards
The system SHALL match a ceiling or grant by registered ancestry, and the most
specific registered match SHALL take precedence. An unregistered or inactive
node SHALL NOT match.

#### Scenario: More specific ceiling wins
- **WHEN** a project ceiling and an organization ceiling both apply
- **THEN** the project ceiling decides, and a deny at any level still denies

#### Scenario: Inactive node does not match
- **WHEN** the registered node is suspended or retired
- **THEN** records under it grant nothing

### Requirement: User-visible scope text comes from one projection
The system SHALL derive every user-visible scope string from the registered
slugs through one server-side projection, and SHALL NOT parse such a string back
into a target.

#### Scenario: Approval prompt shows the canonical form
- **WHEN** an approval is requested for a registered environment
- **THEN** the prompt shows the projected `org:bu:team/project/env` form
- **AND THEN** it does not use the retired `workspace` term
