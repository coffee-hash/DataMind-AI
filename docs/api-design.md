# API contract

All HTTP routes are relative to /api/v1. Use JSON, UUID strings, UTC ISO 8601 timestamps and snake_case. Phase 9 includes health, identity, sessions, projects, datasets, version profiles, preprocessing, exploration, AutoML and evaluation. Generic job contracts are planned. Field lists below describe JSON objects. Return 200 unless indicated, 201 for creation, 204 for deletion or logout. Project lists return {items, next_cursor} ordered by (created_at,id) descending. Accept opaque cursor and limit 1–100, default 25. Reject unknown fields, invalid enums and nonfinite numbers.

|Method and path|Input|Success body|
|---|---|---|
|GET /health|none|{"status":"ok","service":"datamind-api"}|
|GET /health/db|none|{"status":"ok","database":"postgresql"} after SELECT 1|
|POST /auth/register|email, password (12–128 chars), optional name|201 Profile|
|POST /auth/login|email, password|user (Profile), csrf_token, expires_at and session cookies|
|POST /auth/refresh|refresh cookie and CSRF header|rotated cookies, csrf_token, expires_at|
|POST /auth/logout|session and CSRF header|204|
|GET /auth/me|session|Profile plus csrf_token|
|PATCH /auth/me|name (1–80 trimmed chars)|Profile|
|POST /auth/change-password|current_password, new_password|204 and all sessions revoked|
|POST /auth/forgot-password|email|202 {message} regardless of account presence|
|POST /auth/reset-password|token, new_password|204 and all sessions revoked|
|GET /auth/sessions|session|{items: [{id, device, current, created_at, expires_at}]} for active sessions|
|DELETE /auth/sessions/{id}|session|204 and session revoked|
|GET /projects|list parameters|list of Project|
|POST /projects|name (trimmed 1–100), optional description (≤1000)|201 Project {id,name,description,created_at,updated_at}|

Profile contains id, email, name and created_at. Email is normalized and immutable. For every write include an Origin matching CORS_ORIGINS, even from a CLI. Use the HttpOnly dm_access cookie for private endpoints. The rotation endpoint uses dm_refresh instead. Copy dm_csrf into X-CSRF-Token for authenticated writes, including refresh. Login, registration and reset flows require a trusted Origin and no session. An expired access cookie permits one refresh and one retry. The browser client serializes renewal. A project list cursor is the last visible project UUID. Foreign IDs including cursors and session IDs yield 404. No request accepts an owner field.

Below, P means /projects/{project_id}. Require the session cookie and X-CSRF-Token on authenticated writes. Validate Origin on all browser writes. Resolve scope before resource validation. Job means 202 with {id,kind,state,stage,progress,seq} and Location pointing to P/jobs/{id}. GET job also includes error_code and result, nullable until terminal. Result contains resource_type and id. Long operations return Job.

|Method and path|Input|Success body|
|---|---|---|
|GET, PATCH, DELETE P|none, one or both of name and description, none respectively|Project, Project, 204 including all dataset artifacts|
|GET P/datasets|none|project, limit_mb, samples keyed by ID, items of {id,name,latest}|
|POST P/datasets/upload|raw binary, percent-encoded X-File-Name header, optional query name, dataset_id, selection|{choices} for sheet or table discovery, otherwise Saved|
|POST P/datasets/sample|sample ID in sample, optional name|Saved|
|POST P/datasets/generate|name, task, rows, features, classes, missing, duplicates, outliers, imbalance, noise, seed|Saved|
|GET P/datasets/{id}|optional version UUID|id, name, versions newest first, selected, columns with name, dtype and null_count|
|PATCH P/datasets/{id}|name|name|
|DELETE P/datasets/{id}|none|204 including all versions|
|GET P/datasets/{id}/versions/{vid}/rows|offset, limit, sort, descending, search, column, op, value|{total,rows} with ordered string or null cells|
|GET P/datasets/{id}/versions/{vid}/download|format original or parquet (default)|binary attachment|
|GET P/datasets/{id}/versions/{vid}/profile|none|Saved quality report or null|
|POST P/datasets/{id}/versions/{vid}/profile|{} or optional target and weights|version_id, digest, created_at, report. See [profiling contract](profiling.md)|
|GET P/datasets/recipes/history|offset|items, more|
|POST P/datasets/{id}/versions/{vid}/preprocessing/inspect|config with optional action=suggest query|comparison or recommendations|
|POST P/datasets/{id}/versions/{vid}/preprocessing/save|name, config|recipe, comparison|
|POST P/datasets/{id}/versions/{vid}/preprocessing/apply/{recipe_id}|none|Saved cleaned version|
|POST P/datasets/{id}/versions/{vid}/explore|filters|rows, stats, insights, automatic, saved|
|POST P/datasets/{id}/versions/{vid}/explore/preview|chart, filters|rendered series, config, row count and notes|
|POST P/datasets/{id}/versions/{vid}/explore/test|method, x, optional y, filters|statistic, p, n, exclusions, groups, effect and caveats|
|POST P/datasets/{id}/versions/{vid}/explore/charts|chart specification|201 id|
|PATCH P/datasets/{id}/versions/{vid}/explore/order|ids|ids|
|DELETE P/datasets/{id}/versions/{vid}/explore/charts/{chart_id}|none|204|
|POST P/analyses|version_id, kind, columns, options|Job|
|POST P/runs|training request below|Job|
|POST P/runs/{id}/finalize|candidate_id|Job producing model|
|POST P/models/{id}/predictions|one of row object or version_id|Job|
|POST P/models/{id}/explanations|prediction_id and row_index for local, or scope global|Job|
|GET P/{collection} and P/{collection}/{id}|list parameters or none|list or single public resource|
|GET P/{collection}/{id}/download|predictions only|CSV or HTML attachment|
|POST P/jobs/{id}/cancel|none|202 current Job|
|POST P/jobs/{id}/retry|none|new Job|

