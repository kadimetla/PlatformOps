## 1. Catalog contract

- [x] 1.1 Add `workflows/intake/request_catalog.py`: entry schema, loader and validation (unique IDs, >=3 utterances, current `Intent`, audience, authority-key rejection); verify each rejection case fails startup. — evidence: `tests/workflows/intake/test_request_catalog.py::test_authority_bearing_entry_field_is_rejected_and_named`, `::test_unknown_intent_is_rejected`, `::test_near_duplicate_utterances_do_not_count_as_three`, `::test_duplicate_ids_are_rejected_and_named`, `::test_slot_key_outside_the_allow_list_is_rejected_and_named`, `::test_empty_catalog_is_rejected` (46 tests; four mutations of the validators each fail tests)
- [x] 1.2 Add the initial catalog file for the three existing intents; verify every entry loads and each maps to a current `Intent`. — evidence: `tests/workflows/intake/test_labeled_requests.py::test_catalog_covers_all_three_current_intents`, `::test_catalog_has_both_audiences` (the real `requests.yaml` loads through the task 1.1 loader at import)
- [ ] 1.3 Build one index per audience; verify a guest query never scores or returns a member-only entry.
- [ ] 1.4 *(added 2026-12-24)* Add a required `description` to the entry schema and the six entries, extend the labeled-set copy guard to descriptions, and raise the per-entry minimum from three to five phrases; verify a blank description and a four-phrase entry are rejected and a labeled case copied from a description is rejected.
- [ ] 1.5 *(added 2026-12-24)* Add reviewed no-match anchors to the catalog contract and loader (including the copy guard against labeled phrases); verify an anchor cannot name a route, scope or grant and cannot cause a route.

## 2. Evaluation harness and baseline

- [x] 2.1 Add the labeled request set (matches, ambiguous, out-of-scope, misspelled, multi-intent, instruction-bearing, guest vs member). — evidence: `tests/workflows/intake/test_labeled_requests.py::test_every_kind_has_enough_cases`, `::test_every_kind_appears_in_the_holdout`, `::test_every_entry_has_positive_cases_in_both_splits`, `::test_a_case_that_copies_a_catalog_utterance_is_rejected` (107 cases; four loader mutations each fail tests)
- [x] 2.2 Add an evaluation script reporting accuracy, wrong-auto-route count and fall-through rate per matcher and band. — evidence: `tests/workflows/intake/test_evaluate_catalog.py::test_a_perfect_matcher_passes_the_gate_with_exact_counts`, `::test_an_auto_route_to_the_wrong_intent_is_a_wrong_auto_and_fails_the_gate`, `::test_auto_routing_a_request_that_expects_none_is_a_wrong_auto`, `::test_a_match_for_an_entry_the_audience_cannot_see_is_a_visibility_violation`, `::test_a_matcher_error_falls_through_and_is_counted`, `::test_cli_exits_non_zero_when_the_gate_fails`, `tests/workflows/intake/test_request_matching.py::test_margin_that_is_met_exactly_still_auto_routes_despite_float_error` (`Match`, `RequestMatcher` and `decide` were introduced here because the evaluation needs them; 2.3 adds `KeywordMatcher`; five harness mutations each fail tests)
- [ ] 2.3 Implement `RequestMatcher` and the stdlib `KeywordMatcher`; record the baseline report. *(amended 2026-12-24: `RequestMatcher` already exists from 2.2; the keyword matcher is BM25 with scores normalized into [0, 1]; the baseline report is on the `dev` split.)*
- [ ] 2.4 *(added 2026-12-24)* Add a typo-tolerant variant (character n-grams or edit distance) and compare it with the BM25 baseline on `dev`; keep it only if it reduces misses without raising wrong auto-routes, and record the comparison.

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
- [ ] 4.4 *(added 2026-12-24)* Add the `Embedder` boundary (dense vector, optional sparse map) and a deterministic fake embedder; verify matcher tests need no model, network or key and that an embedder error falls through.
- [ ] 4.5 *(added 2026-12-24)* Add the JSONL embedding cache (record: model, revision, dim, text hash, dense, optional sparse); verify a changed model, revision or text hash re-embeds, and that a user request is never written.
- [ ] 4.6 *(added 2026-12-24)* Evaluate the candidates on `dev` (BM25 baseline, a small static model, a small ONNX model, and BGE-M3 as an offline ceiling) and record one report each; each model name and revision comes from settings, not code.
- [ ] 4.7 *(added 2026-12-24)* Apply the selection rule (smallest passing candidate), report the finalist once on `holdout`, and build the weighted hybrid only if no single matcher passes.
- [ ] 4.8 *(added 2026-12-24)* Check that the chosen model and runtime bundle into the single-file Python binary decided in memory (python-single-binary-decision); record pass or fail, and do not add an embedding dependency to `pyproject.toml` before this passes.

## 5. Documentation and verification

- [ ] 5.1 Add a dated note to `docs/INTAKE_HITL_ROUTING.md` and an entry in `docs/HARNESS_DESIGN.md`; state that no vector store is used yet.
- [ ] 5.2 Run focused intake and harness tests with fakes and no live credentials, and `openspec validate build-intake-request-catalog --strict`.

## 6. Deferred (not in this change)

- pgvector or another store, and organization- or role-specific entries, once catalog size or per-tenant visibility requires an SQL pre-filter.
- FAISS or Chroma, only if evaluation and catalog size show a need.
- Per-entry thresholds, until real traffic exists to calibrate on. *(added 2026-12-24)*
- Multilingual matching, unless the open question about non-English users is answered yes. *(added 2026-12-24)*
- FAISS: trigger is a catalog large enough that exact search over an in-memory index is measurably too slow, or per-organization entries that need a pre-filter. *(added 2026-12-24)*
