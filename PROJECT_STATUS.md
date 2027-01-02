# Project status

## Phase 1 • Planning

The eight design documents linked in [README](README.md) define the target system. The frontend App Router tree, backend module boundaries and test directories are scaffolded. No runtime, database tables or business logic belong to this phase. Open the Markdown files in a Mermaid-capable viewer. There is no installation or application test command for this phase.

Phase 1 validation passed. Both Mermaid diagrams rendered in Chromium. Relative links resolved and JSON examples parsed across ten documents.

## Phase 2 • Full-stack foundation complete

- Next.js App Router, strict TypeScript, Tailwind, local Inter font, shadcn/ui configuration and editable Radix-based components. The landing page describes planned features. The dashboard includes an expandable sidebar, mobile drawer, theme switcher, manual refresh and validated interval settings.
- Shared buttons, cards, table, dialog, form field, skeleton, toast, empty and error states. Zustand controls workspace preferences. TanStack Query polls two independent health endpoints through a schema-validated same-origin client.
- FastAPI factory, /api/v1/health and /api/v1/health/db, SQLAlchemy with psycopg, Alembic baseline, Pydantic settings, explicit local CORS, structured request logs, sanitized errors and request IDs. Storage initializes on startup.
- Local environment examples, ignored secrets and outputs, dependency locks, linting and formatting. See [installation and checks](README.md).

### Verification

|Check|Result|
|---|---|
|Pytest with PostgreSQL 17.12|6 passed, none skipped|
|Vitest|4 passed|
|Playwright Chromium|3 passed in development and the same 3 passed on a clean production build|
|Static checks|Ruff lint and format, ESLint, Prettier and TypeScript passed|
|Build|npm ci and Next.js production build passed|
|Migrations|Upgrade, downgrade to base, upgrade and metadata consistency check passed|
|Live outage|Stopped the isolated PostgreSQL server, verified the dashboard kept FastAPI operational and showed a database error, restarted PostgreSQL and verified Retry recovered|

The development browser run initially stalled during hydration. The local host configuration was aligned, and the outage test now blocks database requests until the failure is visible, including repeated development requests. The successful run covers the real service responses, navigation, refresh, validation, theme persistence and mobile layout. Firefox, a formal accessibility audit and performance benchmarks remain unverified. npm reports a support warning for ESLint 9. Recheck Next.js plugin compatibility before a major lint upgrade.

### Boundary

The dashboard is public and contains no user data. No account or project tables exist yet. Disabled navigation marks future work. Upload, analysis, training, prediction, assistant, reporting, jobs and WebSockets are design only. Phase 3 is authentication, sessions and project isolation. It has not started.

## Phase 3 • Authentication and project ownership complete

Implemented account registration, sign-in and sign-out, display name editing, password change, local reset mail, active session listing and revocation. Private pages require a verified session. The original public dashboard keeps its service probes. The projects dashboard supports creation, cursor pagination, details, editing and confirmed deletion.

Revision 25432dfa88d0 adds users, sessions, password_reset_tokens and projects. Authentication middleware validates the JWT and write origins. Protected endpoints check active database sessions and session-bound CSRF proofs. Passwords use Argon2id. Database records contain digests of refresh and reset tokens. Project ownership comes exclusively from the verified session. Foreign project reads, edits, deletions and cursor requests return 404.

### Verification

- Pytest passed 13 tests with PostgreSQL. Coverage includes expired access and refresh credentials, single-use reset links, invalidated previous links, session revocation, login limits, CSRF, ownership and Phase 2 health behavior.
- Vitest passed 4 tests. All 6 Playwright Chromium tests passed in both development and production builds. Two isolated browser contexts created independent projects, tried each other's URLs and verified access denial. A development run initially timed out during form interactions. Submission now waits for client hydration.
- Alembic upgrade, downgrade to the Phase 2 revision and re-upgrade passed in an isolated database. Alembic detected no pending model changes. Next.js build, TypeScript, ESLint, Prettier and Ruff checks passed.
- [Local setup and verification commands](README.md) include environment settings, outbox usage and test isolation. The updated diagrams render and documentation links resolve.

### Scope and limitations