Planned read collections are jobs, analyses, runs, models, predictions and explanations. Return dictionary fields from the schema excluding storage keys, lease, internal input, collection names and secrets. Add bounded inline prediction values, explanation summaries or report preview as appropriate. For future asynchronous purge only, allow the initiating owner to read progress during deletion. A 404 after deletion requires a project list refresh.

Dataset endpoints return synchronously. Saved is {id, version_id, number}. To append, supply dataset_id from the same project. For Excel or SQLite, first omit selection, then repeat the upload with the exact selected name. A version includes id, number, created_at, source, filename, options, row_count, column_count, original_bytes, parquet_bytes and sha256. Generated and library versions have no original file. Row queries accept a zero-based offset and column indices for sort and column. Limit defaults to 25 and cannot exceed 100. Use op contains, equals, gt, lt or missing. See [limits and source conventions](dataset-hub.md). See [preprocessing](preprocessing.md) for the recipe vocabulary and request examples. See [exploration](exploration.md) for chart specifications and statistical conventions. Asynchronous analysis, model and job contracts below the dataset routes are planned.

Example training body with illustrative user-selected fields:

```json
{"version_id":"d0a5b74f-9344-431d-a347-31aa11efef10","target":"amount","features":["duration"],"task":"regression","engine":"ml","candidates":["ridge"],"split":{"strategy":"random","test_fraction":0.2,"seed":42},"metric":"mae","max_trials":5}
```

GET /health/db returns 503 on connection or query failure. Error envelope for all routes:

```json
{"error":{"code":"database_unavailable","message":"Database unavailable","request_id":"c180bd7c-daae-4633-8337-56cc04cbcd43"}}
```

Use 400 malformed input, 401 expired session, 403 CSRF, 404 absent or foreign, 409 conflict, 413 size, 415 type, 422 validation, 429 rate limit, 500 unexpected and 503 dependency unavailable. Include X-Request-ID. Never echo rejected values. Do not automatically retry POST.

Future WebSocket /api/v1/projects/{project_id}/jobs/{id}/events uses same-origin cookie authentication. Reject invalid scope, send current Job on connect then full snapshots with increasing seq. Ignore stale seq, reconnect with capped backoff and use GET fallback. Close on terminal state or revoked access.

## Phase 8 • AutoML

Base path `/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/training` requires an active owner session. POST requests require CSRF proof. Paths below are relative to this base.

|Method|Path|Response|
|---|---|---|
|GET|base|{algorithms, metrics, recipes, jobs} with task-specific choices and latest 30 job snapshots|
|POST|base|202 job snapshot, 422 invalid configuration or 429 trainer busy|
|GET|/{job_id}|Job snapshot|
|POST|/{job_id}/cancel|Current snapshot, cancelling if still active|
|WebSocket|/{job_id}/events|Initial and changed snapshots until terminal state. Requires allowed Origin and valid session cookie. Closed connections can fall back to HTTP.|

