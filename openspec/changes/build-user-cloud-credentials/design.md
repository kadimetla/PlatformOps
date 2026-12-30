## Context
`docs/ACCESS_POLICY_AND_IAM_DISCOVERY.md` chose PlatformOps's own read-only discovery
identity plus a narrow per-workspace execution identity, and rejected acting as the user
for the MVP (custody and refresh, three delegation models, a muddier audit story, broad
user credentials inside PlatformOps). None of that is built: a signed-in user has empty
grants (`gateway/browser_runtime_actor_postgres.py`), and the executor is designed only
(`docs/EXECUTION_CREDENTIALS.md`).

The project owner asked for a way to use the ops agent that is simple and non-intrusive,
and proposed a browser device flow so the user's own cloud permissions apply. This change
keeps the rejected model's costs visible and contains them: one cloud first, memory only,
on demand, behind the unchanged approval gate.

## Decisions

### A seam, not a framework
One protocol, `CredentialSource`, with `connect`, `current` and `disconnect`, returning a
`CloudCredential` value (account, key id, secret, session token, expiry, person). Its secret
fields are hidden from `repr`. A holder keeps it in a dict in process memory, keyed by
session, person and account, with an injected clock for expiry. Nothing is persisted, so
a restart is a disconnect. The executor receives a handle, never the secret in graph state
(`docs/EXECUTION_CREDENTIALS.md`, "Nothing secret in graph state").

### AWS first, through IAM Identity Center's device flow
Verified against AWS's documentation on 2026-12-29: the IAM Identity Center OIDC service
implements the parts of RFC 8628 needed for CLI single sign-on, as `RegisterClient`,
`StartDeviceAuthorization` and `CreateToken`; polling can answer authorization-pending and
slow-down; the access token can fetch short-term credentials for the accounts assigned to
the person. Permission-set session length defaults to and has a minimum of one hour, with a
maximum of twelve, and ending a person's access does not cut role sessions already issued.

The flow: register a client, start a device authorization, show the code and link in the
chat, poll `CreateToken` at the returned interval, then fetch role credentials for the one
account attached to the request's scope. Two settings are new: the Identity Center start
URL and its region. Both fail startup if malformed.

### Non-intrusive means four rules
No new login page, since the card appears in the existing chat. No prompt unless an approved
action needs a credential. No extra approval beyond the existing gate. One tap to disconnect.

### The gateway's checks do not move
A held credential is not authority. The approval record, the scope check and the policy
ceiling still decide, and the credential must belong to the requester and to the account the
scope is attached to (`build-cloud-provider-service`). Whether execution grants stay, now
that the cloud can enforce the person's own rights, is not decided here.

### Correction to an earlier suggestion
It was suggested that an AWS session policy could narrow the credentials. Identity Center
role credentials carry the full power of the permission set, and session policies belong to
`AssumeRole`. Narrowing therefore needs either a narrower permission set per tier, or using
these credentials to assume a narrow execution role, where role chaining limits the session
to one hour. This is unverified and is an open question below, so the blast radius of the
agent is the person's whole permission set until it is settled.

## Risks / Trade-offs
- **The agent can do whatever that permission set allows.** This is the largest risk and is
  why no executor is added here.
- **Revocation lags.** Active role sessions run to their expiry after access is ended.
- **A prompt-injected plan acts with a real person's rights.** The approval gate is the
  control; the credential is never reachable from the model's context.
- **Client secret handling.** The registered client's secret is a credential too. It is kept
  in memory and re-registered after expiry, so a restart re-registers.
- **One cloud, one flow.** Azure and GCP behave differently and are out of scope.

## Migration Plan
Additive and off by default: with the two settings unset there is no connect command, no card,
and no behavior change. Nothing is migrated.

## Open Questions
- Where does the executor run, the gateway or the user's machine? If it runs locally, the
  user's own `aws sso login` profile would avoid gateway custody entirely, as a second source.
- Which role does the credential use for an account? Options are the registry's named
  permission set or `ListAccountRoles` with a refusal on ambiguity.
- Can these credentials be narrowed, and is chaining into a narrow role acceptable at one hour?
- Is the registered client persisted, or re-registered at every start?
- Does the device flow need an `https` verification URI the chat can open, and what does the
  card do when the browser cannot?

## Verify before build
These were not confirmed in the documentation read for this proposal:
- the exact portal operation and endpoint that returns role credentials (the search returned
  both an Account Access Runtime page and a portal API page, and they differ);
- the exact device-code grant-type string (the sources used two spellings);
- the client registration lifetime and how to refresh a token;
- the response fields available to show the code and a complete link.
