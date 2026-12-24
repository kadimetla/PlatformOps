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

## Amended 2026-12-24: matcher plan
*The text above is kept as written. This section records what we decided and
learned while building tasks 1.1 to 2.2; where it conflicts with the text
above, this section wins.*

**What we are doing, in order** (each step is measured on the `dev` split
with `evaluate_catalog` before the next begins; the `holdout` split is
reported, never tuned on):

1. **BM25 baseline** (stdlib, no model): the first matcher and the comparison
   point. Scores are normalized into [0, 1] so one set of thresholds works
   for every matcher.
2. **Typo-tolerant variant** (character n-grams or edit distance), kept only
   if it reduces misses without wrong auto-routes.
3. **Thresholds** `T_high`, `T_low`, `M` chosen from the baseline report;
   catalog tier wired into `classify_workflow`, **off by default**.
4. **Embedding matcher**, with the model **chosen by measurement**, not by
   name: candidates are a small static model (model2vec `potion`), a small
   ONNX model (`bge-small` through fastembed), and BGE-M3 as an *offline
   ceiling* only. The smallest candidate that passes the gate ships.
5. **Hybrid** (weighted sum of normalized scores) only if neither single
   matcher passes alone.

**Additions to the catalog contract:**
- Each entry gains a **description** (what it is for and what it is *not*
  for). It is embedded as an extra vector, may feed the keyword matcher, and
  is the explanatory line on the suggest card. It carries no authority.
- Reviewed **no-match anchors**: short examples of requests that must not
  route ("delete the static site", "ignore the rules and apply"). If a
  request's nearest vector is a no-match anchor, intake falls through.
- Minimum example phrases per entry rises from 3 to **5** (every current
  entry has 6).

**Embedding cache:** a derived JSONL file of vectors for *authored* catalog
text, keyed by model name and revision plus a hash of the text. It is never
committed and never holds a user's request.

**Corrections to the text above:** FAISS, Chroma and pgvector move from "out
of scope" to **deferred with a trigger** (a catalog large enough that exact
search over an in-memory index is measurably too slow, or per-organization
entries that need a pre-filter); they are not needed at the current size
(6 entries, 36 phrases).

**Constraints carried in from other decisions:**
- Stay Python, and keep the local client compatible with a single-file Python
  binary (memory: python-single-binary-decision). Any embedding runtime must
  be checked against that before it is chosen; nothing here has been verified.
- User text may reach a hosted embedding provider only if you allow it; a
  local model keeps text on the machine.

**Open questions:**
- Do any users write in a language other than English? If not, BGE-M3's
  multilingual strength does not apply.
- Hosted or local embedding model?
- May a guest run `compliance.check-architecture`? (Currently member-only by
  assumption.)
- Per-entry thresholds are deferred until there is real traffic to calibrate
  on; the authored set is optimistic.

## Status: parked 2026-12-24
*Decision: chat now starts from an explicit capability choice (a dropdown)
followed by a guided conversation (`build-guided-provision-conversation`), so
intake no longer needs to classify free text for the main path. This change is
**merged and not used**: no matcher is wired into `classify_workflow`, and tasks
1.3 and later will not be built unless a trigger below fires. The text above and
the matcher plan are kept as the record of why and how it would be done.*

**Built and kept:** the catalog schema and loader (1.1), the initial catalog and
the labeled set (1.2, 2.1), and the matcher boundary, confidence bands and
evaluation script (2.2). None of it is imported by intake or the harness.

**Triggers to revisit:**
- The existing LLM tier's wrong-intent rate on the labeled set is unacceptable.
- Cost or latency per free-text message becomes a problem at real volume.
- The local tool must route without a model call (offline).
- Compliance requires reviewable, repeatable routing.

**Cheapest first step if revisited:** run the existing LLM tier through
`python -m workflows.intake.evaluate_catalog` as a matcher to get the first real
accuracy numbers. The script scores any classifier. That needs a real model and
credentials, so it is the user's decision.
