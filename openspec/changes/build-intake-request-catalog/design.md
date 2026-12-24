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
