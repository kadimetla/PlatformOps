## ADDED Requirements

### Requirement: Classification consults the request catalog before the model tier
The system SHALL, after the deterministic prefix tier misses and before the
model tier, consult the request catalog through the configured matcher. A
catalog result SHALL only supply an intent or a set of offered choices, and
the model tier SHALL run unchanged whenever the catalog does not resolve the
request.

#### Scenario: Prefix tier still wins
- **WHEN** the request text matches a deterministic prefix
- **THEN** the prefix tier resolves it and neither the catalog nor the model is consulted

#### Scenario: Catalog does not resolve
- **WHEN** the catalog yields no auto-route and no suggestion
- **THEN** the model tier classifies the request exactly as before
