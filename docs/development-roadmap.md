# Delivery plan

Deliver in order. Each phase ends with a runnable check where applicable, updated setup and status notes, known gaps and a stop for review. At each phase boundary, commit the verified changes, push the project history to `coffee-hash/DataMind-AI` on `main`, and verify the remote commit. If GitHub denies the push, report the blocker and preserve the local commits. IDs refer to [requirements](requirements.md).

|Phase|Scope|Exit evidence|
|---|---|---|
|1|Specification, diagrams, contracts, folder tree|Check links, diagrams and scope coverage|
|2|Local full-stack shell, themes, health, storage and tooling (F01)|Production build, real PostgreSQL probe, browser integration and outage test|
|3|Accounts, sessions and project ownership (F02)|Upgrade/downgrade migrations, revoked session and foreign-ID tests|
|4|Dataset Hub, source ingestion and versioned Parquet (F03)|Round trips, quotas, malformed input, cleanup and isolation|
|5|Automated data profiling and quality analysis (F03a)|All import paths, reference statistics, sampling labels, configurable scores and version isolation|
|6|Preprocessing and feature engineering (F04a)|Immutable cleanup, recipe replay, target protection, chronological and grouped splits, training-only transformations and sampling|
|7|Automated EDA and interactive visualization (F05)|Reference statistics, bounded plots, hypothesis tests, dashboard persistence, isolation and PNG export|
|8|AutoML Studio (F06)|Fold isolation, baseline comparisons, chronological evaluation, cancellation, live progress and saved artifacts|
|9|Evaluation and optimization (F06)|Identical validation folds, untouched holdout, trial history, metric direction and final selection|
|10|PyTorch training (F06)|Tiny CPU fits, checkpoint reload, cancellation and parity|
|11|Prediction and explanation (F07)|Reload parity, incompatible schema and attribution checks|
|12|[Natural language SQL analytics](sql-playground.md) (F08a)|AST enforcement, scoped DuckDB, result accuracy, saved queries and CSV|
|13|[Dataset assistant](ai-architecture.md) (F08)|Scoped retrieval, grounded streaming, tool validation, explicit training confirmation|
|14|[Project reports](reports.md) (F09)|Self-contained safe export and reproducible provenance|
|15|[Integration and finalization](release-checklist.md)|One-project journey, offline dataset matrix, static checks, performance and release notes|
|Planned|Operational hardening|Backup recovery, accessibility audit and concurrent load tests|

The Phase 5 brief prioritizes [data quality](profiling.md). Durable job execution (F10) remains a prerequisite for long-running work. Schedule it before operations that need cancellation or recovery and verify lease recovery, concurrent claims, WebSocket authorization and polling. Phases 5–7 use the bounded synchronous import worker. The Phase 7 brief prioritizes the [exploration studio](exploration.md). Phase 8 adds [classical training](automl.md) with one supervised local process and persisted progress. Phase 9 adds [validation reports, tuning and model selection](evaluation.md). Phase 10 adds [PyTorch networks and early stopping](deep-learning.md) on the same evaluation folds. Phase 11 adds [verified model inference and explainability](predictions.md). The Phase 12 brief prioritizes SQL analytics. Phase 13 adds the grounded assistant and project briefs. Phase 14 delivers the report designer and immutable snapshots. General-purpose editing and durable queues remain planned.

## Test strategy

Use Pytest for pure services, generated small fixtures with varied column names, and API contracts. Integration runs use a disposable PostgreSQL database and temporary storage. Never truncate a developer database. Verify all new reads, writes, jobs, exports and sockets against a second owner and sibling project. Test failure paths as well as success. For leakage tests, perturb test rows and assert unchanged preprocessing, training and ranking. Compare statistics to hand-calculated fixtures.

Use Vitest for validation, state and client failure handling. Use Playwright against running services for mouse, keyboard, narrow viewport, themes and recovery. Keep provider-dependent checks opt-in. Run type checking, lint, formatting, production build and relevant suites before each phase handoff. Report skipped checks explicitly.
