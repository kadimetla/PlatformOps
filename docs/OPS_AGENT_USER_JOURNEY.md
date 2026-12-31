## Status
Created 2026-12-30. The journey a person should have using the ops agent, from first
launch to an outcome, and where today's code departs from it. Nothing here is built by
this document. Each step is marked Real, Proposed or Designed in "Real vs. Designed".

**Corrected direction, owner, 2026-12-30:** asking people for an email address and a
login link is the wrong entry. The journey is: sign in once with the company's own
device-code SSO, and start using the agent with access derived from the person's own
IAM. This restores the earlier decision in [INTERACTION_LAYER.md](INTERACTION_LAYER.md)
(TUI-first, device-code login). The magic-link sign-in in `build-user-registration`,
`build-browser-session-auth` and `compose-browser-gateway-app` was built as a development
stand-in for the browser and is not the intended user journey; see "What happens to the
email link".

**Amended, owner, 2026-12-30 (later):** the org does not need a separate identity source for
PlatformOps to integrate with. The person's cloud login can be the sign-in, and the cloud's
roles say what they may do. On top of those, PlatformOps keeps its own roles for who may
request, review and approve a plan, expected as a fixed catalog of groups and roles. The new
sections are "Two layers of roles", "The role and group catalog" and "What is required".
Authentik is a development fixture and an option for orgs with no IdP, not a requirement.

## Real vs. Designed
| Step | State |
|---|---|
| Device-code login to an OIDC provider, ID-token validation, group names to approval grants | **Real in code and tests, for the CLI only**: `gateway/auth/login.py`, `gateway/auth/cli.py`, `gateway/auth/grants.py`. Not run live against a provider in this session. It writes a local file session that the browser gateway does not read. |
| Local OIDC provider for development | Real: `deploy/authentik/` |
| Browser sign-in by device code through the gateway | **Not built** (proposed, below) |
| Browser sign-in by emailed link | Real, development stand-in: `transports/gateway_app.py`, console adapter refused in production |
| Execution grants from the person's IAM | **Not built.** A signed-in browser user has empty grants (`gateway/browser_runtime_actor_postgres.py`). Designed in [ACCESS_POLICY_AND_IAM_DISCOVERY.md](ACCESS_POLICY_AND_IAM_DISCOVERY.md); the lighter variant below is new and proposed. |
| Context picker (which scope) | Not built. The UI has a free-text field with a demo default (`frontend/src/FloatingSessionPanel.tsx`); `build-context-and-settings` is 0/11 |
| Agent loop, `provision` tool, form questions, failure messages | Real, scripted models only; no real model has driven it |
| Compliance gate, `lookup_access`, reviewer | Not built (`build-ops-agent`) |
| Sealed plan, requester/approver separation, execution gate | Real as graphs (`build-provision-flow` 11/13); the executor is an injected `ProvisionExecutor` Protocol (`gateway/provision_execution.py`) with **no implementation** |
| Revision after a plan exists | Open (`build-provision-flow` 3.5, 3.6) |
| Local read-only chat on the person's own profile | Proposed: `build-local-first-ops-agent` |
| The cloud login as the only sign-in (AWS IAM Identity Center device flow) | Not built. The OIDC device API is verified in AWS's docs; whether it yields a stable identity for the person is **not verified**. |
| PlatformOps role bindings (request, approve) | Model, Protocol and an in-memory store only: `ResourceScopeRoleBinding` in `gateway/resource_scope_access.py`. No PostgreSQL adapter and no production path to create one. |
| A reviewer action and rules for which reviews and how many approvals a plan needs | Not built |
| The PlatformOps role and group catalog (below) | Not built |
| A `doctor` report of what is missing | Proposed |

## The three rules
1. **One sign-in, with the identity the company already has,** by device code: the person
   sees a short code and a link, approves it at their own IdP where MFA lives, and returns.
   PlatformOps never sees a password.
2. **Access comes from the person's own IAM,** read at sign-in, not from a list PlatformOps
   keeps. The cloud stays the authority for what the person may do.
3. **Nothing the person should not have to know.** They pick a target from what they can
   reach, not type a scope string.

*Amended 2026-12-30:* in rule 1, "the identity the company already has" may be the cloud's own
login (AWS IAM Identity Center first), so no IdP integration is needed to start. A generic OIDC
sign-in stays an option for orgs that want approval authority by IdP group.

