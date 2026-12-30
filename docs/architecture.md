# System architecture

## Decision

Use a modular monolith. A single Python package owns HTTP handlers, services, SQLAlchemy repositories and an optional worker entry point. A separate local process for CPU work keeps FastAPI responsive while sharing code and configuration. PostgreSQL doubles as a durable queue so the operator needs no broker. Next.js handles presentation and proxies same-origin API calls. No separate model server is required for training.

```mermaid
flowchart LR
  U[Browser] --> N[Next.js App Router]
  N -->|HTTP| A[FastAPI v1]
  U -. authenticated WebSocket .-> A
  subgraph Python
    A --> S[Domain services]
    W[Local worker] --> S
    W --> E[Tabular and training engines]
    W --> R[Assistant tools]
  end
  S --> D[(PostgreSQL)]
  W -->|claim and heartbeat| D
  S --> F[(Project files)]
  E --> F
  R --> C[(Local Chroma)]
  R --> O[Ollama or opt-in Gemini]
```

## Source map

- frontend/src/app owns route groups, layouts, metadata and page composition. components contains ui, layout, charts and feedback primitives. features groups domain forms and queries. lib/api, lib/query and lib/validation own transport, caching and schemas. stores owns ephemeral UI state. styles and public hold tokens and assets. tests separates unit and e2e.
- backend/app/core owns settings, errors, logging and security. db owns sessions and shared metadata. storage owns safe path derivation and atomic writes. modules groups auth, projects, datasets, cleaning, exploration, training, models, predictions, explanations, assistant, reports and jobs. Within each feature use router, schemas, service, repository and models as needed. Training owns runs. Only services coordinate across modules. Never import HTTP handlers into engines.
- engines/tabular, ml, dl and rag accept typed inputs and scoped files. worker maps fixed job kinds to services. backend/alembic/versions owns DDL. tests separates fixtures, unit, integration and contracts.
- Request flow is router → authenticated scope → service → repository. One session per request or worker transaction. Never hold a transaction during file parsing, model calls or fitting.

## Storage and ingestion

Imports and [version profiles](profiling.md) use synchronous requests with a shared limit of two local subprocesses. The profiling module checks scope, releases its connection during analysis and locks the project to publish results. The tabular engine reads normalized Parquet. Changing weights or target reuses stored summaries. The [preprocessing module](preprocessing.md) uses the same worker pool. Exploratory publication uses ingestion staging and a project lock. Predictive execution splits the original input before planning or fitting and stores only the recipe. The [exploration studio](exploration.md) runs filtered statistics, aggregates, tests and bounded data selection in this worker. The client renders interactive Plotly traces from validated series and handles PNG exports. PostgreSQL stores version-scoped chart settings and order. The durable job architecture below is planned. See [Dataset Hub](dataset-hub.md) for limits and formats.

1. Require a live session and session-bound CSRF token for ingestion. Resolve project ownership and any existing dataset first. Stream uploads to a private temporary directory under STORAGE_ROOT/tmp. Validate size while streaming. Discard the staging directory on validation failure or after a sheet/table listing.
2. Launch the format reader or generator with limited resources and a restricted environment. Validate shape, unique headers, scalar types and decoded size. Write compressed Parquet with PyArrow. Return only bounded schema and source metadata to the API.
3. Recheck ownership and lock the project row. Allocate immutable version metadata with a digest and per-column null counts. Publish the staged directory to STORAGE_ROOT/projects/{owner_uuid}/{project_uuid}/{dataset_uuid}/{version_uuid}/ using an atomic rename. File names are original and data.parquet. No submitted name enters a path. A commit failure removes the published directory.
4. Recheck ownership on details, row queries and downloads. DuckDB uses generated aliases, allowlisted predicates and bound parameters on normalized Parquet. No user SQL is accepted. Return attachments through authenticated endpoints only.
5. For deletion, move the dataset or project directory into private staging before cascading metadata deletion. Restore it if commit fails and purge it on success. Disk and database commits cannot be fully atomic across a host crash. Pause writes for coordinated backups. Reconcile staging and artifact directories against committed version UUIDs before recovery.

## Durable operations (planned)

Insert a queued job and its validated parameters in one transaction. Claim the oldest eligible row with FOR UPDATE SKIP LOCKED, assign a lease UUID, mark running and commit. A supervisor launches a bounded child with thread and memory limits. Heartbeat every 5 s. Update stage, monotonic percentage and sequence at most once per second. Check cancellation between batches, trials and epochs. Terminate stuck children after a grace period. Mark stale leases failed after 60 s without heartbeat. Gate completion on the current lease and absence of cancellation inside the publishing transaction.

States are queued → running → succeeded or failed. Queued or running may transition to cancelled. Retries get fresh IDs and retain the original job link. Never silently rerun a costly job. Use GET as source of truth and poll every 2 s when WebSockets are unavailable. The API streams changed job snapshots from PostgreSQL, including a snapshot on reconnect. No in-memory queue is required.

## Security boundaries

Use Argon2id, rate-limited login, short-lived signed JWTs with pinned algorithm, issuer, audience, subject, session and expiry. Rotate opaque refresh tokens stored hashed. Check session revocation on each request. Use HttpOnly SameSite cookies, Secure over HTTPS, strict Origin validation and session-bound CSRF tokens on mutations. Allow explicit local CORS origins only. Validate socket Origin and session and close on expiry. Resolve owner from the session, join project ownership before child queries, and include project ID in every child lookup. Recheck in workers, retrieval and downloads. Clear client caches on logout. Redact exceptions and audit destructive operations. Local loopback HTTP is a development exception.
