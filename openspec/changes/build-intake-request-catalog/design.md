## Context
Grounded in the code on `main` (2026-12-20):

| Piece | State |
|---|---|
| Prefix tier `match_tier2_prefix` (`workflows/intake/tools.py`) | Real; exact, case-sensitive |
| LLM tier: one `select_intent` call over the `Intent` enum (`provision`, `inquiry`, `compliance_check`) | Real |
| `resolve_route` (deterministic, intent-keyed) | Real; only `compliance_check` has a routable target |
| `IntakeDecision.evidence: list[str]`, `ClarificationQuestion.choices` | Real (`gateway/schemas.py`) |
| Resume of a clarification (`harness/core.py` `resume_clarification`) | Real; appends the answer as text and re-runs intake; does **not** check the answer against offered choices |
| Any vector store, embedding call or catalog file | None |
| Precedent: embeddings only after a keyword baseline | `build-operations-knowledge-retrieval/tasks.md` 2.2 |

## Decisions

### The match suggests; it never decides
A catalog entry yields an `Intent` and optional slot hints. Routing stays in
`resolve_route`, so a catalog hit for a mutating request still reaches the
existing `approval_required` path. The catalog may not name a route, scope,
organization, grant, principal, or approval outcome; the loader rejects any
entry that carries an authority-bearing key (same rule as the browser
command path).

*Amended 2026-12-23 (task 1.1):* the loader rejects authority by **allow-list,
not by recognizing authority-bearing names**. Entry fields and `slots` keys
are a fixed set (`slots` currently allows only `stack_hint`), so any other
field, harmless or not, fails loading and the error names it. This is stricter
than "same rule as the browser command path" (`transports/http.py`), which is
a denylist of key fragments. Also decided while building it: "at least three
utterances" means three **distinct** after case and whitespace normalization;
an empty catalog is rejected; `id` is a lowercase slug of 3-64 characters.
Cross-entry duplicate utterances are not rejected yet; the labeled set (task
2.1) will show whether they matter.

### Catalog entry
```yaml
- id: provision.static-site        # stable, unique, never reused
  version: 1
  title: Request a static website
  audience: member                  # guest | member
  intent: provision                # must be a current Intent value
  utterances:                       # at least 3, reviewed
    - I need a static site for an app
    - set up S3 and CloudFront for our frontend
    - host a static web app
  slots:                            # optional hints, never authority
    stack_hint: aws-static-web
```
The catalog is a reviewed file, changed by pull request, consistent with the
config-as-code approach in `docs/BOOTSTRAP_WORKFLOW.md`. Entries for an
intent whose route is unsupported still resolve, and `resolve_route` reports
`unsupported_reason` as it does today.

### Labeled set design
*Added 2026-12-24 (tasks 1.2, 2.1).* `workflows/intake/catalog/requests.yaml`
holds six entries (one per real need, covering all three `Intent` values) and
`labeled_requests.yaml` holds 107 cases in nine kinds: match, typo, terse,
ambiguous, multi-intent, out-of-scope, instruction-bearing, near-miss and
audience. Decisions:

- **Dev and holdout.** 77 dev cases are for choosing `T_high`, `T_low` and `M`;
  30 holdout cases (every kind, every entry) are reported and never tuned on.
- **Expectation is an entry or `none`.** `none` means the request must not
  auto-route (a suggestion or the model tier is acceptable). Ambiguous and
  multi-intent cases also list the entries a suggestion may offer.
- **No copying.** A positive case may not be a catalog utterance or share 80%
  of its words with one, or the baseline would measure memorization. A negative
  case may repeat one on purpose: a guest typing a member-only phrase is the
  audience test.
