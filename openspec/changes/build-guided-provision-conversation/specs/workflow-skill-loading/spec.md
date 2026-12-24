## ADDED Requirements

### Requirement: Skills are reviewed files allow-listed per stage
The system SHALL load skills only from reviewed repository files and SHALL expose to a stage only the skills its configuration names. It SHALL refuse a request for any other skill name.

#### Scenario: Request for an unlisted skill
- **WHEN** the model asks to load a skill the current stage does not name
- **THEN** the request is refused and nothing is loaded

#### Scenario: Stage sees only its own skills
- **WHEN** a stage is configured with one skill
- **THEN** only that skill's name and description appear in the model's context

### Requirement: Skills disclose progressively
The system SHALL put only each allowed skill's name and description in the model's context, SHALL load a skill body only when the model requests it, and SHALL load a reference file only when the model requests it.

#### Scenario: Start of a run
- **WHEN** a run starts
- **THEN** the context holds descriptions only and no skill body or reference file

### Requirement: References are read-only and confined
The system SHALL confine reference reads to the skill's own directory, SHALL refuse path traversal and symbolic links that leave it, and SHALL NOT execute any script bundled with a skill.

#### Scenario: Path traversal
- **WHEN** a reference path resolves outside the skill's directory
- **THEN** the read is refused

#### Scenario: Skill bundles a script
- **WHEN** a skill directory contains a script
- **THEN** it is never executed and is not offered as a tool

### Requirement: Skills grant no tools or authority
The system SHALL take tool availability only from code configuration and SHALL ignore any allowed-tools or similar field in a skill's frontmatter when granting access.

#### Scenario: Skill lists a mutating tool
- **WHEN** a skill's frontmatter names a mutating tool
- **THEN** the tool is not made available to the model

### Requirement: A malformed skill fails startup and every load is recorded
The system SHALL fail startup when an allow-listed skill lacks a name or description or its frontmatter cannot be parsed, and SHALL expose the name and content hash of every loaded skill to the audit record.

#### Scenario: Skill without a description
- **WHEN** an allow-listed skill has no description
- **THEN** startup fails and names the skill

#### Scenario: Skill loaded during a run
- **WHEN** the model loads a skill
- **THEN** the audit record gains the skill's name and content hash
