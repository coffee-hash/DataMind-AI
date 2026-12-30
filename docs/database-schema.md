# PostgreSQL schema

Target PostgreSQL 17. This is the migration plan. Phase 3 implements users, sessions, password_reset_tokens and projects in revision 25432dfa88d0. Remaining tables are planned. Use UUID primary key id and created_at timestamptz default now() everywhere. UUIDs are server generated. Fields are required unless marked ?. Names, keys, statuses and digests are text. *_at fields are timestamptz. *_id fields are UUIDs. JSON means JSONB validated against a versioned Pydantic schema. Store bulk data on disk.

## Logical dictionary

|Table|Fields beyond defaults|Additional indexes and constraints|
|---|---|---|
|users|email (normalized lowercase), name, password_hash, disabled_at?|unique email|
|sessions|user_id → users, refresh_hash, device, expires_at, revoked_at?|unique refresh_hash, user_id, expires_at|
|password_reset_tokens|user_id → users, token_hash, expires_at, used_at?|unique token_hash, user_id, expires_at|
|projects|owner_id → users, name, description, updated_at (deleting_at planned for async purge)|unique (owner_id, lower(name)), (owner_id, created_at, id)|
|jobs|kind, state, input JSON, stage, progress smallint, seq bigint, lease_id?, heartbeat_at?, cancel_at?, finished_at?, error_code?, retry_id? → jobs|progress 0..100, (created_at,id) where queued, heartbeat_at where running|
|datasets|name, raw_key, sha256, bytes bigint, ingest_id → jobs|unique ingest_id, bytes > 0|
|versions|dataset_id → datasets, parent_id? → versions, job_id → jobs, parquet_key, sha256, row_count bigint, columns JSON, recipe JSON|unique job_id, unique (project_id,dataset_id,id), nonnegative count|
|analyses|version_id → versions, job_id → jobs, kind, config JSON, summary JSON|unique job_id|
|runs|version_id → versions, job_id → jobs, task, target, engine, config JSON, split_key, metrics JSON, environment JSON|unique job_id, (project_id,version_id,created_at)|
|models|run_id → runs, artifact_key, digest, signature JSON, test_metrics JSON|unique run_id|
|predictions|model_id → models, version_id? → versions, job_id → jobs, output_key, row_count bigint|unique job_id|
|explanations|model_id → models, prediction_id? → predictions, job_id → jobs, method, output_key|unique job_id|
|indexes|version_id → versions, job_id → jobs, collection, embedding, digest|unique collection, unique job_id|
|threads|index_id → indexes, title|(project_id,index_id,created_at)|
|messages|thread_id → threads, role, body, citations JSON, job_id? → jobs|(project_id,thread_id,created_at,id)|
|reports|version_id → versions, job_id → jobs, manifest JSON, html_key|unique job_id|
|audit_events|actor_id → users, action, resource_id?, request_id|(project_id,created_at)|

All tables from jobs down include project_id → projects.id with ON DELETE CASCADE, UNIQUE(project_id,id) and a listing index (project_id,created_at,id). Each arrow between scoped tables is a composite FK (project_id,field) → (project_id,id). Include dataset_id in the parent version FK to enforce same dataset. Add B-tree indexes on referencing FK columns where no existing index has the same leading keys. Global unique job IDs on outputs enforce one output per operation of that type. Do not index JSON without query evidence.

Sessions and password reset tokens cascade on user deletion. Use NO ACTION for remaining FKs. Disable users and revoke sessions before purging projects. Restrict deletion of referenced versions. Validate job kinds and states against fixed enums and message role against user or assistant. Validate opaque references in job inputs, report snapshots and citations within scope at write and use. They are provenance, never authority. A run records a completed validation comparison. A model exists only after finalization. Lock the dataset version and check existing finalized splits before exposing test metrics.

## Relationships

Every scoped entity belongs to one project. For readability the diagram shows primary ownership paths and omits repeated scope and producing-job edges defined above.

```mermaid
erDiagram
  users ||--o{ sessions : authenticates
  users ||--o{ password_reset_tokens : requests
  users ||--o{ projects : owns
  users ||--o{ audit_events : performs
  projects ||--o{ audit_events : records
  projects ||--o{ jobs : queues
  jobs o|--o{ jobs : retries
  projects ||--o{ datasets : contains
  datasets ||--o{ versions : snapshots
  versions o|--o{ versions : derives
  versions ||--o{ analyses : summarizes
  versions ||--o{ runs : trains
  runs ||--o| models : finalizes
  models ||--o{ predictions : produces
  versions o|--o{ predictions : supplies
  models ||--o{ explanations : explains
  predictions o|--o{ explanations : contextualizes
  versions ||--o{ indexes : grounds
  indexes ||--o{ threads : scopes
  threads ||--o{ messages : holds
  versions ||--o{ reports : documents
```
