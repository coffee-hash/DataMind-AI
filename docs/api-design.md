# API contract

All HTTP routes are relative to /api/v1. Use JSON, UUID strings, UTC ISO 8601 timestamps and snake_case. Health, identity, sessions and project CRUD ship through Phase 3. Dataset and job contracts are planned. Field lists below describe JSON objects. Return 200 unless indicated, 201 for creation, 204 for deletion or logout. Project lists return {items, next_cursor} ordered by (created_at,id) descending. Accept opaque cursor and limit 1–100, default 25. Reject unknown fields, invalid enums and nonfinite numbers.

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
|GET, PATCH, DELETE P|none, one or both of name and description, none respectively|Project, Project, 204 (metadata only until artifact storage ships)|
|POST P/datasets|multipart file, name|Job for ingest|
|GET P/datasets|list parameters|list of {id,name,bytes,ingest_id}|
|GET P/datasets/{id}/versions|list parameters|list of {id,dataset_id,parent_id,columns,row_count,recipe}|
|GET P/versions/{id}/rows|offset ≥ 0, limit ≤ 100|columns, rows as arrays, total|
|POST P/versions/{id}/clean|steps array of {op,column,options}, preview boolean|sample rows and warnings for preview, otherwise Job|
|POST P/analyses|version_id, kind, columns, options|Job|
|POST P/runs|training request below|Job|
|POST P/runs/{id}/finalize|candidate_id|Job producing model|
|POST P/models/{id}/predictions|one of row object or version_id|Job|
|POST P/models/{id}/explanations|prediction_id and row_index for local, or scope global|Job|
|POST P/indexes|version_id|Job|
|POST P/threads|index_id, title|201 id, index_id, title|
|POST P/threads/{id}/messages|question (1–2000 chars)|Job producing answer|
|GET P/threads/{id}/messages|list parameters|list of {id,role,body,citations}|
|POST P/reports|version_id, analysis_ids, model_ids, sections|Job|
|GET P/{collection} and P/{collection}/{id}|list parameters or none|list or single public resource|
|GET P/{collection}/{id}/download|predictions or reports only|CSV or HTML attachment|
|POST P/jobs/{id}/cancel|none|202 current Job|
|POST P/jobs/{id}/retry|none|new Job|

Read collections are jobs, datasets, analyses, runs, models, predictions, explanations, indexes, threads and reports. Return dictionary fields from the schema excluding storage keys, lease, internal input, collection names and secrets. Add bounded inline prediction values, explanation summaries or report preview as appropriate. For purge only, allow the initiating owner to read progress during deletion. A 404 after deletion requires a project list refresh.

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