The email adapter writes local files only. Treat the outbox as sensitive. The rate limiter is process-local. Account email is immutable. Deletion is synchronous because there are no dataset or model artifacts yet. Browser verification covered Chromium. Phase 4 background jobs and progress tracking have not started.

## Phase 4 • Dataset management and ingestion complete

The project workspace now includes the Dataset Hub, upload, sample library, synthetic generator, details and preview pages. Use **Projects → your project → Open datasets**. The requested phase order supersedes the original roadmap. Durable jobs and WebSockets are still planned.

- Import CSV, XLSX, JSON, Parquet and SQLite, copy any of five offline scikit-learn samples, or generate seeded classification and regression data. Upload progress measures browser transfer. The parsing step displays a separate pending state.
- Migration 0b32040b6cae adds datasets, dataset_versions and dataset_columns. Versions store immutable originals for uploaded files and normalized Parquet for all sources. File paths contain server UUIDs, and every operation checks project ownership.
- Inspect inferred schema, null counts, history and settings. Search, filter, sort and paginate server-side. Rename, append a new upload, download a selected version or confirm permanent deletion.
- Follow [local setup](README.md) and [the Dataset Hub guide](docs/dataset-hub.md) for configuration, accepted input shapes, resource limits, API behavior and optional imports.

### Verification

- Pytest passed 25 tests against PostgreSQL, including source parsing, generation, timeout recovery, storage cleanup, access denial and regression coverage.
- Vitest passed 4 tests. All 8 Chromium tests passed against a production build. Both new dataset tests also passed in development. One earlier browser run filled the email field before navigation completed. The reset test now waits for the destination heading and passed two additional runs.
- Manual browser automation verified drag-and-drop with a multi-sheet workbook and a SQLite file containing a view. The selected rows appeared and the view was excluded. A 12,144,011-byte CSV round trip through the Next.js proxy preserved every byte.
- Migration upgrade, downgrade and re-upgrade passed on an isolated database. The development database is at head and metadata matches. Production build, TypeScript, ESLint, Prettier, Ruff, document links and Mermaid rendering passed.

### Limitations

Ingestion is synchronous with Linux subprocess limits. XLSX and SQLite discovery require a second transfer for the selected import. No external dataset was downloaded. The optional OpenML utility was checked offline with a test loader. Encoding detection is heuristic. No cleaning, training, background job or subsequent phase was implemented.

## Phase 5 • Automated profiling and quality analysis complete

Choose **Quality** in the Dataset Hub or **Data quality** in Details or Preview. Follow the [local setup and upgrade commands](README.md) and [profiling guide](docs/profiling.md). Migration dbe0c4fd0033 adds a unique, cascading dataset_profiles record per analyzed version. Existing imports can be analyzed directly.

- The dashboard shows a score, dimensions, memory, type counts, nulls, duplicate records, searchable statistics, distributions, IQR fences and ranked recommendations. Select a classification target for the imbalance check.
- Eleven checks include evidence, thresholds, eligible denominators, editable weights, points and N/A reasons. Possible identifiers and high cardinality are advisory by default. Rescoring uses stored statistics.
- Large inputs use a labeled deterministic sample for text type inference and correlations. All other counts and descriptive statistics use the full version. Neither uploaded nor normalized data changes.

### Verification

- Pytest passed 31 tests with PostgreSQL, covering all seven source paths including all five built-in samples, stored versions, exact file round trips, project and user isolation, CSRF, rollback on worker timeout, cascades, reference statistics, score reconciliation, missing values, extreme numbers and sampling.
- Vitest passed 6 tests. All 9 Playwright tests passed against the production build. The first attempt started before the server was listening. Two subsequent full runs passed. The quality workflow also passed in development, including a 10,010-row import, Plotly histogram, saved settings and mobile layout.
- Local worker checks completed for 19,531 × 256 correlated numeric values and 250,000 × 20 text values. These are individual checks on this host.
- Production build, TypeScript, ESLint, Prettier, Ruff, relative links, JSON examples and both Mermaid diagrams passed. Migration upgrade, downgrade and re-upgrade passed on a disposable database. Development is at head with no schema drift.

### Limits and decisions

Profiling starts on first view within the existing synchronous Linux worker limits. Only the latest assessment is stored per version. Missingness, type hints, correlation, class balance and unusual values require domain judgment. The score is a configurable review aid. Numeric summaries use binary64. Text labels in the report are shortened to 120 characters. The Phase 5 request moved durable jobs out of this phase. No automatic cleaning, training or later phase was implemented.

