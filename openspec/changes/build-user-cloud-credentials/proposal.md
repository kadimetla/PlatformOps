## Why
The access design (`docs/ACCESS_POLICY_AND_IAM_DISCOVERY.md`, "Core Decision") rejected
acting as the user for the MVP, because of token custody, three delegation models and a
muddier audit trail. The cost of that choice is large: provider discovery, a mapping table,
an org-wide read identity and an OIDC sign-in, none of which exist, so a signed-in user
has no grant and the agent cannot get past "target not found or not accessible".

This change proposes the lighter alternative the project owner asked for: a person
connects their own cloud account once, from the chat, through the cloud's own device
sign-in, and the cloud itself decides what they may do. It starts with AWS. The aim is a
way to use the ops agent that is simple and non-intrusive: no new login screen, no
passwords or keys handed to PlatformOps, and no prompt unless an approved action needs
a credential.

It delivers only the credential acquisition seam. The executor that would use the
credential is not built (`docs/EXECUTION_CREDENTIALS.md`, designed only), so nothing
here provisions anything.

## What Changes
- Add a **`CredentialSource` seam** and an **in-memory-only credential holder**, bound to
  one session, one person and one cloud account, discarded at expiry, disconnect or restart.
- Add an **AWS IAM Identity Center device-flow source**: register a client, start a device
  authorization, poll for the token, then fetch short-term role credentials for one account.
- Add a **"Connect AWS" card** in the chat and typed connect and disconnect commands, shown
  only when an approved action needs a credential.
- Keep the **approval gate, scope checks and policy ceiling unchanged**: holding a
  credential grants nothing.
- Amend `ACCESS_POLICY_AND_IAM_DISCOVERY.md` and `EXECUTION_CREDENTIALS.md` with dated notes
  recording this alternative and what it does and does not replace.

## Non-Goals
- The executor, plan or apply, and any live provisioning.
- Azure and GCP, which follow only if AWS proves the shape.
- Provider discovery, an OIDC or SAML sign-in, and removing execution grants. This change
  does not decide whether grants stay; it makes discovery less urgent.
- Storing any credential, token or client secret in the database, a log, graph state or an
  event.
- Narrowing a credential below its permission set (an open question, see the design).

## Capabilities

### New Capabilities
- `user-cloud-credentials`: on-demand, consented, in-memory-only use of a person's own
  short-term cloud credential, bound to their scope and account, behind the unchanged
  approval gate.

### Modified Capabilities
None.

## Impact
Adds a new module under `gateway/` for the seam and holder, a source for AWS, two typed
commands, one A2UI card and two settings. Depends on `build-cloud-provider-service` (the
attached cloud container for a scope, complete) and, for any use of the credential, on the
executor of `build-provision-flow`. Needs a real AWS IAM Identity Center only for the manual
trial; every other task uses fakes.
