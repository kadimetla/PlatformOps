## ADDED Requirements

### Requirement: The organization database is private and reachable only by the gateway
The system SHALL run the organization's PostgreSQL on a private network with
no public endpoint and SHALL give a database credential only to the gateway.
Local tools and browsers SHALL reach the system only through the gateway's
HTTPS API.

#### Scenario: Local tool needs data
- **WHEN** a local tool requires organization data
- **THEN** it calls the gateway API and holds no database credential

### Requirement: Secrets come from a secret manager and development providers refuse production
The system SHALL load the database DSN and signing and HMAC keys through a
production provider interface backed by a secret manager and SHALL stop
startup if a development-only provider is selected in a production
environment. Secrets SHALL NOT appear in logs, errors or health output.

#### Scenario: Development key in production
- **WHEN** the environment is production and a local-environment key provider is configured
- **THEN** startup fails and no key material is read

#### Scenario: Secret manager unavailable
- **WHEN** required secrets cannot be retrieved at startup
- **THEN** the gateway fails closed with no fallback to a local file

### Requirement: Runtime and migration database roles are separate
The system SHALL run the gateway with a role that cannot alter schema or
create roles and SHALL apply migrations only through a separate migration
role used by the deploy step.

#### Scenario: Runtime role attempts schema change
- **WHEN** the gateway's database role attempts a schema change
- **THEN** the database refuses it

### Requirement: Startup verifies configuration and migration level
The system SHALL refuse to start when required settings are missing, when
migrations are behind the code, or when configuration requires TLS and the
database connection is not encrypted.

#### Scenario: Migrations behind
- **WHEN** the applied migration level is older than the code requires
- **THEN** startup fails and no route is served

### Requirement: Backups and restore are defined and rehearsed
The system SHALL enable automated backups with point-in-time recovery and
SHALL document a restore procedure that has been exercised into an isolated
database.

#### Scenario: Restore rehearsal
- **WHEN** the runbook's restore procedure is executed against a backup
- **THEN** the restored database passes the gateway's migration-level check and is not connected to the production gateway

### Requirement: Health and logs do not leak internals
The system SHALL expose separate liveness and readiness checks that report
status without connection details and SHALL NOT log request bodies, tokens
or plan contents.

#### Scenario: Readiness while database is down
- **WHEN** the database is unreachable
- **THEN** readiness reports not ready without a connection string or driver error text
