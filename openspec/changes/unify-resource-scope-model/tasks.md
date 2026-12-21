## 1. Parity before change
- [ ] 1.1 Inventory every use of the legacy `Scope` (`gateway/auth/grants.py`, `gateway/policy/ceiling.py`, `gateway/approval.py`, `gateway/auth/schemas.py`, `workflows/provision/schemas.py`) and record each in this change's design.
- [ ] 1.2 Add behavior-parity tests for ceiling resolution and grant matching, including deny-by-default and most-specific-wins, that pass against the current code.

## 2. Move to registered nodes
- [ ] 2.1 Reference registered nodes by identifier in grants, ceiling entries and approval requests; verify free-text segments are rejected.
- [ ] 2.2 Replace wildcard matching with ancestor matching; verify the parity tests from 1.2 still pass and an inactive node grants nothing.
- [ ] 2.3 Decide and implement the treatment of existing `*` grants (re-grant vs. mapping).

## 3. One projection
- [ ] 3.1 Add the server-side `org:bu:team/project/env` projection and use it for the approval prompt and run text; verify the text never says `workspace`.
- [ ] 3.2 Port the 14 test files that construct the legacy shape.

## 4. Remove and verify
- [ ] 4.1 Delete the legacy `Scope` type; verify nothing imports it.
- [ ] 4.2 Run `uv run pytest -q` and `openspec validate unify-resource-scope-model --strict`; update `docs/RESOURCE_SCOPE_TRANSITION.md` with a dated note.
