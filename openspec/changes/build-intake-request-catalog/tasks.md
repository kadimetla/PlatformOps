## 1. Catalog contract

- [x] 1.1 Add `workflows/intake/request_catalog.py`: entry schema, loader and validation (unique IDs, >=3 utterances, current `Intent`, audience, authority-key rejection); verify each rejection case fails startup. — evidence: `tests/workflows/intake/test_request_catalog.py::test_authority_bearing_entry_field_is_rejected_and_named`, `::test_unknown_intent_is_rejected`, `::test_near_duplicate_utterances_do_not_count_as_three`, `::test_duplicate_ids_are_rejected_and_named`, `::test_slot_key_outside_the_allow_list_is_rejected_and_named`, `::test_empty_catalog_is_rejected` (46 tests; four mutations of the validators each fail tests)
- [ ] 1.2 Add the initial catalog file for the three existing intents; verify every entry loads and each maps to a current `Intent`.
- [ ] 1.3 Build one index per audience; verify a guest query never scores or returns a member-only entry.

## 2. Evaluation harness and baseline

- [ ] 2.1 Add the labeled request set (matches, ambiguous, out-of-scope, misspelled, multi-intent, instruction-bearing, guest vs member).
- [ ] 2.2 Add an evaluation script reporting accuracy, wrong-auto-route count and fall-through rate per matcher and band.
- [ ] 2.3 Implement `RequestMatcher` and the stdlib `KeywordMatcher`; record the baseline report.

## 3. Bands and wiring

- [ ] 3.1 Add configurable `T_high`, `T_low` and margin `M`, chosen from the baseline report; verify zero wrong auto-routes on the labeled set.
- [ ] 3.2 Wire the catalog tier into `classify_workflow` between the prefix and model tiers; verify prefix still wins and a miss reaches the model unchanged.
- [ ] 3.3 Record entry ID, version and score as `IntakeDecision.evidence`; verify diagnostics omit raw request text.
- [ ] 3.4 Record offered entry IDs on a pending catalog clarification and accept only those on resume (`harness/core.py`); verify a non-offered ID is re-classified as text.
- [ ] 3.5 Verify the suggest band renders through the existing selector surface (`interaction/a2ui.py`) with no new component.

## 4. Embedding matcher (gated)

- [ ] 4.1 Add the embedding provider configuration through the provider-neutral boundary; verify a provider error falls through and never auto-routes.
- [ ] 4.2 Add `EmbeddingMatcher` with an in-memory flat index per audience built at startup; keep it disabled by default.
- [ ] 4.3 Run the evaluation against the baseline; enable only if it exceeds the baseline with zero wrong auto-routes, and record the report.

## 5. Documentation and verification

- [ ] 5.1 Add a dated note to `docs/INTAKE_HITL_ROUTING.md` and an entry in `docs/HARNESS_DESIGN.md`; state that no vector store is used yet.
- [ ] 5.2 Run focused intake and harness tests with fakes and no live credentials, and `openspec validate build-intake-request-catalog --strict`.

## 6. Deferred (not in this change)

- pgvector or another store, and organization- or role-specific entries, once catalog size or per-tenant visibility requires an SQL pre-filter.
- FAISS or Chroma, only if evaluation and catalog size show a need.