## Phase 6 • Preprocessing and feature engineering complete

Open **Dataset Hub → Preview → Preprocess** or follow the link on a quality report. See [local installation and execution](README.md) and the [workspace and API guide](docs/preprocessing.md). The locked backend adds imbalanced-learn and requires scikit-learn 1.9 or newer for custom target-encoding folds. Migration 809711dc096b stores version-bound recipe revisions.

- Automatic recommendations and manual steps support imputation, row and column removal, categorical and target encoders, scaling, outlier handling, mathematical and calendar features, selection, PCA and class balancing.
- The editor supports column search, parameters, enable/disable, ordering, draft undo/redo, before-and-after previews, and loading saved revisions across compatible project versions. Exploratory publication creates a new downloadable Parquet version. Uploaded and normalized parents stay unchanged.
- Predictive mode splits before recommending or fitting. It protects target and split keys, cross-fits target encodings and reserves resampling for training. Time splits keep equal timestamps together. Chronological pipelines reject backward fill and random target cross-fitting. The server rejects predictive use of known full-data derivatives.

### Verification

- Pytest passed 75 tests with PostgreSQL. Coverage includes each operation family, unseen labels and categories, group and time boundaries, training-only sampling and weighting, fractional fills on integer inputs, source immutability, CSRF, project isolation, history and cleanup.
- Vitest passed 8 tests. All 10 Chromium tests passed on the production build including the new mobile and desktop journey through recommendations, step editing, undo/redo, saving, history, cleaned download and predictive preview. Desktop and narrow-screen captures were also checked.
- Database upgrade, downgrade and re-upgrade passed on a disposable database. Development is at head with no schema drift. Production build, TypeScript, ESLint, Prettier, Ruff, link checks and both Mermaid diagrams passed.

### Limits and decisions

Preprocessing uses the existing bounded synchronous worker. KNN fits up to 10,000 rows. The preview displays eight rows per side. Draft history holds 50 edits. Saved configurations are refitted for each training fold. A class-weight step returns weights for the future training engine. Users must identify external preprocessing, future-derived fields and entity keys. Combined time/group splits and forecasting gaps remain future work. No Phase 7 training or later functionality was implemented.

## Phase 7 • Automated EDA and visualization complete

Open **Dataset Hub → Explore** or use **Explore** from the selected version’s preview. Follow the [setup commands](README.md) and [exploration guide](docs/exploration.md). Migration 8081e152a587 adds visualizations with a cascading version foreign key and an order index. SciPy is a direct dependency and Plotly's full distribution loads on demand.

- Automatic recommendations use column types, observed cardinality, missingness and available pairs. Highlights come from computed statistics. Tables include counts, frequencies, time ranges and numeric quantiles.
- The builder supports histogram, bar, line, scatter, box, violin, pie, correlation heatmap, pair, area, bubble and missing matrix views. Users can configure compatible axes, grouping, aggregation, time interval, filters, title and dimensions. Each chart has a table alternative and PNG export.
- Global filters recompute the dashboard, statistics and tests. Saved charts keep their own filters for the selected version. Users can reorder, customize and delete saved cards.
- Welch’s t, Pearson chi-square, one-way ANOVA, Shapiro–Wilk and D’Agostino–Pearson tests report usable counts, assumptions, limitations and applicable effect sizes. Correlation views support Pearson and Spearman, with paired sample counts.

### Verification

- Pytest passed 96 tests with PostgreSQL. Tests covered chart computation, quantiles, aggregates, typed filters, known test results, sparse or missing values, sampling, serialization, CSRF and cross-user, project and version access.
- Vitest passed 10 tests. All 11 Playwright tests passed on a production build. A separate Chromium check rendered every chart type and checked mobile width. The EDA journey verified a PNG download, dashboard order across reload, deletion, global filters and filtered testing. A first attempt matched both filter help text and the control. The test now selects the control specifically.
- A local 250,000 × 20 fixture returned about 32 KB of serialized automatic dashboard data in 3.2 seconds. The scatter and correlation views reported their respective 1,200 and 10,000 row samples. This was one local measurement.
- Migration upgrade, downgrade and re-upgrade passed on an isolated database. Development is at head with no drift. Production build, TypeScript, ESLint, Prettier, Ruff, Markdown links, JSON examples and both Mermaid diagrams passed.

