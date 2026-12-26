## ADDED Requirements

### Requirement: The local store holds only non-authoritative local data
The system SHALL keep draft bundles, an outbox, cached receipts, cached
read-only org views, and local-mode conversations in the local store, and
SHALL NOT make any authorization decision from its contents. It SHALL NOT
store credentials, bearer tokens, raw identity tokens, or signing keys.

#### Scenario: Cached queue entry is stale
- **WHEN** a cached org view is older than its freshness window
- **THEN** it is labeled stale and is not used to allow any action

#### Scenario: Credential written to the store
- **WHEN** code attempts to persist a token or key through the store interface
- **THEN** the store rejects it

### Requirement: The outbox is atomic and idempotent by bundle digest
The system SHALL enqueue a submission at most once per bundle digest and SHALL
change a submission's state in a single transaction, so a crash never loses
or duplicates it.

#### Scenario: Same bundle enqueued twice
- **WHEN** a bundle with an existing digest is enqueued again
- **THEN** the existing outbox row is returned and no second row is created

#### Scenario: Crash during submit
- **WHEN** the process stops after a submission is marked in flight
- **THEN** on restart the row is retried, not lost or duplicated

### Requirement: Schema migrations are versioned and fail closed
The system SHALL apply numbered migrations in order within a transaction and
SHALL refuse to open a database whose schema version is newer than the code.

#### Scenario: Newer schema
- **WHEN** the database schema version exceeds the version the code supports
- **THEN** opening fails with a clear error and nothing is modified

### Requirement: The local database is private and purgeable
The system SHALL keep the connection string out of the store, SHALL use tables
and a database role limited to the store, SHALL purge acknowledged outbox rows
and expired cache entries on a configured retention, and SHALL provide a
command that removes all local data.

#### Scenario: No connection string in the data
- **WHEN** every row of the store's tables is read
- **THEN** none holds a connection string, token or key

#### Scenario: Explicit purge
- **WHEN** the user requests a purge
- **THEN** all bundles, outbox rows, receipts and caches are removed

### Requirement: An unreachable database fails closed
The system SHALL report the store unavailable when its database cannot be reached, SHALL NOT submit or acknowledge a bundle while it is unavailable, and SHALL resume without losing queued rows when it returns.

#### Scenario: Database down during submit
- **WHEN** the database is unreachable when a submission is attempted
- **THEN** the call reports the store unavailable, nothing is marked submitted, and the queued row is still pending after recovery
