# PostgreSQL schema

Target PostgreSQL 17. This is the migration plan. Phase 3 implements users, sessions, password_reset_tokens and projects in revision 25432dfa88d0. Phase 4 adds datasets, dataset_versions and dataset_columns in revision 0b32040b6cae. Phase 5 adds dataset_profiles in revision dbe0c4fd0033. Phase 6 adds recipes in revision 809711dc096b. Phase 7 adds visualizations in revision 8081e152a587. Phase 8 adds experiments, training_jobs, trained_models and model_metrics in revision 78fefa3f8887 with cascading foreign keys. Phase 9 adds nullable evaluation fields to training_jobs and trained_models in 446800303bc0. Phase 10 adds the nullable epoch trace in revision 9a58b8c80920. Phases 11–13 add predictions, SQL analytics and the conversation records detailed below. Use UUID primary key id and created_at timestamptz default now() everywhere. UUIDs are server generated. Fields are required unless marked ?. Names, keys, statuses and digests are text. *_at fields are timestamptz. *_id fields are UUIDs. Current version options use PostgreSQL JSON. Planned JSON fields use JSONB. Store bulk data on disk.

## Logical dictionary

|Table|Fields beyond defaults|Additional indexes and constraints|
|---|---|---|
|users|email (normalized lowercase), name, password_hash, disabled_at?|unique email|
|sessions|user_id → users, refresh_hash, device, expires_at, revoked_at?|unique refresh_hash, user_id, expires_at|
|password_reset_tokens|user_id → users, token_hash, expires_at, used_at?|unique token_hash, user_id, expires_at|
|projects|owner_id → users, name, description, updated_at (deleting_at planned for async purge)|unique (owner_id, lower(name)), (owner_id, created_at, id)|
|datasets|project_id → projects, name, latest integer|index project_id|
|dataset_versions|dataset_id → datasets, number integer, source, filename?, options JSON, row_count, column_count, original_bytes?, parquet_bytes, sha256|unique (dataset_id, number)|
|dataset_columns|version_id → dataset_versions, position integer, name, dtype, null_count|unique (version_id, position)|
|dataset_profiles|version_id → dataset_versions, digest varchar(64), report JSON with statistics, policy and deductions|unique version_id, cascade on delete|
|recipes|version_id → dataset_versions, name varchar(100), digest varchar(64), config JSON|index version_id, cascade on delete|
|visualizations|version_id → dataset_versions, position integer, config JSON|index (version_id, position), cascade on delete|
|jobs|kind, state, input JSON, stage, progress smallint, seq bigint, lease_id?, heartbeat_at?, cancel_at?, finished_at?, error_code?, retry_id? → jobs|progress 0..100, (created_at,id) where queued, heartbeat_at where running|
|analyses|version_id → dataset_versions, job_id → jobs, kind, config JSON, summary JSON|unique job_id|
|experiments|version_id → dataset_versions, digest, config JSON|index version_id|
|training_jobs|experiment_id → experiments, state, progress integer, stage, duration float, trials JSON?, epochs JSON?, selected_model UUID? (validated within this job under a row lock)|unique experiment_id|
|trained_models|job_id → training_jobs, algorithm, artifact?, checksums JSON?, error?, duration float, report JSON?|index job_id|
|model_metrics|model_id → trained_models, phase, name, value float|index model_id|
|predictions|model_id → trained_models, mode, count integer, result JSON|index model_id|
|query_runs|version_id → dataset_versions, question?, sql, source, result JSON|index version_id|
|saved_queries|version_id → dataset_versions, name, sql|index version_id|
|conversations|version_id → dataset_versions, title, updated_at|index version_id|
|messages|conversation_id → conversations, sequence, role, content, evidence JSON|index conversation_id, unique (conversation_id,sequence)|
|ai_tool_runs|message_id → messages, name, arguments JSON, status, job_id? → training_jobs|unique message_id|
|reports|project_id → projects, title, template, saved boolean, snapshot JSON|index project_id|
|report_sources|report_id → reports, version_id → dataset_versions|composite PK (report_id,version_id), index version_id, no other fields|
|audit_events|actor_id → users, action, resource_id?, request_id|(project_id,created_at)|

