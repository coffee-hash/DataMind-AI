# Software requirements specification

## Purpose and constraints

An individual analyst without programming experience should be able to turn a local CSV or Parquet file into an auditable prediction and a shareable report. One developer maintains a single-machine installation. Assume a trusted host, one background worker, CPU training, CSV with a header, XLSX, JSON, Parquet, SQLite, local samples, synthetic generation, flat typed columns and bounded data. PostgreSQL and disk are durable. Internet access is optional after dependencies and local model weights have been provisioned. Target current Chromium and Firefox on desktop and mobile widths.

Initial exclusions include shared editing, organization administration, arbitrary SQL or Python, notebooks, distributed execution, scheduled retraining, production model serving, cloud storage, GPU requirements and regulated-data compliance. The assistant is optional. Manual analysis must work without model credentials.

## Principals and authorization

|Principal|Allowed|Denied|
|---|---|---|
|Visitor|Landing, coarse health, registration and sign-in. Phase 2 also exposes the empty shell.|All user data|
|Account owner|Own account, create/list own projects, read/write/delete within those projects, start/cancel jobs, ask questions and download own artifacts|Any other user's resources, including by guessed ID|
|Worker|Execute a claimed job within its verified owner and project context|Unscoped artifact access through application interfaces, accepting network requests|
|Local operator|Install, migrate, configure limits, backup and restore on the host|No application administrator role or impersonation|

A host administrator can access disk and database contents. Isolation is enforced at application boundaries. Each project has one immutable owner. No implicit cross-project access even for the same owner.

## Functional requirements and observable acceptance

|ID|Capability|Pass condition|
|---|---|---|
|F01|Service visibility|Dashboard independently reports live API and database probes and recovers after outage.|
|F02|Identity and projects|Register, sign in, refresh, sign out and create, rename or delete projects. A second account receives 404 for private IDs.|
|F03|Ingestion|Validate uploads, import samples or generate data. Preview inferred types, nulls and paginated rows. Sort, filter, search, rename, version, download and delete. Failed import publishes no partial version.|
|F03a|Quality|Generate and save version-specific dataset and column statistics. Explain each configurable deduction and skipped check. Label sample sizes, prioritize suggestions and leave source files unchanged.|
|F04|Cleaning|Preview and commit casts, renames, deduplication, missing-value policies and filters. Original and recipe remain accessible.|
|F04a|Preprocessing|Edit or automatically propose version-specific pipelines, compare outputs, save revisions, undo and redo changes and download exploratory derivatives. Protect targets, fit learned operations only on training partitions and isolate resampling.|
|F05|Exploration|Generate factual summaries and chart recommendations. Explore distributions, quantiles, time trends, group relationships and correlations. Explain hypothesis tests and caveats. Create, filter, export, save, reorder and delete version-bound plots. Label sampled charts and reject incompatible types.|
|F06|Training|Select version, target, features, task, split and budget. Compare validation metrics, inspect diagnostics, tune candidates within a budget and record the final choice. Keep test rows out of ranking and optimization. Build ANN, MLP and LSTM candidates visually with inner validation, training curves, early stopping and persisted checkpoints.|
|F07|Inference|Run single-row or batch predictions with saved preprocessing. Explain a row and global behavior with method and limitations.|
|F08a|SQL analytics|Ask questions or edit a restricted SELECT on an authorized version. Inspect generated SQL, bounded results, charts, history and exports.|
|F08|Assistant|Ask scoped questions, inspect cited evidence and receive an abstention when evidence is missing.|
|F09|Reports|Preview and export a self-contained HTML report referencing exact versions, analysis settings, metrics and limitations.|
|F10|Operations|Inspect progress, retry a failed operation as a new job and cancel without publishing partial artifacts.|

## Non-functional targets

- N01 Security. Enforce the permission matrix on every route, artifact and event. No credentials, raw rows or prompts in logs. Reject path traversal, oversized input and unsafe serialized objects.
- N02 Performance. Target p95 below 500 ms on warm metadata reads for one local user on 4 cores and 8 GB RAM across 100 requests. Default upload cap 100 MiB, preview 100 rows, one active compute job, 30 minute job timeout. Limit decoded memory separately. Benchmark before claiming these targets.
- N03 Reliability. Preserve the last committed version across cancellation and restarts. Restore database and matching artifact snapshots together. Test restoration and orphan recovery.
- N04 Reproducibility. Keep version digest, recipe, library versions, seeds, split membership, configuration and validation results. Document nondeterministic backends.
- N05 Usability. Aim for WCAG 2.2 AA, keyboard completion, focus restoration, readable contrast, accessible chart summaries and no page overflow at 360 px.
- N06 Maintainability. Typed boundaries, pinned dependency locks, reversible migrations and independent tests per feature. Introduce libraries only in the phase using them.
