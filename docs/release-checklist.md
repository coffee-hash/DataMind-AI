# Phase 15 feature checklist

## Verified

|Area|Evidence and scope|
|---|---|
|Accounts and projects|Registration, sessions, resets, project ownership and cross-user denial in PostgreSQL integration tests and Chromium|
|Data preparation|File ingestion, sample data, generation, versioning, read-only preview, quality scoring, exploratory cleanup, predictive recipes and EDA|
|Machine learning|Classification, regression, clustering and forecasting workers. Baseline comparisons where applicable, validation ranking, tuning, progress and cancellation. Tests compare fold membership, scores and artifact reload behavior.|
|Deep learning|CPU ANN, MLP and recurrent network checks, checkpoints, training traces and same-run comparison|
|Prediction|Single and bulk inference, stored preprocessing, explanation, simulation and exports for tested model families|
|SQL and assistant|Guided offline questions, scoped retrieval, validated tools and SQL, evidence references, missing context and explicit training confirmation|
|Reports|Version and model selection, history, preview, charts, PDF, HTML, XLSX, CSV and notebook export checks|
|Integration|One authenticated project through all sixteen API workflow stages and a separate set of production browser journeys|

## Validation results

- The full backend run had 181 passes and one new test fixture failure. The fixture passed None as prior conversation state while the route supplies an empty mapping. The corrected test passed individually. The rerun of every unit test plus the assistant integration test passed all 152 tests. Across these runs all 182 backend cases passed. Three existing Statsmodels deprecation warnings remain.
- All 21 Vitest tests and 17 Chromium tests passed. Next.js production build, ESLint, Prettier and JavaScript type checks passed. A separate clean npm installation passed type checking.
- Ruff checks, uv dependency lock, Alembic schema check and migration round trip passed. Both Mermaid diagrams rendered in Chromium. The [testing guide](testing.md) records the local measurements.

## Partial coverage and limitations

- Guided offline language support covers specific question patterns. Ollama contract tests use controlled responses. Live Ollama, pretrained optional embeddings and GPU execution were not validated.
- Browser validation covers Chromium, selected mobile sizes and keyboard interactions. Full accessibility conformance, screen readers, other browsers and sustained concurrent load remain unverified.
- One API process supervises one training job at a time. Training history returns the latest 30 runs. Dataset and report catalogs can grow. Upload, decoding, query, sample and report limits apply.
- A classical run evaluates its validation winner on the holdout. Further tuning ranks on validation. Repeated experimentation can bias conclusions if an analyst uses earlier test scores to guide choices.
- Explanations are associations. Sampling and fallback methods limit interpretation. Report notebooks replay captured tables without retraining. See [report limits](reports.md).

## Missing capabilities and recommended improvements

1. Durable queues, restart-resumable jobs and automated recovery across PostgreSQL and files are absent. Prioritize a coordinated backup and restore drill, followed by interruption recovery tests.
2. Add pagination for large project catalogs and measure memory and response times with multiple concurrent clients before expanding local workloads.
3. Add optional live provider and GPU test profiles, screen-reader checks and cross-browser coverage. Expand the JavaScript contracts for currently inferred inputs.
4. Add a separate final evaluation protocol for repeated tuning studies. Preserve an independent external test dataset until selection is complete.

The local application targets one analyst per account. Shared workspaces, production email delivery and distributed infrastructure remain outside the current scope.