## The journey
```
1  start            platformops login / "Sign in" in the browser
2  device code      a code and a link; approve at the company IdP
3  identity         who you are, your groups                         (real in the CLI)
4  your access      accounts and roles you hold in the cloud          (proposed)
5  pick a target    a list of scopes you can reach                    (not built)
6  ask              "I need a static website for invoices in dev"
7  questions        short forms for what is missing                   (real, scripted)
8  preflight        deterministic compliance gate on the draft        (not built)
9  sealed plan      the plan, bound to current policy and context     (real as a graph)
10 approval         a different person, holding approval authority    (real as a graph)
11 execution        a separately gated executor, evidence recorded    (no executor)
```
At any step the person can ask a security, access or status question, or correct the
draft, inside the same conversation (`build-ops-agent`, `build-guided-provision-conversation`).

### Steps 1 to 3: one device-code sign-in
The CLI already does this: `begin_device_authorization`, `poll_device_token` and
`parse_device_id_token` in `gateway/auth/login.py`, run by `platformops login`. The
browser version reuses that code. The gateway starts the device authorization, shows the
code and link in the page, polls, validates the token, and issues the existing HttpOnly
session cookie. No email address is asked for. Group names map to approval grants through
`resolve_group_grants`, which by design never creates execution grants.

### Step 4: access from the person's own IAM (proposed)
[ACCESS_POLICY_AND_IAM_DISCOVERY.md](ACCESS_POLICY_AND_IAM_DISCOVERY.md) designs discovery with
a standing, org-wide, read-only discovery identity per cloud, which it calls the most
sensitive credential in the design. On AWS there is a lighter way. After a device-code sign-in
to IAM Identity Center, the person's own access token can list the accounts and roles assigned
to them, with no standing identity:

```
ListAccounts(access token)             -> accounts the person can reach
ListAccountRoles(access token, account) -> roles (permission sets) in each account
```
Role names map onto the capability ladder with the table the access doc already calls for
(`PlatformOpsDevOperator` is `apply_limited`). The result becomes the person's execution
grants. This removes the org-wide discovery identity for AWS, keeps the cloud as the authority,
and needs no grant list in PlatformOps.

**Verified against AWS's documentation (read as search summaries, not in full):**
`ListAccounts` and `ListAccountRoles` exist in the Portal API and take the access token from
`CreateToken` in a header; `ListAccountRoles` lists the roles assigned to the user for one
account.

**Not verified, and to settle before any build:**
- whether a device-flow client can request the scope those calls need, and what the access
  token from the device flow carries;
- whether the Identity Center device flow alone gives identity claims (a stable subject and
  email), or the company IdP sign-in is still needed for identity, which would mean two
  consents, one for the IdP and one for AWS;
- whether `ListAccountRoles` returns enough to tell a person's role in each account without
  `DescribePermissionSet`;
- how this behaves where AWS access is federated from an external IdP.

### Step 5: pick a target
The agent should never ask a person to remember `org:bu/project/workspace`. After step 4 the
UI shows the targets the person can reach, labeled, grouped by project and environment, with
the most recent first. The chosen scope is the resolved context the conversation already
requires (`build-guided-provision-conversation`: scope comes from the resolved context, not the
conversation). This is the work of `build-context-and-settings`.

### Steps 6 to 11: the conversation
As specified in `build-ops-agent`, `build-guided-provision-conversation` and
`build-provision-flow`: one thread, one draft, one active run; the model fills typed fields and
explains outcomes; code decides completeness, preflight, sealing, and approval; a different
person approves; a separately gated executor runs.

## Two layers of roles
Two layers decide what a person may do, and both must say yes. Neither is a substitute for the
other, and a missing answer is a no.

| Layer | Says | Source | Where it lives |
|---|---|---|---|
| 1. Cloud roles | What the person may do to the infrastructure: describe, plan, propose, apply | The cloud itself, read with the person's own token at sign-in | The cloud; surfaces as execution grants |
| 2. PlatformOps role bindings | Who may request, review and approve plans for a scope | PlatformOps policy, set up by org admins | `ResourceScopeRoleBinding` in `gateway/resource_scope_access.py` |

A binding names a principal (a user, or a group through an IdP/SCIM lookup), actions
(`scope_view`, `provision_request`, `provision_approve`, `scope_admin`), and a target at scope,
organization, business unit, team, project or environment, with inheritance, conditions, a state
and a version.

How they combine on a plan:
```
request    cloud role at least propose_change  AND  a provision_request binding
preflight  deterministic compliance gate on the draft
review     the reviews the policy requires for this plan
approve    n approvers, each with provision_approve, none of them the requester
execute    a separately gated executor, after the gate re-checks everything
```
An approver needs no cloud write permission. Any change to the plan invalidates earlier reviews
and approvals (`build-provision-flow`). The model chooses none of this.

Not built, and needed for reviewers and approvers beyond today's single approve action:
- **A reviewer action,** separate from approve, with typed kinds (security, data protection,
  cost). The AI reviewer of `build-ops-agent` is advisory and approves nothing; a human reviewer
  is a different thing.
