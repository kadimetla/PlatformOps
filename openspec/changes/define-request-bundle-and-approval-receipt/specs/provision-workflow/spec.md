## ADDED Requirements

### Requirement: Execution requires a verified durable receipt bound to the sealed plan
The system SHALL execute a provision plan only after reading a durable,
unexpired, unrevoked approval receipt bound to the sealed plan's digests from
the trusted repository and verifying its binding and signature. Execution
SHALL NOT accept a receipt supplied by a caller, and fake execution evidence
SHALL NOT satisfy this requirement.

#### Scenario: No durable receipt
- **WHEN** execution is requested for a plan with no stored receipt
- **THEN** execution is denied

#### Scenario: Caller-supplied receipt
- **WHEN** a caller passes a receipt directly to execution
- **THEN** it is ignored and the repository lookup decides
