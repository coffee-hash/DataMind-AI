# Interface map

The public home at / explains the workflow and opens /dashboard. The shell has an expandable desktop rail and a focus-trapped mobile drawer, breadcrumb header, light/dark control and accessible status labels. The dashboard stays public and shows service information. Private pages wait for a verified session and redirect guests to sign-in. Label future navigation clearly and do not fabricate activity.

|Route|Purpose and primary action|
|---|---|
|/register, /sign-in|Account creation and access|
|/forgot-password, /reset-password|Request and redeem a single-use link|
|/profile, /account|Change display name, change password and revoke other sessions|
|/projects/new, /projects/[projectId]|Create, inspect, edit or confirm project deletion|
|/dashboard, /projects|Service status, then owned projects and creation|
|/projects/[projectId]/overview (planned)|Active version, recent jobs and next action|
|…/datasets|Dataset Hub with project-scoped search and three import paths|
|…/datasets/upload|Drop or browse a file, select a sheet or table, choose a new dataset or an existing destination and monitor upload progress|
|…/datasets/library|Copy a local scikit-learn sample|
|…/datasets/generate|Configure classification or regression and data quality settings|
|…/datasets/[datasetId]|Inspect schema and history, download, rename, append or delete|
|…/datasets/[datasetId]/preview|Paginated rows, typed sorting, search, filters, downloads and version selection|
|…/datasets/[datasetId]/quality|Choose a version and optional classification target. Review the score, ranked recommendations, distributions, missingness and potential outliers. Search statistics and adjust check weights.|
|…/datasets/[datasetId]/clean|Exploratory and predictive modes, recommendations, step and column editor, undo and redo, before/after comparison, saved project history and downloadable exploratory versions|
|…/datasets/[datasetId]/explore|Switch datasets and versions. Explore automatic highlights, the chart builder, a saved dashboard, descriptive statistics and hypothesis tests. Global filters apply across views. See the [studio guide](exploration.md).|
|…/datasets/[datasetId]/train|Task, features, split, metric, budget, progress and comparison|
|…/datasets/[datasetId]/deep|Build a dense or recurrent network, edit and reorder layers, configure training, monitor epoch plots and open the validation leaderboard.|
|…/datasets/[datasetId]/evaluate|Choose a version and training run, evaluate or tune candidates, rank validation metrics, compare two models, inspect diagnostics and select a final model. See the [evaluation guide](evaluation.md).|
|…/models/[modelId]/predict, …/explain|Schema-driven form, batch output and attributions|
|…/assistant|Version-pinned thread with expandable sources|
|…/reports|Section picker, preview and download|
|…/jobs, …/settings|Cancel/retry, rename and confirmed deletion|

Use URL state for selection and shareable filters. Include account, project and version in TanStack Query keys. Clear on logout and invalidate after mutations. Zustand holds interface preferences only. Use React Hook Form and Zod for field feedback alongside backend validation. Centralize API errors and request IDs.

Use common spacing, type scale, borders and semantic color variables. Keep keyboard focus visible, name icon buttons, support reduced motion and restore focus on modal dismissal. Provide skeletons while fetching, actionable blank states, inline retry with a reference ID and live regions for notifications. Never communicate status by color alone. Restrict horizontal scrolling to data tables. Keep destructive actions separate with explicit confirmation.

## Phase 11 • Predictions

The dataset route `/projects/[projectId]/datasets/[datasetId]/predict` accepts version and model query parameters. The sidebar and evaluation leaderboard link here. The [playground](predictions.md) provides generated single-record forms, CSV upload, explanation charts, side-by-side simulation and per-model history. Switching models resets inputs and results. Loading, incompatible artifacts, unavailable metrics and empty catalogs have explicit states.

## Phase 12 • SQL Playground

Open `/projects/[projectId]/datasets/[datasetId]/sql?version=…` from the dataset navigation or preview. The [SQL workspace](sql-playground.md) shows schema search, field insertion, saved statements and history alongside question input, provider status and an editable query. The result pane shows the executed statement, computed summary, paginated table, CSV download and applicable charts. Changing versions clears editor and result state.

## Phase 13 • AI assistant

The dataset route `/projects/[projectId]/datasets/[datasetId]/assistant?version=…` offers a thread list and chat panel. The provider and embedding mode remain visible. Threads support rename, deletion with confirmation and paginated earlier messages. Responses include expandable evidence and validated SQL, restricted Markdown, interactive tables, inline plots and optional training review. Changing versions remounts the session and scopes all query keys. The [assistant guide](ai-architecture.md) describes supported questions and evidence limits.

## Phase 14 • Project reports

The project sidebar and details page link to `/projects/[projectId]/reports`. Choose a template, edit the summary, select specific versions and optional models, then choose sections. Streamed progress leads to a preview with a linked contents list, tables and Plotly charts. Saving enables exports and adds a history entry. A confirmation dialog protects deletion. See [report behavior](reports.md).