- **Rules for what a plan needs,** decided by code from the preflight facts and never by the model:
  prod needs two approvers, a public bucket needs a security review.
- **A durable store and an admin path for bindings.** Only the in-memory store exists. Changes to
  who may approve should be recorded, and perhaps need a second person.
- **A stable name for the person** in a binding. See "Gaps and decisions" below.

## The role and group catalog
PlatformOps publishes a fixed set of role names. The org creates, or reuses, groups and assigns
them to those roles in each account through its existing access process. Membership is then
managed where the org already manages access, and PlatformOps needs no admin screen of its own.

On AWS a group is not visible from the person's own token, but the role the group is assigned is.
So a person in the right group sees the role in `ListAccountRoles`, PlatformOps matches the name
exactly, and the account's attached scope says where it applies. An unrecognized role is ignored.

| Role (permission set) | Layer | Meaning | Cloud permissions |
|---|---|---|---|
| `PlatformOpsReader` | 1 | `describe` | Read-only |
| `PlatformOpsPlanner` | 1 | `plan` and `propose_change` | Read, and plan generation |
| `PlatformOpsOperator` | 1 | `apply_limited` | Allow-listed actions only |
| `PlatformOpsReviewer` | 2 | May record a review | None |
| `PlatformOpsApprover` | 2 | May approve up to a ceiling | None |

The names are illustrative; an OpenSpec change settles them. Layer 2 roles are the open decision:
[ACCESS_POLICY_AND_IAM_DISCOVERY.md](ACCESS_POLICY_AND_IAM_DISCOVERY.md) and the `ApprovalGrant`
docstring say approval authority is PlatformOps-native and never from cloud IAM, because approving is
a governance act. Reading it from role names would amend that rule: simple for a small org, but in a
regulated org it joins "who administers access" and "who may approve". An org that wants the
separation can keep a PlatformOps approver list instead, or use IdP groups.

**Not verified:** that `ListAccountRoles` includes roles assigned to the person through a group.
It lists the roles assigned to the user for an account, and group assignments should count, but the
AWS pages read for this document did not say so.

## What is required
A contract: what the org sets up once, what each person needs, and what the agent checks.

**The local door** needs only the tool with the optional boto3 extra, a model endpoint and key
(`PLATFORMOPS_MODEL`), and a cloud profile with read access that is already signed in. No gateway,
database, IdP or email.

**The team and org gateway**

*Once, by an org admin*
1. A cloud sign-in with a device flow. On AWS that is IAM Identity Center, because plain IAM users have
   none; its OIDC device flow is verified. Entra and Google are plausible and not verified here.
2. The role catalog above, deployed in each account, with groups assigned.
3. Each cloud account attached to a PlatformOps scope (`build-cloud-provider-service`).
4. An execution identity per tier, only to apply changes: an IAM role with a trust policy to the
   PlatformOps runtime, prod read-only ([EXECUTION_CREDENTIALS.md](EXECUTION_CREDENTIALS.md); designed,
   not built).
5. The gateway deployed with PostgreSQL, secrets and a model endpoint (`define-org-deployment-topology`;
   the production key provider is not built).
6. Policy: org and business-unit capability ceilings, and the review and approval rules.

*Per person:* membership in a group that gives them a role in at least one account, and MFA at the
cloud sign-in.

*Per plan:* at least one eligible approver for the scope who is not the requester. A one-person org
needs a second approver or an explicit policy.

**Not required:** Authentik, a separate IdP, email or SMTP, a PlatformOps user directory, or a grants
file. The email link and Authentik remain development stand-ins.

**What the agent checks at start (a `doctor` report, proposed).** A missing item turns off that
capability with a clear message and never crashes the gateway.

| Check | If it fails |
|---|---|
| Database reachable and migrated, keys set, model answers | The gateway refuses to start and names the setting |
| The cloud sign-in works | It says which command to run |
| The person holds at least one PlatformOps role | "You have no PlatformOps role. Ask your admin to add you to group X." |
| The chosen account is attached to a scope | The target is not shown |
| An approver exists for the scope | Plans can be drafted but not approved |
| An execution identity exists for the tier | Plans can be drafted but not applied |

## The local door
For the person who wants to look before anything else: `platformops chat` on their own cloud
profile, read-only, with no gateway and no sign-in (`build-local-first-ops-agent`). It uses
the same cloud sign-in the person already uses (`aws sso login`), so it adds no new login. It
answers questions about what exists and says plainly that changing anything needs the
organization path.

## What happens to the email link
It stays as a development stand-in, refused in production (the console adapter already refuses
`PLATFORMOPS_ENVIRONMENT=production`). It is not removed because the gateway's tests and local
run instructions depend on it, and a developer without an IdP needs some way in. It is not the
journey to put in front of people. A follow-up should decide whether `build-user-registration`
and the SMTP adapter are still wanted at all.

