# Delivery plan

Deliver in order. Each phase ends with a runnable check where applicable, updated setup and status notes, known gaps and a stop for review. IDs refer to [requirements](requirements.md).

|Phase|Scope|Exit evidence|
|---|---|---|
|1|Specification, diagrams, contracts, folder tree|Check links, diagrams and scope coverage|
|2|Local full-stack shell, themes, health, storage and tooling (F01)|Production build, real PostgreSQL probe, browser integration and outage test|
|3|Accounts, sessions and project ownership (F02)|Upgrade/downgrade migrations, revoked session and foreign-ID tests|
|4|Dataset Hub, source ingestion and versioned Parquet (F03)|Round trips, quotas, malformed input, cleanup and isolation|
|5|Job worker, progress and cancellation (F10)|Lease recovery, concurrent claims, WebSocket authorization and polling|
|6|Cleaning and EDA (F04–05)|Recipe replay, parent digest unchanged, reference statistics and accessible charts|
|7|Classical training and tuning (F06)|Fold isolation, baseline, budget stop and reproducibility|
|8|PyTorch training (F06)|Tiny CPU fits, checkpoint reload, cancellation and parity|
|9|Prediction and explanation (F07)|Reload parity, incompatible schema and attribution checks|
|10|Grounded assistant (F08)|Citation checks, prompt injection, abstention and offline behavior|
|11|Reports (F09)|Self-contained safe export and reproducible provenance|
|12|Hardening (N01–06)|Accessibility, recovery, load and complete user journey|

## Test strategy

Use Pytest for pure services, generated small fixtures with varied column names, and API contracts. Integration runs use a disposable PostgreSQL database and temporary storage. Never truncate a developer database. Verify all new reads, writes, jobs, exports and sockets against a second owner and sibling project. Test failure paths as well as success. For leakage tests, perturb test rows and assert unchanged preprocessing, training and ranking. Compare statistics to hand-calculated fixtures.

Use Vitest for validation, state and client failure handling. Use Playwright against running services for mouse, keyboard, narrow viewport, themes and recovery. Keep provider-dependent checks opt-in. Run type checking, lint, formatting, production build and relevant suites before each phase handoff. Report skipped checks explicitly.