### Limits and decisions

The synchronous worker retains its local CPU and memory limits. A version supports up to 12 saved cards and color grouping supports up to 12 levels. Chart sampling and aggregation caps are explained in the studio guide. Statistical tests are exploratory, with unadjusted p-values. Global filters are temporary. Permanent chart filters belong to the saved specification. The Phase 7 brief prioritized EDA. Training and later phases remain unimplemented.

## Phase 8 • AutoML Studio

Dataset Hub and dataset workspaces now link to an eight-section training form. A profile suggests the task. Users can override it, configure columns, preprocessing, models, metric, split, folds, seed and time budget, cancel a run and revisit results. The [AutoML guide](docs/automl.md) lists all supported algorithms and evaluation rules. [Local setup](README.md) covers installation and execution.

Migration 78fefa3f8887 adds experiments, training_jobs, trained_models and model_metrics. A bounded child process fits selected candidates and applicable baselines. Training-only pipelines and split positions are saved with the models. Only the validation winner is scored on the test partition. The API checks version ownership, streams job changes over authenticated WebSockets and provides HTTP snapshots.

### Verification

- 104 Pytest tests passed, including every candidate family, split boundaries, missing values first encountered after fitting, incompatible weighted candidates, cancellation, access isolation, progress and persistence. Statsmodels emitted three NumPy deprecation warnings during ARIMA testing.
- 10 Vitest and 12 production Chromium Playwright tests passed. The AutoML journey passed again after the backend restart. It checks problem suggestion, receipt of a WebSocket frame, final scoring and results after refresh. A separate local reload of the winning Iris artifact reproduced its recorded accuracy of 1.0 on the same 31 held-out rows. This is one sample run.
- Production build, TypeScript, ESLint, Prettier, Ruff lint and formatting passed. The isolated PostgreSQL migration round trip passed. The development database is at head with no Alembic drift.

### Limits and decisions

Use one local API process with one training slot. Interrupted jobs do not resume. Models use fixed hyperparameters. Univariate forecasting assumes regular spacing. DBSCAN and agglomerative clustering use a nearest-neighbor assignment proxy for unseen rows. Test isolation is per run. Reusing a test set to choose between runs can bias results. The updated roadmap places neural training after Phase 8. No subsequent phase was implemented.

### Phase 8 follow-up • Baseline correctness

Majority and mean references now fit the original training-fold targets independently of candidate preprocessing. Class weighting, SMOTE, oversampling and undersampling can no longer change the reference class. A holdout perturbation test verifies identical validation scores and winner selection after changing only the final labels. The test reloads each winning artifact and reproduces the recorded test score.

The focused rerun passed 13 backend tests, 10 Vitest tests and the Chromium AutoML journey with WebSocket progress and persistence after refresh. Ruff and Alembic checks passed. ARIMA produced three upstream deprecation warnings.

## Phase 9 • Model evaluation, comparison and optimization

Open **AutoML Studio → Evaluate & optimize** on a completed Phase 8 run. See [installation and execution](README.md) and the [evaluation guide](docs/evaluation.md). Migration 446800303bc0 stores reports, trial history and final model selections. The evaluation worker verifies dataset content and replays source folds. It fits fresh pipelines within training folds and saves separate development fits. It never evaluates search candidates on final test rows.

- Classification, regression, clustering and forecast diagnostics include metric direction, applicability checks, confusion matrices, ROC and precision-recall curves, residuals, actual and predicted values, cluster sizes and chronological forecasts.
- GridSearchCV, RandomizedSearchCV and seeded Optuna searches share the same fold membership per run. Trial and time limits, fold-local early stopping where supported, progress, cancellation and independent failure handling reuse the local job supervisor.
- The leaderboard ranks by validation score and displays parameters, fit and total times, prediction latency, artifact size and status. Users can compare two candidates, review learning and validation curves, inspect fit warnings and save a selection.

### Verification

