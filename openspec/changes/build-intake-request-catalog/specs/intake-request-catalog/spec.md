## ADDED Requirements

### Requirement: The request catalog is reviewed, versioned and authority-free
The system SHALL load predefined requests from a versioned catalog whose
entries have a unique stable ID, a version, an audience, a current `Intent`,
and at least five example utterances. It SHALL reject an entry that names a
route, scope, organization, grant, principal, or approval outcome, and SHALL
refuse to start with an invalid catalog.

#### Scenario: Entry carries an authority field
- **WHEN** a catalog entry contains a scope, grant, route, or approval field
- **THEN** loading fails and no matcher is built

#### Scenario: Entry names an unknown intent
- **WHEN** a catalog entry's intent is not a current `Intent` value
- **THEN** loading fails

### Requirement: Candidates are limited to the caller's audience before ranking
The system SHALL restrict matching to entries visible to the caller's
audience before computing any score. A guest SHALL NOT have a member-only
entry scored, ranked, or reflected in any returned value.

#### Scenario: Guest request resembles a member-only entry
- **WHEN** a guest submits text most similar to a member-only entry
- **THEN** that entry is not returned, scored, or named
- **AND THEN** intake continues with guest-visible entries or the model tier

### Requirement: A catalog match suggests an intent and never decides a route
The system SHALL use a catalog match only to supply an `Intent`. Route
resolution, approval gating and authorization SHALL be unchanged and SHALL
run after classification.

#### Scenario: Catalog match for a mutating request
- **WHEN** a catalog entry for `provision` auto-routes
- **THEN** `resolve_route` still decides the route and `approval_required`
- **AND THEN** nothing executes during intake

### Requirement: Confidence bands decide between routing, suggesting and falling through
The system SHALL treat a match as auto-route only when its score meets the
configured high threshold and its margin over the next candidate meets the
configured margin. It SHALL offer at most three catalog choices when only the
low threshold is met, and SHALL otherwise continue to the model tier.

#### Scenario: Clear match
- **WHEN** the top score and margin meet the auto-route condition
- **THEN** intake returns that entry's intent with the entry ID, version and score as evidence

#### Scenario: Uncertain match
- **WHEN** the top score is between the low and high thresholds
- **THEN** intake asks the user to choose among up to three offered entries

#### Scenario: Weak match
- **WHEN** no score meets the low threshold
- **THEN** intake uses the model tier unchanged

### Requirement: Only offered catalog IDs are accepted as a resume choice
The system SHALL record the entry IDs it offered for a pending catalog
clarification and SHALL route a resume answer directly only when it equals
one of them. Any other answer SHALL follow the existing clarification
behavior.

#### Scenario: Answer is an offered ID
- **WHEN** a resume answer equals one of the offered entry IDs
- **THEN** intake routes that entry's intent without a matcher or model call

#### Scenario: Answer is an ID that was not offered
- **WHEN** a resume answer names a catalog ID that was not offered
- **THEN** it is treated as ordinary text and re-classified, not routed as that entry

### Requirement: The embedding matcher is disabled until evaluated against a baseline
The system SHALL ship a keyword baseline matcher and an evaluation harness
over a labeled request set. It SHALL keep the embedding matcher disabled by
default and SHALL allow enabling it only when the evaluation shows it
exceeds the baseline with zero wrong auto-routes at the configured thresholds.

#### Scenario: Embedding matcher not yet evaluated
- **WHEN** no passing evaluation report exists
- **THEN** only the keyword matcher is used

#### Scenario: Wrong auto-route in evaluation
- **WHEN** the evaluation shows any wrong auto-route at the configured high threshold
- **THEN** the embedding matcher is not enabled until the threshold is raised and the evaluation passes

### Requirement: Matching failures fall through and diagnostics omit request text
The system SHALL fall through to the model tier on any matcher or
embedding-provider error and SHALL NOT auto-route in that case. It SHALL
record entry ID, version and score as evidence and SHALL NOT record the raw
request text in matcher diagnostics.

#### Scenario: Embedding provider unavailable
- **WHEN** the embedding provider raises an error
- **THEN** intake continues with the model tier and no catalog route is taken

#### Scenario: Diagnostics for a match
- **WHEN** a match is logged
- **THEN** the record holds the entry ID, version and score and not the user's text

### Requirement: Matcher scores share one range
The system SHALL require every matcher to return scores in the closed
interval from 0 to 1 and SHALL apply one decision function and one set of
thresholds to all matchers. It SHALL reject a score outside that range.

#### Scenario: Score outside the range
- **WHEN** a matcher returns a score below 0 or above 1
- **THEN** the match is rejected and intake falls through

### Requirement: The shipped matcher is the smallest that passes evaluation
The system SHALL run each candidate matcher through the evaluation on the
development split, report the finalist once on the holdout split, and ship
the smallest candidate with zero wrong auto-routes whose assisted coverage is
not worse than the keyword baseline. It SHALL NOT tune thresholds on the holdout split.

#### Scenario: A smaller model passes
- **WHEN** a smaller candidate passes the gate and a larger one does not improve on it
- **THEN** the smaller candidate is the one enabled

#### Scenario: Threshold chosen from the holdout
- **WHEN** a threshold is changed after viewing holdout results
- **THEN** the evaluation is invalid and is rerun without using the holdout

### Requirement: Entries describe themselves and may name requests that must not route
The system SHALL require each entry to have a non-blank description of what it
is for and not for, and SHALL support reviewed no-match anchors. It SHALL fall
through when a request's best vector is a no-match anchor. A description or
anchor SHALL carry no authority and SHALL NOT cause a route.

#### Scenario: Request nearest a no-match anchor
- **WHEN** a request's best-scoring vector belongs to a no-match anchor
- **THEN** intake falls through to the model tier and takes no catalog route

#### Scenario: Description copied into a labeled case
- **WHEN** a positive labeled case is nearly identical to an entry description
- **THEN** the labeled set is rejected as copied from the catalog

### Requirement: The embedding cache holds only authored text
The system SHALL cache embeddings only for authored catalog text and the
labeled set, keyed by model name, model revision and a hash of the text, and
SHALL re-embed on any mismatch. It SHALL NOT write a user's request to the
cache and SHALL treat the cache as derived data that is not committed.

#### Scenario: Model revision changes
- **WHEN** the configured model revision differs from a cached record's
- **THEN** the text is re-embedded and the old record is not used

#### Scenario: A user request is matched
- **WHEN** a request is embedded at call time
- **THEN** its vector and text are not written to the cache

### Requirement: Combined scores keep their magnitude
The system SHALL combine matchers only by a weighted sum of normalized
scores, with the weight chosen on the development split, and SHALL NOT use
rank-only fusion for the band decision. It SHALL build a combined matcher only
when no single matcher passes the gate.

#### Scenario: A single matcher passes
- **WHEN** one matcher alone passes the gate
- **THEN** no combined matcher is built

#### Scenario: Two scores with different sizes
- **WHEN** one matcher gives 0.95 and another 0.55 for the same entry
- **THEN** the combined score reflects both magnitudes and not only their ranks