POST body template, substituting actual column names from version metadata

```json
{
  "task": "binary",
  "target": "<label>",
  "features": ["<input>"],
  "time": null,
  "recipe_id": null,
  "algorithms": ["KNN", "Random forest"],
  "metric": "accuracy",
  "test_percent": 20,
  "folds": 3,
  "seed": 42,
  "seconds": 120,
  "clusters": 3
}
```

Task keys are binary, multiclass, regression, clustering and forecast. Clustering has a null target. Forecast requires a time column, empty features and no recipe. Use exact catalog strings. A snapshot contains id, created, state, progress (0–100), stage, duration (seconds), config and results. States are queued, running, cancelling, cancelled, timed_out, failed and completed. Each result has id, algorithm, duration, nullable error and optional validation and test scores. See [evaluation semantics](automl.md).

## Phase 9 • Evaluation

Use the same version-scoped training base path, owner session, POST CSRF proof and job stream as Phase 8. A completed training job can be evaluated multiple times. The server validates the source version, original plan, recipe and selected model names. Comparison jobs cannot recursively start another evaluation.

|Method and suffix|Response|
|---|---|
|POST /{training_job_id}/evaluate|202 with the queued snapshot. Missing source returns 404, incompatible input 422, busy trainer 429.|
|GET /{evaluation_job_id}|Detailed snapshot including selected UUID or null, trials and reports for successful models. History and WebSocket snapshots omit large diagnostics.|
|POST /{evaluation_job_id}/cancel|Existing cancellation behavior. Completed model results survive.|
|POST /{evaluation_job_id}/select/{model_id}|No request body. Returns the updated detailed snapshot. Only successful candidates from this completed job are accepted. Unavailable artifact returns 409.|

Example evaluation body

```json
{"method":"optuna","tune":["Decision tree"],"trials":5,"seconds":180}
```

Allowed methods are grid, random and optuna. An empty tune array requests diagnostics only. Use 1–30 trials per model and 5–1,800 seconds total. A trial contains algorithm, parameter, value and the validation score in its original direction or null for an unsuccessful trial. Each report contains metrics, folds, learning, plot, rows, fit_seconds, latency, size and params. See [metric definitions and units](evaluation.md).

## Phase 10 • Neural training

Use POST on the same version-scoped training base with the normal plan, a network object and zero or more compatible classical algorithms. Only supervised targets and univariate forecasting are accepted. Example network field for a dense classifier

```json
{
  "network": {
    "architecture": "MLP",
    "layers": [
      {"units": 32, "activation": "ReLU", "dropout": 0.1, "batch_norm": true},
      {"units": 16, "activation": "GELU"}
    ],
    "output": "softmax", "loss": "auto",
    "optimizer": "Adam", "lr": 0.001, "decay": 0,
    "epochs": 30, "batch": 32, "patience": 6,
    "scheduler": "plateau", "validation": 20, "device": "cpu"
  }
}
```

The top-level seed controls the split and training randomness. For LSTM use task forecast, a time key, empty features and a network window length. See [Deep Learning Studio](deep-learning.md) for valid choices. Invalid plans return 422. Successful submissions return 202 and reuse authenticated status, cancellation and WebSocket routes. The epochs array contains phase, epoch, train, validation, rate, best, stopped, device, inputs, outputs and optional accuracy and val_accuracy. A completed neural job already contains validation reports. Read GET /{job_id} and use POST /{job_id}/select/{model_id} for selection. The evaluate endpoint only replays classical training jobs.

## Phase 11 • Predictions

These synchronous routes supersede the planned model job endpoints. Under `/api/v1/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/predictions`, GET the collection for `{models}` with IDs, algorithms, job IDs, task, target, created, selected and registered flags. Append `/{model_id}` for every operation below. The same authenticated session and mutation CSRF rules apply.

|Method and suffix|Input|Output|
|---|---|---|
|GET /schema|None|Ordered fields with name, kind, examples and default value, classes, recipe and parameters|
|POST /run|JSON `{"row":{"x":2}}` for a one-feature model|Saved single result|
|POST /bulk|Raw UTF-8 CSV and X-File-Name ending in .csv|Saved batch result|
|POST /explain|JSON `{"row":{"x":2},"updated":{"x":4},"feature":"x"}`. Optional updated row enables simulation. Optional label is a class string.|Saved result with analysis|
|GET /history|None|items with id, mode, created and count, newest 50 first|
|GET /history/{id}|None|Saved result|
|GET /history/{id}/download|None|Full prediction CSV|
|GET /download|None|Verified model ZIP|