- Pytest passed 119 tests, including holdout isolation, all three search methods, cross-user protection, and selection persistence. Statsmodels emitted three upstream NumPy deprecation warnings for ARIMA.
- Vitest passed 12 tests. All 12 production Playwright tests passed. The AutoML journey passed again after the final build and verified tuning, chart rendering, metric direction, selection across reload and mobile width. An initial Vitest import failure was resolved by separating the job schema from React components.
- A separate two-trial grid search smoke check succeeded for all 32 task and algorithm combinations excluding automatic baselines. On the local Iris browser run, tuning raised mean decision tree validation accuracy from 91.62% to 93.31%. Logistic regression ranked first by accuracy at 95.00%. These numbers describe one run only.
- Next.js production build, TypeScript, ESLint, Prettier, Ruff, migration upgrade, isolated downgrade and re-upgrade, and Alembic metadata check passed.

### Decisions and limits

The search varies one predefined parameter per algorithm. The trial count is a cap. The leaderboard aggregates folds and the plots use the last validation fold. AUC and log loss require suitable model outputs. Zero actuals invalidate MAPE. Fit warnings are heuristics. Shared validation folds can make tuned scores optimistic. Selection records a development fit and leaves Phase 8's test result unchanged. Later phases, including deep learning, remain unimplemented.

## Phase 10 • No-code Deep Learning Studio

Open **Deep Learning** in a dataset workspace or select **Deep Learning Studio** from AutoML. See the [setup commands](README.md) and [network guide](docs/deep-learning.md). Migration 9a58b8c80920 adds the epoch trace. Dependencies include PyTorch from its CPU wheel index.

- The visual layer editor supports feedforward ANNs, multilayer perceptrons and stacked univariate LSTMs. It exposes activation, width, dropout, batch normalization, output, loss, optimizer, schedule, learning rate, weight decay, epoch count, batch size, patience, seed and validation settings.
- Training reuses the bounded worker and version-scoped access checks. Phase 6 pipelines fit within training subsets. LSTMs use chronological windows and recursive validation. Training and validation curves, classification accuracy, learning rate, progress and early stopping status are available during the run.
- Best development weights, fitted preprocessing, architecture and split metadata are saved automatically. Phase 9 compares same-run validation scores against baselines and optional classical models. The final test partition remains unused. Model selection verifies the checkpoint and preprocessing files.

### Verification

- Pytest passed 129 tests including all task families, optimizer and scheduler coverage, checkpoint parity, inner validation isolation, a reverse-ordered LSTM worker run and missing artifact handling. Statsmodels emitted three existing NumPy deprecation warnings during ARIMA tests.
- Vitest passed 14 tests. All 13 production Chromium journeys passed across two runs. The first 12 passed together. I interrupted the last test while it waited for an exact label match on a dropdown, corrected the locator and reran it successfully. It covers layer editing and ordering, cancellation, epoch charts, leaderboard selection, reload and mobile width.
- A separate readback of the browser-trained Iris MLP loaded 619 parameters from the best checkpoint at epoch 4, transformed five development rows with the saved pipeline and returned finite three-class probabilities summing to one per row.
- Production build, TypeScript, ESLint, Prettier, Ruff, Alembic metadata check, isolated migration upgrade/downgrade/upgrade, documentation links and JSON examples passed.

### Limits and decisions

The installed build and verification used CPU. CUDA execution was unavailable. Epoch charts retain the latest fit and completed runs preserve the development trace with outer fold summaries. The LSTM supports one series with evenly spaced observations. Interrupted training does not resume. Neural comparisons use identical outer folds within the current run. Automated neural tuning and inference endpoints are outside Phase 10. No subsequent phase has been implemented.

## Phase 11 • Prediction Playground and Explainable AI

- The dataset sidebar and evaluation selection now lead to version-specific model selection, schema-driven single prediction, CSV batches, class probabilities, saved history, CSV exports and model ZIPs. See [setup](README.md) and the [playground guide](docs/predictions.md).
- The inference worker verifies application-registered SHA-256 digests before deserializing fitted tabular pipelines and CPU neural checkpoints. Project, version and model scope also applies to history and downloads. Migration 681d440ba2fa adds prediction history and artifact checksums.
- Exact and permutation SHAP operate on original fields. Interactive global, summary, waterfall and dependence charts accompany scikit-learn permutation importance and partial dependence. The simulator compares two records against one reference and shows changed inputs, score differences and contribution changes.

