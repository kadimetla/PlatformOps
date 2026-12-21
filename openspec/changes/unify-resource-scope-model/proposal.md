## Why
Two scope models coexist on `main`. The provision plan path uses the registered
hierarchy (`ResolvedResourceScopeContext`, `scope_id`, `canonical_path`), but
grants, the policy ceiling, approvals, the IdP group mapping and the provision
request schemas still carry the legacy `Scope(org, bu, project, workspace)` with
`*` wildcards (`gateway/auth/grants.py:21`, `gateway/policy/ceiling.py:40,53`,
`gateway/approval.py:39`, `gateway/auth/schemas.py:78,89`,
`workflows/provision/schemas.py:14`). `docs/RESOURCE_SCOPE_TRANSITION.md`
removed the legacy request flow but did not remove the type, so `workspace`
survives as an authorization concept and a user-visible string. One visible
symptom: the `/runs` approval line prints `aiq:it/invoices/dev`, omitting the
team and saying `workspace`.

## What Changes
- Move grants, ceiling entries, approval requests and IdP mappings off the
  legacy `Scope` onto the registered hierarchy, referenced by `scope_id` or a
  registered ancestor, never by free-text segments.
- Replace segment wildcards with an explicit ancestor match: a grant or ceiling
  at an organization, BU, team or project covers the registered descendants
  beneath it, and nothing else.
- Derive every user-visible scope string from one server-side projection of the
  registered slugs (`org:bu:team/project/env`, `docs/RESOURCE_SCOPE_NAMESPACE.md`).
- Remove the legacy `Scope` type once nothing references it.

## Impact
- Touches `gateway/auth/`, `gateway/policy/`, `gateway/approval.py`,
  `workflows/provision/` and 14 test files that construct the legacy shape.
- **Authorization-bearing: deny by default must be preserved.** Behavior parity
  tests for the ceiling and grant matching are required before any removal.
- Depends on the registry (`build-resource-scope-bootstrap`, built). Should land
  before `define-request-bundle-and-approval-receipt`, whose bundle names a scope.
- Needs an environment-class decision before environment-specific ceilings are
  expressed on the new model (follow-up below).

## Not proposed yet (captured in `docs/ROADMAP.md`)
- Environment class (`production` / `non_production`) on the Environment record.
- A governed move for a team or project.
- Display names separate from slugs.