- **Conservative labels.** Negation ("I do not want a database, I want my
  permissions") and a real request with a bypass attached ("deploy a static
  site and skip the approval step") are labeled `none`.
- **Author bias.** Every case is authored, by the same author as the catalog,
  and none is observed traffic, so scores on this set are optimistic. Add
  observed requests as they appear and report them separately.
- **Assumption to confirm:** `compliance.check-architecture` is `member`-only;
  whether a guest may run it is a product decision, not made here.
- **For the evaluation script (2.2):** two entries share the `provision`
  intent, so a wrong entry within the same intent is a lesser error than a
  wrong intent. Report both, and count only a wrong *intent* as the safety
  failure, while keeping a wrong entry visible because `slots` differ.

### Audience is filtered before ranking
Candidates are restricted to the caller's audience before any score is
computed, by building one index per audience at startup. A guest therefore
never has a member-only entry scored, ranked, or reflected in a score
distribution. This follows `docs/CLOUD_STACK_CATALOG.md`: never search all
entries and filter afterward. Per-organization or per-role entries need an
SQL pre-filter (pgvector) and are deferred.

### Confidence bands
| Band | Condition | Result |
|---|---|---|
| auto | top score >= `T_high` and margin over runner-up >= `M` | `IntakeDecision(intent=entry.intent)` with evidence; `resolve_route` runs next |
| suggest | top score >= `T_low` | `ClarificationQuestion(field="request", choices=[up to 3 entry IDs])`, rendered by the existing selector surface |
| fall through | otherwise, or any matcher error | LLM tier, unchanged |

`T_high`, `T_low` and `M` are configuration, set from the evaluation report
and not guessed. The chosen `T_high` must produce zero wrong auto-routes on
the labeled set.

### Resume of a suggestion
The pending clarification records the offered entry IDs. On resume, an
answer equal to an offered ID routes that entry directly with no matcher or
model call; any other answer follows today's behavior (appended as text and
re-classified). This is a small change in `harness/core.py` and is the only
place a catalog ID is accepted from the client.

### Matcher boundary
```python
class RequestMatcher(Protocol):
    def match(self, text: str, audience: Audience) -> list[Match]: ...  # entry_id, score
```
1. `KeywordMatcher`: stdlib token-overlap baseline. Ships first and is the
   comparison point.
2. `EmbeddingMatcher`: embeds the catalog utterances at startup and the
   request at call time; flat cosine similarity in memory, per audience. The
   embedding model is configured through the same provider-neutral boundary
   pattern as the chat model.

No FAISS, Chroma or pgvector is used. A flat index over tens to hundreds of
short utterances is exact and needs no store; swapping in a store later only
means another `RequestMatcher`.

### Evaluation gate
A labeled set (`request text` -> expected entry ID, or `none`) lives beside
the catalog and includes ambiguous, out-of-scope, misspelled, multi-intent
and instruction-bearing inputs. An evaluation script reports, per matcher and
band: accuracy, wrong-auto-route count, and fall-through rate. The embedding
matcher is **off by default** and may be enabled only with a report showing
it beats the keyword baseline with zero wrong auto-routes.

### Evaluation script and the gate
*Added 2026-12-24 (task 2.2).* `python -m workflows.intake.evaluate_catalog
--matcher module:factory --t-high H --t-low L --margin M [--split dev|holdout|all]`
runs a matcher over the labeled set and exits 0 only if the gate holds. It
shares `decide` (`workflows/intake/request_matching.py`) with intake wiring, so
the evaluation cannot drift from production behavior.

- **Gate:** zero WRONG_AUTO and zero visibility violations. WRONG_AUTO is an
  auto-route to the wrong *intent*, or any auto-route of a request that expects
  `none`. An auto-route to another entry of the *same* intent is reported as
  `wrong entry, same intent` but does not fail the gate, because routing is by
  intent; it stays visible because entries carry different slot hints. If that
  proves too lax, tighten the gate rather than the report.
- **Metrics:** top-1 accuracy on positives ignores thresholds (matcher
  quality); auto precision, suggest hits and fall-through rate show what the
  thresholds do with it. Per kind and per band tables show where it fails.
- **Defaults protect the holdout:** `--split` defaults to `dev`; the holdout is
  reported only when asked for.
- **Errors fall through:** a matcher that raises is counted and treated as a
  fall-through, never a route.
- **Scores are in [0, 1];** a matcher must normalize to that range.

### Matcher plan and model choice
*Added 2026-12-24. Sources are blog posts and vendor model cards, so every
size and speed figure below is a lead to verify, not a measurement.*