A saved result adds rows (up to 50) to the history entry. Each row contains inputs, prediction and probabilities (nullable class map). Analysis includes method, target, base, scores, sample, reference, summary, changed names, permutation metric, chosen feature, partial grid pairs and per-feature importance, local values, summary values, observations and optional permutation scores. See [limits and interpretation](predictions.md). Foreign resources return 404, unregistered models 409, unsupported files 415, invalid inputs or inference failures 422 and busy slots 429.

## Phase 12 • SQL Playground

The authenticated base path is `/api/v1/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/analytics`. Mutations require the session CSRF header. The version detail endpoint supplies schema metadata. All references are version-scoped.

|Method and suffix|Body|Response|
|---|---|---|
|GET base|None|provider, latest 50 history entries and saved query list|
|POST /ask|{"question":"How many rows?"}|Executed result|
|POST /validate|{"sql":"SELECT COUNT(*) FROM dataset"}|Validated canonical sql|
|POST /run|{"sql":"SELECT COUNT(*) FROM dataset"}|Executed result|
|POST /saved|{"name":"Size","sql":"SELECT COUNT(*) FROM dataset"}|Saved id, name, sql, created|
|DELETE /saved/{id}|None|{"removed":true}|
|GET /history/{id}|None|Stored result|
|GET /history/{id}/download|None|Bounded CSV attachment|

A result contains id, created, question (nullable), sql, source, attempts, ordered columns, rows as arrays, limited flag, summary and nullable chart with kind and zero-based x and y indices. History entries omit the result payload. Questions accept 1–1,000 characters, names 1–100 and SQL 1–24,000. Errors include 404 for missing or foreign resources, 408 for worker timeout, 422 for unsupported queries or resource limits, 429 for saturation and 503 for unavailable Ollama. See [execution rules](sql-playground.md).

## Phase 13 • Assistant

Use the authenticated version base `/api/v1/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/assistant`. The same active session, project ownership, trusted origin and mutation CSRF checks apply. Inputs reject unknown fields.

|Method and suffix|Body|Response|
|---|---|---|
|GET base|None|provider, embedding and items ordered by updated time|
|POST base|{"title":"Review"}|Conversation id, title and updated timestamp|
|GET /{cid}|Optional before sequence parameter|Up to 20 messages in chronological order and nullable before cursor|
|PATCH /{cid}|{"title":"Review findings"}|Updated conversation|
|DELETE /{cid}|None|{"removed":true}|
|POST /{cid}/messages|{"question":"What problems exist in my dataset?"}|Streaming application/x-ndjson|
|POST /{cid}/messages/{mid}/confirm|{"confirm":true}|New job UUID in job|

Titles accept 1–100 characters and questions 1–1,000. Each stream line contains event and data. Status events report work in progress, delta events contain verified text fragments and complete carries the persisted structured message. An error event terminates a failed stream. Authorization or validation failures before streaming return the normal API error format. Stored messages have id, role, content, tool, status and job. Assistant replies add provider, sources, nullable table, plan and sql. Sources include key, title and excerpt. The table follows the SQL columns, rows and chart format. Only the latest pending training proposal can be confirmed. Replays and stale proposals return 409. See the [assistant contract](ai-architecture.md).

## Phase 14 reports

All routes below are relative to `/api/v1/projects/{project_id}/reports`. Session authentication and ownership apply to every operation. Mutations also require CSRF proof.

|Method and suffix|Input|Response|
|---|---|---|
|GET base|None|templates, sections, versions, successful models and saved history|
|POST /preview|title, template, sections (keys), versions (UUIDs), optional models (UUIDs), summary and ai_summary|NDJSON lines with event and data. Progress carries stage and percent. Complete returns id, saved and document. Error carries a message.|
|POST /{id}/save|None|Same snapshot marked saved|
|GET /{id}|None|id, saved and document|
|GET /{id}/download/{ext}|pdf, html, xlsx, csv or ipynb|Attachment for a saved snapshot|
|DELETE /{id}|None|deleted boolean|

Use the keys and template names returned by GET. Invalid selections return 422 and unavailable sources return 404 before streaming. After streaming starts handle terminal errors in the stream. See [report limits](reports.md).