The dataset ownership FKs use ON DELETE CASCADE. Every version is scoped through its dataset and project. Columns, quality reports, recipe revisions and visualizations inherit that scope through the version. Saved chart settings include local filters and exclude global filters and rendered data. A project lock serializes dashboard changes. Reorders require exactly the current set of card IDs. The profile digest copies the recorded Parquet SHA-256. Rescoring preserves the report creation time. Paths derive from owner, project, dataset and version UUIDs. Version numbers start at one and column positions start at zero. A project row lock serializes publication and deletion. The stored SHA-256 covers normalized Parquet. Only uploads have original bytes and a filename. Each recipe revision records its source version and Parquet digest. A cleaned version keeps parent and recipe UUIDs in options. They record lineage and never confer access. All three records belong to the same dataset.

Future tables for general jobs include project_id → projects.id with ON DELETE CASCADE, UNIQUE(project_id,id) and a listing index (project_id,created_at,id). Each arrow between scoped tables is a composite FK (project_id,field) → (project_id,id). Add project scope keys to referenced tables when introducing these composite FKs. Add B-tree indexes on referencing FK columns where no existing index has the same leading keys. Global unique job IDs on outputs enforce one output per operation of that type. Do not index JSON without query evidence.

Sessions and password reset tokens cascade on user deletion. Use NO ACTION for remaining FKs. Disable users and revoke sessions before purging projects. Restrict deletion of referenced versions. Validate job kinds and states against fixed enums and message role against user or assistant. Validate opaque references in job inputs, report snapshots and citations within scope at write and use. They are provenance, never authority. Training records include failed candidates. Only the validation winner receives a test metric per experiment.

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
  datasets ||--o{ dataset_versions : snapshots
  dataset_versions ||--|{ dataset_columns : describes
  dataset_versions ||--o| dataset_profiles : summarizes
  dataset_versions ||--o{ recipes : configures
  dataset_versions ||--o{ visualizations : displays
  dataset_versions ||--o{ analyses : summarizes
  dataset_versions ||--o{ experiments : trains
  experiments ||--|| training_jobs : schedules
  training_jobs ||--o{ trained_models : compares
  trained_models ||--o{ model_metrics : scores
  trained_models ||--o{ predictions : produces
  dataset_versions ||--o{ query_runs : records
  dataset_versions ||--o{ saved_queries : scopes
  dataset_versions ||--o{ conversations : scopes
  conversations ||--o{ messages : holds
  messages ||--o| ai_tool_runs : records
  training_jobs o|--o{ ai_tool_runs : fulfills
  projects ||--o{ reports : owns
  reports ||--|{ report_sources : includes
  dataset_versions ||--o{ report_sources : supplies
```

Phase 9 creates a new experiment and job per comparison. The configuration records the source training job UUID and budget. Each successful candidate has a validation objective in model_metrics. The trained_models report contains the complete metric map, timing, size, settings, fold scores and bounded diagnostics. The selection is a job-scoped UUID checked by the service to avoid a cyclic cascade. No test metric is written for a comparison. Removing the source dataset removes the evaluation records through the existing cascade.

Phase 10 stores the network request in experiments.config.network. training_jobs.epochs holds the active fit's ordered epoch records, replaced when the next fit begins. The completed development history remains available after refresh. trained_models.report.params includes fitted dimensions, device, parameter count, best epoch and fold summaries. The job directory holds the best.pt artifact and preprocessing.joblib companion. Selection checks both files.

Revision 681d440ba2fa adds nullable trained_models.checksums and predictions with UUID primary key and created_at. Each prediction inherits version ownership via the model and cascades on model deletion. Results include normalized inputs, predictions, probabilities and optional explanation data in a single transaction. Older models have no trusted digests and remain unavailable for serving.

Revision 39fe1242149d adds query_runs and saved_queries with UUID primary keys, creation timestamps and indexed version foreign keys with cascade deletion. The history payload contains bounded result snapshots. Saved statements are independent of run history.

Revision 0660d82774fc adds conversations, messages and ai_tool_runs. A conversation belongs to an immutable version and inherits its project owner. Messages use sequential positions for stable pagination. A user turn and assistant reply are committed with the corresponding typed tool record. Evidence stores source excerpts, provider, bounded chart and table data, validated SQL and any proposed training plan. Conversation and message ownership foreign keys cascade. The training job reference uses ON DELETE SET NULL. Chroma collections are transient and reconstructed from current version evidence.

Phase 14 migration ea459ad23ff7 adds reports and report_sources. Both link keys and the project FK cascade on deletion. Publication verifies all sources under the project lock. Dataset deletion removes every linked snapshot under that same lock, including multi-source reports. Drafts and saved reports share a snapshot format. Saving changes only the saved flag.
