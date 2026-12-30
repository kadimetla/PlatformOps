## 1. The seam and the in-memory holder (fakes only)

- [ ] 1.1 Add the `CloudCredential` value with secret fields hidden from `repr`, and the `CredentialSource` protocol; verify no secret appears in `repr`, `str` or a validation error.
- [ ] 1.2 Add the in-memory holder keyed by session, person and account with an injected clock; verify expiry, disconnect and an empty holder after a new instance (a restart).
- [ ] 1.3 Add a hygiene test over a full fake flow; verify no credential, token or client secret appears in any log, event, state or message.

## 2. The AWS device-flow source against a fake

- [ ] 2.1 Resolve the "Verify before build" items against current AWS documentation and record each answer in `design.md` with its source.
- [ ] 2.2 Add the Identity Center start URL and region settings; verify a missing or malformed value stops startup and names the setting.
- [ ] 2.3 Implement register, start, poll and fetch against a fake client; verify the interval, authorization-pending, slow-down, code expiry and denial.
- [ ] 2.4 Verify a credential for an account other than the scope's attached container is refused.

## 3. The chat

- [ ] 3.1 Add typed connect and disconnect commands and the "Connect AWS" card through the existing command path; verify the principal comes from the cookie and authority-bearing fields are rejected.
- [ ] 3.2 Show the card only when an approved action needs a credential; verify a conversation with no cloud action never prompts.
- [ ] 3.3 Verify denied, expired-code and unreachable-cloud each give one short message with no secret and the next message works.

## 4. The gate is unchanged

- [ ] 4.1 Verify a held credential with no recorded approval is refused and unused, and a credential belonging to another person is refused.

## 5. A live trial (manual, needs an AWS IAM Identity Center and a person's consent)

- [ ] 5.1 Connect through the real device flow and make one read-only identity call; save the transcript without secrets and list every failure.
- [ ] 5.2 Add a dated findings note here and decide the next step; do not tick this without a saved transcript.

## 6. Documents and verification

- [ ] 6.1 Add dated notes to `docs/ACCESS_POLICY_AND_IAM_DISCOVERY.md` and `docs/EXECUTION_CREDENTIALS.md` recording this alternative and what it does not replace.
- [ ] 6.2 Run focused tests with fakes and no credentials, then `uv run pytest -q`.
- [ ] 6.3 Run `openspec validate build-user-cloud-credentials --strict` and add the change to `docs/ROADMAP.md`.