## Gaps and decisions
| # | Gap | Proposal | Needs |
|---|---|---|---|
| 1 | No browser device-code sign-in | Reuse the CLI's device-code code in the gateway; issue the existing session cookie | Owner decision |
| 2 | No execution grants for a signed-in person | Discovery with the person's own Identity Center token (above), AWS first | Verify the open items, then an OpenSpec change |
| 3 | The two doors do not connect | A later "submit this draft to the organization gateway" step from the local chat | Open in `build-local-first-ops-agent` |
| 4 | Nothing produces infrastructure | A real `ProvisionExecutor`, which needs a credential model (`build-user-cloud-credentials` or a platform role) | `docs/EXECUTION_CREDENTIALS.md` decisions |
| 5 | A one-person organization cannot finish a plan | Approval must be a different person; a solo user needs a second approver or an explicit policy | Owner decision |
| 6 | The scope field is free text with a demo default | The picker in step 5 | `build-context-and-settings` |
| 7 | An expired session tells people to open a sign-in link | After gap 1, say "sign in again" with a button | Gap 1 |
| 8 | A real model has never driven the loop | A manual trial (`deliver-ops-agent-first-slice` 6.1, 6.2) | A model and credentials |
| 9 | No reviewer action, and no rules for which reviews and how many approvals a plan needs | A typed reviewer action; rules decided by code from preflight facts | An OpenSpec change |
| 10 | Role bindings have no durable store or admin path | A PostgreSQL adapter and recorded changes; decide whether changing approvers needs a second person | An OpenSpec change |
| 11 | The role catalog and the `doctor` report do not exist | Publish the catalog, deploy it through the bootstrap path, add the report | An OpenSpec change |
| 12 | Should Layer 2 roles come from cloud role names or a PlatformOps list | Cloud role names for small orgs; a PlatformOps list or IdP groups where approval must be separate from cloud admin. Amends the access doc's approval rule | Owner decision |
| 13 | The person has no stable name for bindings and the audit trail | Settle the identity the cloud sign-in returns; AWS first | Verify, then decide |

## Build order that makes the journey real, smallest first
1. Browser device-code sign-in, reusing the CLI's code (gap 1).
2. Resolve the discovery open items, then discovery with the person's own token (gap 2).
3. The context picker (gap 6).
4. The role catalog, the `doctor` report and the binding store (gaps 10, 11, 13), after the owner decides gap 12.
5. The reviewer action and plan rules (gap 9).
6. The real-model trial with real grants (gap 8).
7. An executor and its credential model (gap 4); approval for solo users (gap 5).

Steps 1 to 4 are the entry experience: sign in, see what you can reach, pick it, and see what is
missing. They need no executor and no model. The local door can be built in parallel because it shares nothing with
the gateway.

## Sources
- [ListAccounts, IAM Identity Center Portal API](https://docs.aws.amazon.com/singlesignon/latest/PortalAPIReference/API_ListAccounts.html)
- [ListAccountRoles, IAM Identity Center Portal API](https://docs.aws.amazon.com/singlesignon/latest/PortalAPIReference/API_ListAccountRoles.html)
- [IAM Identity Center OIDC API reference](https://docs.aws.amazon.com/pdfs/singlesignon/latest/OIDCAPIReference/ssooidc-api.pdf)
- [Enable AWS account access for customer managed applications](https://docs.aws.amazon.com/singlesignon/latest/userguide/enable-account-access-customer-managed-apps.html)
- [Set session duration for AWS accounts](https://docs.aws.amazon.com/singlesignon/latest/userguide/howtosessionduration.html)

These pages were read as search summaries, not in full. Confirm each against the current
reference before building.

## How this relates to the existing docs
Restores [INTERACTION_LAYER.md](INTERACTION_LAYER.md)'s device-code decision for the browser and
supersedes the magic-link sign-in as the user-facing entry. Builds on
[ACCESS_POLICY_AND_IAM_DISCOVERY.md](ACCESS_POLICY_AND_IAM_DISCOVERY.md) (it proposes a lighter
discovery path and does not repeat the ladder or the precedence rule) and
[EXECUTION_CREDENTIALS.md](EXECUTION_CREDENTIALS.md) (the executor and credentials, unchanged here).
The agent's shape is [OPS_AGENT_DIRECTION.md](OPS_AGENT_DIRECTION.md); the PlatformOps role model it builds on is
`gateway/resource_scope_access.py` and the approval rules in `build-provision-flow`; how to run what exists today
is "Run it locally" in [WEB_CHAT_APP.md](WEB_CHAT_APP.md). The proposed changes it leans on are
`build-local-first-ops-agent` and `build-user-cloud-credentials`; the build order is in
[ROADMAP.md](ROADMAP.md).