### Verification

- Pytest passed 138 tests, including classical candidate reloads, ANN and LSTM inference, CSV validation, attribution sums, saved history, cross-owner isolation and artifact tampering. Statsmodels emitted three existing NumPy deprecation warnings during ARIMA tests.
- Vitest passed 16 tests. All 13 production Chromium journeys passed. The expanded AutoML journey also passed separately with model ZIP download, explicit class and feature selection, six explanation charts, what-if changes, batch prediction and history export.
- The production Next.js build, TypeScript, ESLint, Prettier, Ruff lint and formatting, locked backend dependency check and Alembic schema check passed. A separate PostgreSQL database passed upgrade, downgrade by one revision and re-upgrade. The local frontend proxy returned healthy PostgreSQL status.

### Limits and decisions

Models trained before checksum registration require retraining. CSV batches are limited to 1 MiB and 1,000 records. History lists 50 recent runs and retains private inputs and outputs until cascade deletion. Explanations use bounded development samples. Forecasts compare horizons from the saved development endpoint. Forecasts, models wider than 24 fields and incompatible explainers use a labeled ordered replacement fallback. Permutation scoring requires supervised tabular data with at most 32 fields. Importance describes model behavior and cannot establish causation. Phase 12 has not started.

## Phase 12 • Natural language SQL analytics

