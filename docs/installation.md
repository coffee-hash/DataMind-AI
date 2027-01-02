# Installation and troubleshooting

Use a local Linux or WSL2 environment with PostgreSQL 17, Python 3.12, uv, Node 24 and npm. The ingestion and training workers depend on Unix resource controls. Install dependencies with network access once. The default analytical and assistant workflows run offline. Allow space for Python packages, uploaded originals, Parquet copies and trained models.

## First installation

With PostgreSQL running, use an administrator account to create a dedicated role and database once.

```sh
createuser --login --pwprompt datamind
createdb --owner=datamind datamind
```

From the repository root prepare the backend.

```sh
cd backend
uv sync --locked
cp -n .env.example .env
chmod 600 .env
uv run python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Put the generated value in JWT_SECRET in the private .env file. Replace CHANGE_ME in DATABASE_URL with the URL-encoded password. Keep this file and the storage root private. To update an existing checkout, preserve the existing credentials and back up the database and files together with writes stopped.

```sh
uv run alembic upgrade head
uv run alembic check
uv run uvicorn app.main:create_app --factory --no-access-log
```

Start the frontend from the repository root in a second terminal.

```sh
cd frontend
npm ci
cp -n .env.example .env.local
npm run dev
```

Visit http://localhost:3000/dashboard. Both service cards should be healthy. Open http://localhost:8000/docs for the API explorer. Stop each service with Ctrl+C. Use one API process so the local training limit applies across requests.

## Environment

|Setting|Purpose|
|---|---|
|DATABASE_URL|Required SQLAlchemy URL using postgresql+psycopg. The role owns its database.|
|STORAGE_ROOT|Defaults to ./storage relative to the API working directory. Use a stable writable location.|
|JWT_SECRET, ACCESS_MINUTES|Stable random signing secret of at least 32 characters and access lifetime of 1–30 minutes. An omitted secret rotates on restart.|
|WEB_ORIGIN, CORS_ORIGINS|Browser origin for reset links and a JSON array of trusted origins. Match the scheme, hostname and port exactly, with no trailing slash.|
|SECURE_COOKIES|False for local loopback HTTP. Secure cookies require HTTPS.|
|UPLOAD_LIMIT_MB|1–100 MiB. Independent decoded limits include 250,000 rows, 256 fields, 5 million cells and 256 MiB.|
|SQL_PROVIDER, ASSISTANT_PROVIDER|Each defaults to offline. Optional ollama setup is described in the [SQL guide](sql-playground.md) and [assistant guide](ai-architecture.md).|
|OLLAMA_ORIGIN, OLLAMA_MODEL|Use a trusted loopback server and locally installed model. Review metadata disclosure before enabling either provider.|
|ASSISTANT_EMBEDDINGS|Optional trusted local Sentence Transformers model directory. The offline default uses a per-question vocabulary.|
|SQL_TIMEOUT_SECONDS|2–30 seconds, default 12.|
|API_ORIGIN|Frontend .env.local only. Next.js proxies requests to the API, default http://127.0.0.1:8000. Rebuild production after changes.|

## Troubleshooting

|Symptom|Check|
|---|---|
|Dashboard API unreachable|Call /api/v1/health directly on the API. Confirm API_ORIGIN, restart Next.js and check port conflicts.|
|Database unhealthy|Check /api/v1/health/db, PostgreSQL availability, password encoding and role ownership. Run alembic current and upgrade head through uv.|
|403 or a login loop|Use one hostname consistently. Verify CORS_ORIGINS, cookie settings and the signing key. Sign in again after key changes.|
|Reset email missing|Read the latest matching text file in STORAGE_ROOT/outbox. The local adapter writes a 20-minute link.|
|Import or query rejected|Check format, file limits, columns and filter types. Choose a sheet or table where needed. Narrow expensive queries.|
|Training unavailable|Choose an original version with at least 12 rows and a complete target. Reduce folds if a class is too small. Wait for the current job or cancel it before retrying a 429.|
|Missing models or report sections|Choose the version on which the job completed. Select a successful model. Run the analysis or prediction first, then create a new preview.|
|Assistant abstains|Ask about a specific field or run the missing analysis. Check the configured provider and local model directory.|
|Charts or build fail after changing branches|Use Node 24 and npm ci with dev dependencies. Restart the dev server. Use the browser console and the API request ID for diagnosis.|

Keep raw data, prompts, links and credentials out of bug reports. See [validation](testing.md) for isolated testing.
