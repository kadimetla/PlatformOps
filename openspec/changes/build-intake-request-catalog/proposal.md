## Why
Intake classifies free text with a deterministic prefix tier and then one
LLM `select_intent` call (`workflows/intake/nodes.py`). Common ops requests
("I need a static site", "what can I access?") all pay for a model call and
can be misclassified, and the same wording never produces a reviewable,
repeatable result. The chat UI (`build-workflow-chat-ui`) also has no source
of starter suggestions, and a TUI has no command palette to draw on.

A reviewed catalog of predefined requests, matched by similarity, gives
intake a cheap, auditable middle tier and a single list that every frontend
can show. Similarity must only *suggest*: `docs/CLOUD_STACK_CATALOG.md`
already states that similarity answers "what might fit?", never "may this
actor do it?", and `docs/INTAKE_HITL_ROUTING.md` requires that intake never
executes the request.

## What Changes
- Add a versioned, PR-reviewed **request catalog**: entries carry an ID,
  example utterances, the `Intent` they map to, optional non-authority slot
  hints, and an audience (`guest` or `member`).
- Add a `RequestMatcher` boundary with a **keyword baseline** first and an
  **embedding matcher** second, evaluated against a labeled request set
  before the embedding matcher can be enabled.
- Insert a catalog tier into `classify_workflow` between the prefix tier and
  the LLM tier. Confidence bands decide: auto-route the intent, offer up to
  three catalog choices through the existing clarification surface, or fall
  through to the LLM.
- Record the matched entry ID, version and score as `IntakeDecision.evidence`.
- Keep `resolve_route`, approval gating and every authorization check
  unchanged: the catalog supplies an `Intent` only, never a route, scope, or
  grant.

## Capabilities
### New Capabilities
- `intake-request-catalog`: the catalog contract, audience pre-filtering,
  matcher boundary, confidence bands, and the evaluation gate.

### Modified Capabilities
- `intake-classification` (baseline is
  `openspec/changes/build-intake-workflow/specs/intake-classification/spec.md`,
  not yet archived): classification may consult the request catalog after the
  prefix tier and before the model tier.

## Impact
- New `workflows/intake/request_catalog.py` (schema, loader, matcher
  boundary), a catalog data file, an evaluation script and labeled set, and
  a small change to `workflows/intake/nodes.py` and `harness/core.py` for
  validated catalog-choice resumes.
- No change to `resolve_route`, `gateway/`, session auth or transports.
- Out of scope: FAISS, Chroma or pgvector stores; organization- or
  role-specific catalog entries; new `Intent` values; UI work beyond reusing
  the existing selector surface.
