## Status
Created 2026-12-20. A naming and modeling decision for the Resource Scope
hierarchy. The five-level model, slug validation and uniqueness are **built**
(`gateway/resource_scope_registry.py`, `gateway/migrations/003_resource_scope_registry.sql`).
The environment class, re-parenting and display names below are **proposed**,
not built; each needs its own OpenSpec change before code.

## Decision
Keep the five levels. Treat the path as an **ownership and approval path**,
not as the unit of isolation. The isolation and policy unit is the
**Environment**, which is bound server-side to a provider account or workspace.

```text
org : bu : team : project : env          shape (shorthand)
org:acme:bu:commerce:team:payments:project:checkout:env:prod     stored canonical_path
```

## Terms
| Term | Use it for | Do not use it for |
|---|---|---|
| `env` / Environment | The last segment of a Resource Scope | A provider workspace |
| `project` | A logical PlatformOps container | An AWS/GCP/Azure project (`gateway/resource_scope_registry.py:61` says so) |
| `workspace` | Retired as a PlatformOps scope term (`RESOURCE_SCOPE_TRANSITION.md`); survives only as the internal `provider_workspace` binding field | Anything a client selects |
| `namespace` | Kubernetes namespaces, derived server-side (`APPLICATION_PROVISIONING.md`, e.g. `invoices-dev`) | The scope path; it would collide with the Kubernetes meaning |

## Real vs. designed
| Item | State |
|---|---|
| Five-level hierarchy, `scope_id` immutable, `canonical_path` unique | Built |
| Slug: lowercase, at most 63 characters, leading letter, letters/digits/hyphens (`gateway/resource_scope_registry.py:21-25`) | Built |
| Slug unique within its parent (`UNIQUE (parent, slug)`) | Built |
| Path is descriptive and grants nothing | Built (rule in `RESOURCE_SCOPE_TRANSITION.md`) |
| Environment class (production vs. non-production) | **Not built.** `Environment` has only id, project id, slug and state |
| Re-parenting a team or project | **Not built.** No move, rename or reparent operation exists in the registry or governance code |
| Display name separate from slug | **Not built.** Models carry slug only |
| Server projection of the chat crumb (`org:bu:team/project/env`) | **Not built**; shown in the mockup only |

## Display form in chat
The context crumb in the chat header is how a user sees where work is done.
Recorded 2026-12-20 on the user's direction; the exact separators are my
reading of `org:bu:team/project/env` and should be confirmed.

```text
org:bu:team/project/env          acme:commerce:payments/checkout/prod
```

`:` joins the ownership path and `/` separates the work target, which is how
`TenantRef.org_bu` (`gateway/schemas.py:50`) already pairs org and bu.

| Rule | Why |
|---|---|
| Built from the registered slugs by one server-side projection function | Display and the stored labeled `canonical_path` come from the same data and cannot drift |
| Truncates at the deepest level the user has resolved, e.g. `acme:commerce:payments/checkout` | An environment appears only after the workflow resolves it (`build-workflow-chat-ui` spec: "SHALL NOT display an environment as selected") |
| Display only: the string is never parsed back into a target | Targets are chosen by `scope_id`; clients supply no segments (`RESOURCE_SCOPE_TRANSITION.md`) |
| Guest shows `Guest` and no path | A visitor has no authorized context |
| Never shows grants, roles, provider accounts or workspace names | Existing header rule in `chat-workflow-context` |

**Not built:** the projection function and the header that renders it
(`build-chat-workflow-context` 3.3, `build-workflow-chat-ui` 2.2). Once
`environment_class` exists, production should be visually distinct in the
crumb; that is proposed, not specified.

## Findings and what each changes
1. **AWS and Google both warn against mirroring the org chart.** AWS: OUs
   "should be based on function or common set of controls instead of mirroring
   your company's reporting structure." Google: "avoid mapping your corporate
   organization structure to the resource hierarchy." BU and Team are reporting
   structure, so policy that matters should attach to Environment, not rely on
   the BU/Team path. Effective policy already intersects every level
   (`build-resource-scope-bootstrap/design.md:71`), so this is a rule about
   where to put new controls, not a model change.
2. **Production and non-production are treated differently by both vendors.**
   AWS gives them separate OUs with different policies and splits SDLC further
   only "if there are variations in OU policies between life cycle stages."
   PlatformOps has no structured way to say which environment is production.
   **Proposed:** a fixed `environment_class` with two values, `production` and
   `non_production`, set when the environment is registered and not
   client-selected. Assumption: two values are enough; split
   `non_production` only when a real policy differs.
3. **Slugs are a poor key for policy.** `prod`, `production` and `prd` are all
   valid slugs today. Policy must key on the class in item 2, never on slug
   text.
4. **Reorganizations will happen.** Because `scope_id` is immutable a move can
   keep identity, but no operation exists. **Proposed:** a governed move that
   bumps `version`, records the previous canonical path, and re-checks policy
   ceilings at the new parent; never a silent rename. **Open:** whether grants
   follow a moved scope.
5. **Provider workspace names are derived by the server.** HashiCorp suggests
   `<business-unit>-<app-name>-<layer>-<env>` (its page); that omits `team`, so
   the exact pattern is **open** and should not be copied literally.
6. **Display names are not needed yet.** The UI can show slugs. Add a display
   name when a screen actually needs one (minimum-code rule in `AGENTS.md`).

## Not decided
- A maximum depth: neither AWS nor Google pages state one, and PlatformOps is
  fixed at five levels, so none is needed unless a level is made optional.
- Making `team` optional. It would make the path variable-length; not
  recommended without a concrete case.

## Sources
- [AWS Organizations: best practices for OUs](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_ous_best_practices.html)
- [AWS whitepaper: recommended OUs and accounts](https://docs.aws.amazon.com/whitepapers/latest/organizing-your-aws-environment/recommended-ous-and-accounts)
- [Google Cloud: decide a resource hierarchy](https://docs.cloud.google.com/architecture/landing-zones/decide-resource-hierarchy)
- [HCP Terraform: workspace best practices](https://developer.hashicorp.com/terraform/cloud-docs/workspaces/best-practices)

HashiCorp's projects best-practices page could not be fetched on 2026-12-20, so
nothing here depends on it. The Google and HashiCorp pages were read through a
fetch path flagged as non-preapproved; quotes are kept short.

## How this relates to the existing docs
Extends [RESOURCE_SCOPE_TRANSITION.md](RESOURCE_SCOPE_TRANSITION.md) (which
retired `workspace`) and the hierarchy decisions in
`openspec/changes/build-resource-scope-bootstrap/design.md`. Provider bindings
and derived Kubernetes namespaces are in
[APPLICATION_PROVISIONING.md](APPLICATION_PROVISIONING.md). Indexed from
[HARNESS_DESIGN.md](HARNESS_DESIGN.md).
