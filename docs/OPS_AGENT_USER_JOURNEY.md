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

**Amended, owner, 2026-12-30 (later) — superseded by the decision below:** the org does not need a separate identity source for
PlatformOps to integrate with. The person's cloud login can be the sign-in, and the cloud's
roles say what they may do. On top of those, PlatformOps keeps its own roles for who may
request, review and approve a plan, expected as a fixed catalog of groups and roles. The new
sections are "Two layers of roles", "The role and group catalog" (renamed "The executor profile
catalog" below) and "What is required".
Authentik is a development fixture and an option for orgs with no IdP, not a requirement.

**Decision, 2026-12-30, after review:** the agent executes with its own cloud roles, and PlatformOps
decides who may ask it to. Three review findings changed the design:
1. *The cloud login cannot be the sign-in.* AWS's `CreateToken` reference says its `idToken` is not
   implemented or supported, so an IAM Identity Center device flow returns an access token and no
   identity token. The sign-in is the OIDC device flow at the org's own IdP, reusing the CLI code.
2. *Per-user role-name mapping is withdrawn.* `ListAccountRoles` returns role names and account IDs,
   not effective permissions, so a name could not prove a capability. Execution authority now comes
   from roles PlatformOps defines and the org deploys from reviewed code, assumed by the executor only.
3. *The `doctor` report separates startup configuration from readiness.* See "What is required".

The shape: a small shared catalog of executor profiles (`OpsRead`, `OpsPlan`, `OpsApplyApproved`)
assigned to the agent's cloud identity per account; PlatformOps bindings decide who may request,
review and approve; cloud IAM stays the last check on what the agent can do. The earlier
discovery-with-the-person's-token proposal and the role-name catalog are withdrawn and kept below,
marked, so the reasoning stays legible. `build-user-cloud-credentials` is deferred, not rejected.

## Real vs. Designed
| Step | State |
|---|---|
| Device-code login to an OIDC provider, ID-token validation, group names to approval grants | **Real in code and tests, for the CLI only**: `gateway/auth/login.py`, `gateway/auth/cli.py`, `gateway/auth/grants.py`. Not run live against a provider in this session. It writes a local file session that the browser gateway does not read. |
| Local OIDC provider for development | Real: `deploy/authentik/`. A development fixture, not a requirement. |
| Browser sign-in by device code, at the org's own IdP, through the gateway | **Not built** (proposed: reuse the CLI's code, issue the existing session cookie) |
| Browser sign-in by emailed link | Real, development stand-in: `transports/gateway_app.py`, console adapter refused in production |
| AWS IAM Identity Center device flow as the sign-in | **Withdrawn 2026-12-30.** `CreateToken`'s `idToken` is not implemented or supported, so there is no identity token to validate. |
| Executor profiles (`OpsRead`, `OpsPlan`, `OpsApplyApproved`) deployed per account, trusting the PlatformOps runtime | Designed only: [EXECUTION_CREDENTIALS.md](EXECUTION_CREDENTIALS.md), "Layer 1". Not built. |
| The link from a PlatformOps scope to its cloud account and executor identity | Partly built: the account-to-scope attachment is in `build-cloud-provider-service`; the executor-identity link is not |
| PlatformOps role bindings (request, approve) | Model, Protocol and an in-memory store only: `ResourceScopeRoleBinding` in `gateway/resource_scope_access.py`. No PostgreSQL adapter and no production path to create one. |
| What a signed-in browser user may do | Empty today (`gateway/browser_runtime_actor_postgres.py`); it will come from bindings, not from per-person cloud discovery |
| Context picker (which scope) | Not built. The UI has a free-text field with a demo default (`frontend/src/FloatingSessionPanel.tsx`); `build-context-and-settings` is 0/11 |
| Agent loop, `provision` tool, form questions, failure messages | Real, scripted models only; no real model has driven it |
| Compliance gate, `lookup_access`, reviewer | Not built (`build-ops-agent`) |
| A reviewer action, and rules for which reviews and how many approvals a plan needs | Not built |
| Sealed plan, requester/approver separation, execution gate | Real as graphs (`build-provision-flow` 11/13); the executor is an injected `ProvisionExecutor` Protocol (`gateway/provision_execution.py`) with **no implementation** |
| Revision after a plan exists | Open (`build-provision-flow` 3.5, 3.6) |
| Local read-only chat on the person's own profile | Proposed: `build-local-first-ops-agent` |
| A `doctor` report of what is missing | Proposed |

## The three rules
1. **One sign-in, with the identity the company already has,** by device code: the person
   sees a short code and a link, approves it at their own IdP where MFA lives, and returns.
   PlatformOps never sees a password.
