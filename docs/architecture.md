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

Use STORAGE_ROOT outside public assets. incoming and tmp are private staging areas. projects/{owner_uuid}/{project_uuid}/ contains raw, versions, models, predictions, reports and indexes. Use server UUIDs for filenames. A relative artifact key is resolved under the verified project root. Reject symlinks, absolute paths and escaping segments. Never mount this directory as static files.

1. Authorize before reading. Stream chunks into incoming with byte count, quota and SHA-256. Treat the original name as display text. Check file signature and parseability. Reject archives, nested schemas, duplicate headers and invalid encoding.
2. Move to immutable raw storage, create dataset and ingest job atomically in metadata. Clean unreferenced files after failures. Inspect Parquet metadata and bound decoded bytes, rows, columns, string lengths and elapsed time even for compressed inputs.
3. Infer a candidate schema with PyArrow. Validate all batches against it. Report row/column conversion errors without logging values. Preserve null semantics and assign stable internal row IDs. Write chunked Parquet to tmp on the same filesystem, verify count and digest, then rename and commit metadata with job success.
4. DuckDB reads selected columns with bound values and validated identifiers from the schema. Disable extension loading and arbitrary file queries. Use Pandas, NumPy, SciPy and Statsmodels for bounded analyses. Cap conversions to memory. Preview from Parquet. Cleaning creates a child version with an ordered recipe. Learned transforms follow the [training rules](ml-workflow.md).
5. Downloads recheck scope and use attachment headers. Escape spreadsheet formula prefixes on CSV export. Project removal first blocks reads and jobs, stops workers, purges Chroma and files idempotently, then cascades metadata. Sweep abandoned staging and unreferenced outputs after a grace period. Pause writes for coordinated database and filesystem backups.

## Durable operations

Insert a queued job and its validated parameters in one transaction. Claim the oldest eligible row with FOR UPDATE SKIP LOCKED, assign a lease UUID, mark running and commit. A supervisor launches a bounded child with thread and memory limits. Heartbeat every 5 s. Update stage, monotonic percentage and sequence at most once per second. Check cancellation between batches, trials and epochs. Terminate stuck children after a grace period. Mark stale leases failed after 60 s without heartbeat. Gate completion on the current lease and absence of cancellation inside the publishing transaction.

States are queued → running → succeeded or failed. Queued or running may transition to cancelled. Retries get fresh IDs and retain the original job link. Never silently rerun a costly job. Use GET as source of truth and poll every 2 s when WebSockets are unavailable. The API streams changed job snapshots from PostgreSQL, including a snapshot on reconnect. No in-memory queue is required.

## Security boundaries

Use Argon2id, rate-limited login, short-lived signed JWTs with pinned algorithm, issuer, audience, subject, session and expiry. Rotate opaque refresh tokens stored hashed. Check session revocation on each request. Use HttpOnly SameSite cookies, Secure over HTTPS, strict Origin validation and session-bound CSRF tokens on mutations. Allow explicit local CORS origins only. Validate socket Origin and session and close on expiry. Resolve owner from the session, join project ownership before child queries, and include project ID in every child lookup. Recheck in workers, retrieval and downloads. Clear client caches on logout. Redact exceptions and audit destructive operations. Local loopback HTTP is a development exception.