- Added a [SQL Playground](docs/sql-playground.md) per dataset version. It includes schema search, field insertion, English questions, editable SQL, validation, version-scoped bookmarks, history, chart suggestions, computed explanations and CSV exports.
- Added configurable Ollama generation with one bounded correction and an offline English grammar. Every provider and manual query passes the same SQLGlot allowlist and restricted DuckDB process. The worker verifies the authorized version, reconstructs approved SELECT expressions and enforces execution, memory and output bounds.
- Migration 39fe1242149d adds query_runs and saved_queries with cascading version ownership. [Setup and run commands](README.md#phase-12--sql-playground) cover existing installations.

### Verification

- Pytest passed 165 tests. All 28 focused SQL and prediction tests passed again after the final changes. Statsmodels emitted three existing deprecation warnings during ARIMA tests. Coverage includes all five example questions, forbidden SQL, result limits, timeout handling, provider correction, data integrity, CSV and cross-project and cross-user checks.
- Vitest passed 19 tests and all 14 production Chromium journeys passed. A separate SQL browser run also verified a CSV upload, English ranking, generated SQL, validation, saved queries, blocked metadata access, manual SQL, history, chart, CSV download and mobile width.
- The production Next.js build, TypeScript, ESLint, Prettier, Ruff lint and formatting, dependency lock check and Alembic schema check passed. A separate PostgreSQL database passed upgrade, rollback by one revision and re-upgrade. The local frontend reached PostgreSQL through the API.

### Limits and decisions

Offline templates are the default. Ollama transport and correction tests used controlled responses. A live Ollama service and model were unavailable here. The configured server receives questions and column metadata. Generated SQL can misunderstand intent, so review grouping and measures. The playground supports one dataset version per query, up to 1,000 returned rows and 1 MB of serialized row values. Query snapshots remain until version deletion. The retrieval assistant and later phases have not been implemented.

## Phase 13 • Intelligent data science assistant

- Added a dataset-version chat workspace with multi-turn follow-ups, suggested questions, streaming progress and verified content, expandable references, safe Markdown rendering, searchable and sortable tables, Plotly charts, downloadable project briefs and conversation management. See the [assistant guide](docs/ai-architecture.md) and [installation commands](README.md).
- LangChain Core documents and prompts, local Sentence Transformers embeddings and isolated ChromaDB collections support retrieval. Each turn rebuilds the index from current project metadata and version-specific analyses. Guided offline and loopback Ollama modes share a validated tool registry. The model selects operations and supporting evidence. Numerical claims come from analytical services.
- Implemented all twelve requested tools. SQL uses the existing compiler and restricted worker. Data edits are unavailable. Training requires a separate explicit confirmation of the latest proposed plan. Migration 0660d82774fc adds conversations, messages and ai_tool_runs.

### Verification

- The full Pytest suite passed 173 tests with three existing Statsmodels deprecation warnings. The expanded assistant integration test passed after correcting offline recognition of the phrase “last SQL query result”. It verifies refreshed evidence, distinct versions, user and project boundaries, history, SQL rejection, real training, replay protection and deletion.
- Vitest passed 21 tests. All 15 production Chromium journeys passed. The assistant journey also passed separately and verified a monthly chart, source and SQL inspection, table filtering, follow-up statistics, rename, reload, mobile width and deletion.
- The production build, ESLint, TypeScript, Prettier, Ruff lint and formatting, dependency lock check and Alembic schema check passed. A separate PostgreSQL database passed upgrade, rollback by one revision and re-upgrade. The local web service reached PostgreSQL through the API.

### Limits and decisions

The default local mode uses guided questions and lexical Sentence Transformers embeddings. Live Ollama and pretrained semantic weights were unavailable here. Ollama planning, synthesis, local-only configuration and citation checks were tested using controlled HTTP responses. The server streams verified answer fragments after tool execution. No unverified model tokens go to the browser. Project briefs include the project description and dataset count, with analytical details restricted to the selected version. Model comparisons use the latest completed run. Prediction explanations use the most recent saved inspection. The full report designer and later phases remain unimplemented.

## Phase 14 • Automated reports and JavaScript migration

- Converted all frontend pages, components, utilities, tests and tool configurations to JavaScript, JSX and ES modules. Removed the TypeScript declaration, compiler configuration, direct dependencies and typecheck script. No tracked TypeScript files remain. ESLint checks undefined names and unused variables. API boundaries retain Zod validation.
- The project [report builder](docs/reports.md) offers four templates, 26 selectable sections, version and model selection, an editable summary with AI attribution, live progress, Plotly previews and saved history. Model comparisons use validation results from the same job. Missing evidence is skipped.
- PDF, offline HTML, Excel, CSV tables and Jupyter notebooks render from saved snapshots. Migration ea459ad23ff7 adds reports and report_sources. Deleting a source dataset removes linked reports. See [installation and execution](README.md).

### Verification

- All 174 Pytest tests passed with three existing Statsmodels deprecation warnings. Coverage includes cross-project and cross-user isolation, tuned and neural runs, SHAP, snapshot stability and all five formats.
- Clean npm installation, production build, ESLint, Prettier and 21 Vitest tests passed. All 16 production Chromium tests passed, including preview, PDF download, mobile history and deletion. The development proxy returned PostgreSQL health OK.
- Ruff lint and formatting, uv lock, Alembic metadata and isolated upgrade, downgrade and re-upgrade passed. Checked documentation links and JSON samples. A two-version export verified applied cleaning steps, SQL findings and page numbering. The two export and tuning integration checks passed again after PDF pagination adjustments.

### Limits

Preview supports up to five versions, twenty models and 3 MB of serialized evidence. Reports use bounded chart series and prediction samples. Notebook cells reproduce captured tables without retraining. The summary editor relies on the author to flag supplied AI interpretations. No external model is called during reporting.

## Phase 15 • Integration, validation and finalization

- Verified the [sixteen-stage journey](docs/user-guide.md) in one project with real PostgreSQL, Parquet, WebSocket training, model artifacts, offline questions, explanations and PDF export. Added reference dataset, first-turn assistant, pagination and browser loading and focus tests.
- Batched training-history model reads, deferred trial payloads, removed the unsorted preview sort, capped browser training history, refreshed report catalogs on mount, deferred report plots near the viewport and coalesced chart resizing.
- Kept frontend code in JavaScript and JSX. Added no-emit JavaScript checking, JSDoc contracts and optional prop defaults. Updated the [installation guide](docs/installation.md), API contract, system diagram, ER diagram and [test guide](docs/testing.md).
- Full backend run produced 181 passes and a first-turn test fixture failure. Fixed the prior-state fixture and reran the failed test, all unit tests and assistant integration. All 182 distinct backend cases have passing results across runs. Three existing Statsmodels warnings remain. Vitest passed 21 tests and Chromium passed 17 journeys. Production build, type checking, lint, formatting, locks, schema validation and diagram rendering passed.
- See the [feature checklist](docs/release-checklist.md) for limitations, unverified integrations and follow-up work. Start services with the [README commands](README.md).
