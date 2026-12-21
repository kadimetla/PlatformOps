## Context
`Scope` is a four-field value with `project` and `workspace` optional and `*`
meaning "any" in ceiling matching (`gateway/policy/ceiling.py:14-16,49-58`). The
registry models five levels with immutable `scope_id`. The two were bridged at
provision time by `ResolvedResourceScopeContext`, which is why the mismatch did
not break anything.

## Decisions
- **Ancestor match replaces wildcards.** A record names a registered node
  (org, BU, team, project or environment) and applies to that node and its
  registered descendants. This keeps "most specific wins" (the current
  `_specificity`) as depth in the hierarchy.
- **Reference by id.** Records store the node id, not slug text, so a rename or
  governed move cannot silently change what a grant covers. The canonical path
  is displayed, never matched.
- **Parity first.** Existing ceiling and grant tests are ported before the type
  is removed, then the legacy shape is deleted.

## Open questions
- Existing grants written with `*` segments: migrate by mapping each to the
  nearest registered ancestor, or reject and require re-grant? The platform is
  not deployed (`RESOURCE_SCOPE_TRANSITION.md`), which favors re-grant.
- How an IdP group mapping names a node when the registry row does not yet
  exist at mapping time.
- Whether grants follow a scope after a governed move (shared with the move
  proposal).
