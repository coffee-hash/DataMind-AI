# Validation and performance

Use the [installation guide](installation.md). Run commands from the repository root unless a directory is shown. Use a disposable local PostgreSQL database and separate writable storage. Keep the default offline providers for reproducible tests. Integration tests create temporary schemas and require CREATE permission. Browser tests write real accounts, projects, files and local reset links.

## Backend

```sh
cd backend
uv sync --locked
uv lock --check
uv run alembic upgrade head
uv run alembic check
uv run ruff check
uv run ruff format --check
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run pytest -q
```

On an empty disposable database only, check reversibility with `uv run alembic downgrade -1`, then upgrade to head and run alembic check again. Downgrading the report migration drops report history.

|Evidence|Coverage|
|---|---|
|tests/integration/test_app.py, test_identity.py|Database probe, CORS, sanitized errors, authentication, reset, expiry, revocation and ownership|
|tests/integration/test_datasets.py|Real uploads, versions, authorization, job progress, cancellation, artifacts, chat, SQL, history and exports|
|test_project_journey in that file|All sixteen workflow stages on a single project. Checks the source version, cleaned EDA, fold-local recipe, tuned tree, neural model, predictions, evidence and PDF. Counts model queries for three runs.|
|tests/unit/test_scenarios.py|Repeated seeded fits with Iris, Wine, Diabetes, synthetic customer clusters and shuffled sales timestamps. Checks disjoint folds, chronological boundaries, finite scores and winning metric direction. Also checks filtered pagination across Parquet row groups.|
|test_ml.py, test_preprocessing.py, test_evaluation.py, test_neural.py, test_inference.py|Duplicate and group separation, training-only transformations and resampling, baselines, cross-validation, tuning, checkpoint and pipeline reload, inference and explanation contracts|
|test_assistant.py, test_analytics.py|Retrieval scope and relevance, missing evidence, tool argument validation, prompt handling, grounding, SQL restrictions and computed values|

The integration fixture uploads 120 observations including six missing feature cells and an imbalanced 90/30 label split. Tests compare computed results and invariants. No fixed accuracy target is assumed.

## JavaScript and browser

```sh
cd frontend
npm ci
npm run typecheck
npm run lint
npm run format:check
npm test
npm run build
npx playwright install chromium
npm run start
```

Run one API process against the disposable database and storage. In a second frontend terminal run `npm run e2e -- --workers=2`. For a custom storage root set TEST_OUTBOX to its absolute outbox directory. For system Chromium set CHROMIUM_PATH to the binary instead of installing another copy. For port 3001, start with `npm run start -- -p 3001`, include http://localhost:3001 in CORS_ORIGINS and set E2E_BASE_URL accordingly. Set API_ORIGIN before building if the API uses a different port.

The browser suite uses separate accounts and journeys. Tests cover live service checks, loading announcements, keyboard dialog focus, form validation, theme persistence, mobile width, error recovery, data management and the analytical studios. Type checking uses checkJs with JSDoc and no emit. It covers source, tests and module configurations. It does not enforce strict typing of every inferred value.

## Local measurements

- Against a running loopback API with one imported Wine dataset, warm each endpoint once and make 100 sequential authenticated GET requests per endpoint. The nearest-rank p95 was 62.4 ms for the project dataset listing and 47.5 ms for the report catalog. The report catalog had no saved reports.
- For a Parquet file of 100,000 rows and 12 Gaussian numeric columns from NumPy default_rng(42), request 25 unsorted rows at offset 50,000. After checking equality, alternate the previous and new preview implementations for 12 calls each. Median elapsed times were 642.4 ms and 41.8 ms. This includes connection creation and row conversion. Sorted pages continue to use a source-order tie breaker.
- The training-history integration test checks that reading three runs makes one query against trained_models. Job metadata and recipes have separate queries. Previously each run required individual job and model queries.

These are local observations under concurrent test activity. They do not characterize peak memory, concurrent users or larger catalogs. See the [release checklist](release-checklist.md) for the results and gaps.