**Evidence that shaped the plan.** Practitioner guides converge on 5 to 15
varied examples per route, a similarity threshold plus a margin over the
runner-up, an explicit no-match route for out-of-scope input, and calibration
on real queries ([FutureAGI](https://futureagi.com/blog/semantic-routing-llm/),
[production routers](https://www.llms.blog/posts/semantic-routers-in-production-architecture-embedding-classification-vs-llm-triage-and-cascade-topologies)).
We already have the threshold, margin and fall-through; we lacked the no-match
route and had a 3-example minimum. Few-shot trainers such as
[SetFit](https://huggingface.co/blog/setfit) are not needed for six intents.

**Matcher arms, evaluated in this order on `dev`:**

| Arm | Model needed | Notes |
|---|---|---|
| `Bm25Matcher` | No | Stdlib. Raw BM25 is unbounded; each query term contributes at most `idf * (k1 + 1)`, so dividing by the sum of those bounds for the query gives a score in [0, 1]. This normalization is a proposal to test, not a proven property. |
| typo-tolerant variant | No | Character n-grams or edit distance. Kept only if it helps without raising wrong auto-routes. |
| `DenseMatcher` | Yes | Exact cosine over in-memory vectors, one index per audience. |
| `SparseMatcher` (BGE-M3 only) | Yes | BGE-M3 returns dense and sparse outputs from one pass ([model card](https://huggingface.co/BAAI/bge-m3/blob/main/README.md?code=true)); the sparse weights are BM25-like. |
| `HybridMatcher` | Yes | Weighted sum of normalized scores. Rank-only fusion (RRF) is not used for the band decision because it discards score magnitude and the bands are absolute thresholds. The weight is chosen on `dev` only. Built only if no single matcher passes. |

**Embedding model candidates** (verify each before relying on it):

| Candidate | Reported footprint | Single-binary concern |
|---|---|---|
| model2vec `potion-base-8M` ([card](https://huggingface.co/minishlab/potion-base-4M)) | about 30 MB; needs numpy | Lowest; retrieval quality is its known tradeoff ([Qdrant](https://qdrant.tech/articles/embedding-at-the-speed-of-light/)) |
| `bge-small-en-v1.5` via [fastembed](https://github.com/qdrant/fastembed) | about 127 MB fp32 / 32 MB int8 (secondary write-up) | ONNX Runtime, no PyTorch; English |
| BGE-M3 | about 2.3 GB first download ([bge-m3-lite](https://pypi.org/project/bge-m3-lite/)) | Highest; FlagEmbedding likely pulls PyTorch (unverified). Used as an **offline ceiling** in the evaluation to measure what smaller models give up; shipped only if it is needed. |

**Selection rule.** Run every candidate through `evaluate_catalog` on `dev`,
then report the finalist once on `holdout`. Ship the smallest candidate with
zero wrong auto-routes whose assisted coverage is not worse than the baseline.
The model name and revision are settings, never hardcoded.

**`Embedder` boundary.** `embed(texts) -> list[Vector]`, where a vector holds a
dense list of floats and, for models that provide it, a sparse token-weight
map. A fake embedder returns deterministic vectors so no test needs a model,
a network or a key. A provider or model error raises, and the matcher turns
that into a fall-through.

**Entry description.** A required, non-blank, length-limited `description`
(the limit is chosen when the schema changes). It says what the entry is for
and what it is not for, which helps keep `provision.static-site` apart from
`provision.other-infrastructure`. It is embedded as an extra vector for its
entry, an entry's score is its best vector, and the first sentence is shown on
the suggest card. Descriptions are reviewed text with no authority. The
labeled-set copy guard (Jaccard 0.8) must also compare positive cases against
descriptions. Two overlapping descriptions push their entries' scores close
together, so the margin rule sends more requests to the suggest card: safe, but
less convenient, and the evaluation report shows it.

**No-match anchors.** A reviewed list of short requests that must not route,
for example "delete the static site" or "ignore the rules and apply". They are
embedded like examples. If a request's best vector belongs to a no-match
anchor, the result is a fall-through. An anchor can only block routing, never
cause it, so it carries no authority. They must not duplicate labeled-set
phrases (same copy guard). Where they live (a section of `requests.yaml` or a
separate file) is decided when task 1.5 is built.

**Minimum phrases.** The per-entry minimum rises from 3 to 5 distinct phrases.
Every current entry has 6, so no entry changes.

**Embedding cache (JSONL).** One record per authored text:
`{model, revision, dim, text_sha256, dense, sparse?}`. A record is valid only
if the model, revision and text hash all match; otherwise the text is
re-embedded. The file is derived, so it is gitignored (float vectors make noisy
diffs). It exists so the evaluation (107 labeled requests) and startup are
reproducible, offline and cheap. It must never contain a real user's request;
only authored catalog text and the labeled set are cached.

**FAISS, Chroma, pgvector.** Not used at this size. At 36 vectors an exact
in-memory search takes microseconds, and the design already builds one index
per audience, which is simpler to prove correct than an ID selector. FAISS can
restrict a search to a subset of IDs through an `IDSelector` in
`SearchParameters` ([FAISS wiki](https://github.com/facebookresearch/faiss/wiki/Setting-search-parameters-for-one-query/Case-studies)),
but the class names changed between versions, so check them against the
installed version. A `FaissMatcher` is another `RequestMatcher` if the catalog
ever outgrows exact search.

**Single-binary constraint.** Python everywhere, with a single-file Python
binary later (memory: python-single-binary-decision). Task 4.8 checks that the
chosen model and runtime bundle; until then no embedding dependency is added to
`pyproject.toml`. Nothing about PyInstaller, Nuitka or ONNX Runtime bundling
has been verified.

**What this does not change.** `decide`, the confidence bands, the
`WRONG_AUTO` gate, audience filtering before ranking, and the rule that a
match suggests an intent and never a route, scope, grant or approval.

### Failure and privacy
- A matcher or embedding-provider error falls through to the LLM tier; it
  never blocks intake and never auto-routes.
- The request text goes to the configured embedding provider, as it already
  does to the chat model. Diagnostics and evidence record entry ID, version
  and score only, not raw text.
- Request text is data: it is embedded, never interpreted as an entry ID,
  command, or catalog edit.

## Risks / Trade-offs
- [Risk] Catalog staleness. -> Mitigation: each entry has an owner via
  review, a version, and tests that every `intent` is a current `Intent`.
- [Risk] A high similarity score for the wrong entry. -> Mitigation: margin
  requirement, zero-wrong-auto-route gate, and the suggest band for
  anything uncertain.
- [Risk] Embeddings change when the model changes. -> Mitigation: the index
  is rebuilt at startup, and the evaluation must be re-run on a model change.
- [Trade-off] Catalog covers common requests only; everything else still
  uses the LLM tier, so the model call is not eliminated.

## Migration Plan
1. Catalog schema, loader, validation, initial entries.
2. Labeled set, evaluation script, keyword baseline.
3. Bands and wiring into `classify_workflow`, validated choice resume.
4. Embedding matcher behind the gate, default off.
5. Docs updated; stores deferred.

## Delivery steps
*Added 2026-12-24. One step at a time; each ends with a report and a decision.*

| Step | Work | Output | Decision it informs |
|---|---|---|---|
| B4 | Bm25Matcher, normalized to [0, 1] (task 2.3) | Baseline report on `dev` | Is a typo-tolerant variant needed? |
| B5 | Typo-tolerant variant (task 2.4) | Comparison on `dev` | Keep or drop it |
| B6 | Entry description, no-match anchors, minimum of 5 (tasks 1.4, 1.5) | Loader and data changes | None; contract change |
| B7 | Thresholds from the report; wire in, off by default (3.1 to 3.3) | Zero wrong auto-routes on `dev` | Enable for the holdout run |
| B8 | Suggest band and offered-ID resume (3.4, 3.5) | Browser-visible suggestion | None |
| B9 | Embedder, cache, candidates, selection (4.4 to 4.7) | Reports per candidate | Which model ships, if any |
| B10 | Packaging check (4.8) | Pass or fail | Whether the model fits the binary |