2. **Access comes from the person's own IAM,** read at sign-in, not from a list PlatformOps
   keeps. The cloud stays the authority for what the person may do.
3. **Nothing the person should not have to know.** They pick a target from what they can
   reach, not type a scope string.

*Amended 2026-12-30, then corrected after review:* rule 1 stands as written, at the org's own IdP. The earlier amendment letting the cloud login be the sign-in is withdrawn, because AWS's device flow returns no identity token. Rule 2 now reads: what the person may *request* comes from PlatformOps bindings, and what the *agent* can do comes from its own cloud roles, with cloud IAM as the last check.

## The journey
```
1  start            platformops login / "Sign in" in the browser
2  device code      a code and a link; approve at the company IdP
3  identity         who you are, your groups                         (real in the CLI)
4  what you may ask your PlatformOps bindings                         (model only)
5  pick a target    scopes you have a binding on                      (not built)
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

The IdP must return an ID token with a stable subject and, if bindings name groups, a groups claim
(its name varies by provider and may need configuring). The org's own IdP supplies both. AWS IAM
Identity Center cannot be the sign-in, because its device flow returns no ID token.

### Step 4: what you may ask for
Corrected 2026-12-30. The person's authority to ask comes from their PlatformOps bindings
(`scope_view`, `provision_request`, `provision_approve`), matched against the identity from step 3,
directly or through an IdP group. The agent's own reach comes from the executor profile bound to the
target's account, not from the person's cloud roles. Nothing is read from the person's cloud roles.

*Withdrawn proposal, kept for the reasoning.* An earlier version of this step used the person's own
IAM Identity Center token with `ListAccounts` and `ListAccountRoles` to derive execution grants, to
avoid the org-wide discovery identity. It was withdrawn for three reasons: the device flow gives no
identity token (so it cannot also be the sign-in); a role name does not prove the role's effective
permissions, so a name-to-capability table needs a drift check it could not have; and with the agent
executing under its own roles, per-person cloud grants are not needed.

### Step 5: pick a target
The agent should never ask a person to remember `org:bu/project/workspace`. After step 4 the
UI shows the targets the person has a binding on, labeled, grouped by project and environment, with
the most recent first. The chosen scope is the resolved context the conversation already
requires (`build-guided-provision-conversation`: scope comes from the resolved context, not the
conversation). This is the work of `build-context-and-settings`.

### Steps 6 to 11: the conversation
As specified in `build-ops-agent`, `build-guided-provision-conversation` and
`build-provision-flow`: one thread, one draft, one active run; the model fills typed fields and
explains outcomes; code decides completeness, preflight, sealing, and approval; a different
person approves; a separately gated executor runs.

## Two layers of roles
Corrected 2026-12-30. The layers are no longer "the person's cloud roles" and "PlatformOps bindings".
They are what the *agent* can do and who may *ask* it to. Both must say yes, and a missing answer is a no.

| Layer | Says | Source | Where it lives |
|---|---|---|---|
| 1. Executor profiles | What the agent's cloud identity can do in an account: read, plan, apply after approval | Roles PlatformOps defines and the org deploys from reviewed code, per account | The cloud (IAM, RBAC, service accounts) |
| 2. PlatformOps bindings | Who may request, review and approve plans for a scope | PlatformOps policy, set up by org admins | `ResourceScopeRoleBinding` in `gateway/resource_scope_access.py` |

A binding names a principal (a user, or a group through an IdP/SCIM lookup), actions
(`scope_view`, `provision_request`, `provision_approve`, `scope_admin`), and a target at scope,
organization, business unit, team, project or environment, with inheritance, conditions, a state
and a version.

How they combine on a plan:
```
request    a provision_request binding on the scope
preflight  deterministic compliance gate on the draft
review     the reviews the policy requires for this plan
approve    n approvers, each with provision_approve, none of them the requester
execute    the executor takes short-lived credentials for the scope's profile, only now
```
An approver needs no cloud permission. Any change to the plan invalidates earlier reviews and
approvals (`build-provision-flow`). The model chooses none of this and never receives a credential.

**The trade-off, stated plainly.** The agent's role can be more powerful than any requester's own
access. Anyone admitted to the app could benefit from it, so every PlatformOps check is a privilege
boundary. The controls: roles narrow per tier and prod read-only; only the deterministic executor can
assume a role, and only after the gate passes; approval bound to the plan digest; the trust policy
names the gateway runtime only; and the requester and approval id carried as session tags so the cloud
audit trail names the person (the design already calls for `sts:TagSession`).

Not built, and needed beyond today's single approve action:
- **A reviewer action,** separate from approve, with typed kinds (security, data protection, cost).
  The AI reviewer of `build-ops-agent` is advisory and approves nothing; a human reviewer is different.
- **Rules for what a plan needs,** decided by code from the preflight facts and never by the model:
  prod needs two approvers, a public bucket needs a security review.
- **A durable store and an admin path for bindings.** Only the in-memory store exists. Changes to who
  may approve should be recorded, and perhaps need a second person.
- **A stable name for the person** in a binding: the subject from the IdP's ID token (see step 3).

## The executor profile catalog
Corrected 2026-12-30; replaces "The role and group catalog". The earlier version read role names off
the person's cloud account. It is withdrawn: PlatformOps now defines a small shared set of roles for
the *agent*, and the org assigns them to the agent's cloud identity per account.

| Profile | Meaning | What the role may do |
|---|---|---|
| `OpsRead` | `describe` | Read-only |
| `OpsPlan` | `plan` and `propose_change` | Read and plan generation, no mutation |
| `OpsApplyApproved` | `apply_limited` | Allow-listed actions only, assumed only after approval |

One catalog, assigned per account, subscription or project. Not a new role per request, and not one per
person. The names are illustrative; an OpenSpec change settles them.

**Definition is shared; assignment is narrow.** The three profiles are defined once and reused. What limits
where they work is the assignment, and each assignment is made at the narrowest scope the target needs: one
account, one subscription or resource group, one project. A broad assignment (an Azure management group, a
GCP folder or organization, an AWS organization-wide role) lets the agent act across everything beneath it,
and in Azure and GCP a parent-scope assignment flows down to its children. So a profile is never assigned
above the scope's attached account, subscription or project, and a wider assignment is a defect, not a
shortcut.

**Per provider (from a design review; not verified by me, confirm before building)**

| Provider | Definition | Assignment to the agent |
|---|---|---|
| AWS | An IAM role in each target account, deployed from one reusable template (for example a CloudFormation StackSet or a Terraform module; not verified here). Identity Center permission sets are for people and groups signing in, so they are not the tool for a workload identity. | The role's trust policy names the PlatformOps runtime and nothing else |
| Azure | A role definition describes permissions | A role assignment of that definition to the agent's managed identity or service principal, at the narrowest management group, subscription, resource group or resource scope |
| GCP | Role definitions at organization or project level | A binding to a service account or federated workload identity at a resource scope, using impersonation and no distributed keys |

**The link PlatformOps keeps.** A narrow configuration from a PlatformOps scope to its cloud account and
executor identity. This is target routing and not a per-user translation. The account-to-scope attachment
already exists in `build-cloud-provider-service`; the link to the executor identity does not.

**Integrity of a role we own.** A role's name proves nothing about its policy. The profiles are deployed from
reviewed infrastructure-as-code, a digest of each role's policy is recorded when it is deployed, and the
executor verifies it before assuming the role, so drift or a quiet edit stops execution. The bootstrap
path ([ACCESS_POLICY_AND_IAM_DISCOVERY.md](ACCESS_POLICY_AND_IAM_DISCOVERY.md), "New Project/Workspace
Bootstrap Flow") creates the roles once, with a tightly controlled bootstrap identity, never the agent
on the fly.

**Approval authority is PlatformOps-native,** as the access doc and the `ApprovalGrant` docstring say.
Reviewer and approver are bindings, not cloud role names, which settles the open question this document
raised earlier. An org that already has IdP groups can bind them.

## What is required
A contract: what the org sets up once, what each person needs, and what the agent checks. Corrected
2026-12-30 after review.

**The local door** needs only the tool with the optional boto3 extra, a model endpoint and key
(`PLATFORMOPS_MODEL`), and a cloud profile with read access that is already signed in. No gateway,
database, IdP or email.

**The team and org gateway**

*Once, by an org admin*
1. **An IdP with an OIDC device flow,** returning an ID token with a stable subject and, for group
   bindings, a groups claim. Authentik is a development fixture only.
2. **The executor profiles** deployed in each account, subscription or project, from reviewed code, with a
   trust or assignment to the PlatformOps runtime's cloud identity.
3. **Each cloud account attached to a PlatformOps scope** (`build-cloud-provider-service`), and the scope
   linked to its executor identity.
4. **PlatformOps bindings** saying who may request, review and approve on each scope.
5. **The gateway deployed** with PostgreSQL, secrets and a model endpoint (`define-org-deployment-topology`;
   the production key provider is not built).
6. **Policy:** org and business-unit capability ceilings, and the review and approval rules.

*Per person:* an IdP identity, MFA at sign-in, and a binding that names them or a group they belong to.

*Per plan:* at least one eligible approver for the scope who is not the requester. A one-person org needs
a second approver or an explicit policy.

**Not required:** Authentik, a PlatformOps user directory, email or SMTP, IAM Identity Center as the
sign-in, or any per-person cloud role. The email link and Authentik remain development stand-ins.

**What the agent checks (a `doctor` report, proposed).** Two separate groups.

*Startup configuration.* Required to run at all; a failure stops the gateway and names the setting.

| Check | If it fails |
|---|---|
| Database reachable and migrated | The gateway refuses to start |
| Keys and the browser origin set; no development provider in production | The gateway refuses to start and names the setting |
| The IdP's discovery document and device endpoint reachable | Sign-in is off and the page says why |

*Readiness.* Reported after start, per person and per scope. A failure turns off one capability with a clear
message and never crashes the gateway.

| Check | If it fails |
|---|---|
| A model endpoint answers (agent mode only; sign-in and the target picker need no model) | The agent is off; the picker still works |
| The person has a binding on at least one scope | "You have no access. Ask your admin to add you to group X." |
| The chosen scope is attached to an account | The target is not shown |
| The scope is linked to an executor profile for the action | Plans can be drafted but not applied |
| An approver exists for the scope | Plans can be drafted but not approved |
| The executor role's policy digest matches the record | Execution is refused |
| The agent's role is assigned at the scope's account and nothing wider | Execution is refused and the wider assignment is reported |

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
| 1 | No browser device-code sign-in | Reuse the CLI's OIDC device-flow code at the org's IdP; issue the existing session cookie | Owner decision |
| 2 | ~~No execution grants for a signed-in person~~ | **Withdrawn 2026-12-30.** Replaced by executor profiles plus bindings (gaps 10, 11, 14) | None |
| 3 | The two doors do not connect | A later "submit this draft to the organization gateway" step from the local chat | Open in `build-local-first-ops-agent` |
| 4 | Nothing produces infrastructure | A real `ProvisionExecutor` that assumes an executor profile after the gate | `EXECUTION_CREDENTIALS.md`; gap 11 |
| 5 | A one-person organization cannot finish a plan | Approval must be a different person; a solo user needs a second approver or an explicit policy | Owner decision |
| 6 | The scope field is free text with a demo default | The picker in step 5, from the person's bindings | `build-context-and-settings` |
| 7 | An expired session tells people to open a sign-in link | After gap 1, say "sign in again" with a button | Gap 1 |
| 8 | A real model has never driven the loop | A manual trial (`deliver-ops-agent-first-slice` 6.1, 6.2) | A model and credentials |
| 9 | No reviewer action, and no rules for which reviews and how many approvals a plan needs | A typed reviewer action; rules decided by code from preflight facts | An OpenSpec change |
| 10 | Role bindings have no durable store or admin path | A PostgreSQL adapter and recorded changes; decide whether changing approvers needs a second person | An OpenSpec change |
| 11 | The executor profile catalog, the scope-to-identity link and the policy-digest check do not exist | Publish the catalog, deploy it through the bootstrap path, record and verify digests | An OpenSpec change |
| 12 | ~~Layer 2 roles from cloud role names or a PlatformOps list~~ | **Resolved 2026-12-30:** a PlatformOps list (bindings), as the access doc already says | None |
| 13 | The person's stable name for bindings and audit | The subject in the IdP's ID token; AWS's device flow cannot supply one (verified) | Gap 1 |
| 14 | Confused-deputy controls on the executor | Tier-narrow roles, prod read-only, trust only the gateway runtime, session tags with requester and approval id, approval bound to the digest | Part of gap 11 |
| 15 | Azure and GCP executor mechanisms are unverified | Verify role assignment, impersonation and federation against current docs before building | Verification |
| 16 | A profile assigned at a parent scope (Azure management group, GCP folder or organization, an AWS organization-wide role) widens the agent's reach to every child | Assign only at the scope's own account, subscription or project; the readiness check reports and refuses anything wider | Part of gap 11 |

## Build order that makes the journey real, smallest first
1. Browser device-code sign-in at the org's IdP, reusing the CLI's code (gaps 1, 13, 7).
2. The binding store and the context picker built on it (gaps 10, 6).
3. The executor profile catalog, the scope-to-identity link, the digest check and the `doctor` report
   (gaps 11, 14). AWS first.
4. The reviewer action and plan rules (gap 9).
5. The real-model trial, with a binding and a read-only executor profile for the trial user (gap 8).
6. A real executor that applies after approval (gap 4); approval for solo users (gap 5).

Steps 1 and 2 are the entry experience: sign in, see what you may ask for, pick it. They need no executor
and no model. The local door can be built in parallel because it shares nothing with the gateway.

## Sources
- [CreateToken, IAM Identity Center OIDC API](https://docs.aws.amazon.com/singlesignon/latest/OIDCAPIReference/API_CreateToken.html): the reason the cloud login cannot be the sign-in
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
