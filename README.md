# DataMind AI

A local, no-code workspace for tabular data science. The design follows a dataset from upload through cleaning, exploration, reproducible training, explanation and reporting. See [current status](PROJECT_STATUS.md) before using the proposed interfaces.

## Start here

- [Installation, environment and troubleshooting](docs/installation.md)
- [User guide and repeatable demonstration](docs/user-guide.md)
- [Tests, benchmarks and validation commands](docs/testing.md)
- [Feature checklist, limitations and next steps](docs/release-checklist.md)

The local installation uses a single API process, PostgreSQL and a private storage directory. CPU training and offline analytics work without an external AI credential. For the current scope and evidence see the checklist. The original requirements include longer-term design targets.

## Technical documentation

- [Requirements and acceptance criteria](docs/requirements.md)
- [System, storage and job architecture](docs/architecture.md)
- [PostgreSQL data model](docs/database-schema.md)
- [HTTP and WebSocket contracts](docs/api-design.md)
- [Data quality, sampling and score rules](docs/profiling.md)
- [Preprocessing and feature engineering](docs/preprocessing.md)
- [Exploration studio and statistical tests](docs/exploration.md)
- [AutoML Studio](docs/automl.md)
- [Deep Learning Studio](docs/deep-learning.md)
- [Prediction Playground and explainability](docs/predictions.md)
- [SQL Playground and Ollama setup](docs/sql-playground.md)
- [Model evaluation and optimization](docs/evaluation.md)
- [Training and inference](docs/ml-workflow.md)
- [Grounded assistant](docs/ai-architecture.md)
- [Project reports and export formats](docs/reports.md)
- [Navigation and interaction](docs/ui-design.md)
- [Delivery and testing](docs/development-roadmap.md)

## Local development • Phase 15

The Next.js frontend uses JavaScript, JSX for React components and ES modules for configuration. Path aliases live in frontend/jsconfig.json. Use JavaScript for new features and tests. Runtime API validation uses Zod. The typecheck script checks JavaScript and JSDoc without emitting files. The compiler is provided by the locked ESLint toolchain.

Use Node 24 with npm, Python 3.12 with uv, and a running PostgreSQL 17 server. These are the versions used for validation. No containers or model credentials are required. Run commands from the repository root unless specified. Keep both development servers local.

### 1. Prepare PostgreSQL

For a new local installation, run these commands once as a PostgreSQL administrator with the PostgreSQL CLI tools on PATH. Skip creation if a dedicated user and database are already available.

```sh
createuser --login --pwprompt datamind
createdb --owner=datamind datamind
```

### 2. Start the API

```sh
cd backend
uv sync --locked
cp -n .env.example .env
```

Edit the ignored backend/.env. Set DATABASE_URL to the SQLAlchemy postgresql+psycopg URL for that database, replacing CHANGE_ME with the URL-encoded password. An exported variable takes precedence. A local Unix socket can use peer authentication instead. Leave the example CORS_ORIGINS JSON array for port 3000. STORAGE_ROOT defaults to backend/storage when launched here. Startup creates private incoming, tmp and projects directories. Never put storage under frontend/public.

```sh
uv run alembic upgrade head
uv run uvicorn app.main:create_app --factory --reload --no-access-log
```

The API listens on loopback port 8000. Inspect /docs for the live OpenAPI contract. The identity migration creates users, sessions, password_reset_tokens and projects. Never downgrade an installation with data you need to retain. To add a migration later, import new models into Alembic metadata, run uv run alembic revision --autogenerate -m "description" and review the generated operations before applying.

### 3. Start the web app in another terminal

```sh
cd frontend
npm ci
cp -n .env.example .env.local
npm run dev
```

Use localhost port 3000. The home route is / and service health is public at /dashboard. Open /register to create an account or /sign-in to return. Private work starts at /projects. Next.js rewrites /api/v1 requests to API_ORIGIN, defaulting to loopback port 8000. Restart Next after changing it and rebuild for a production run. This setting is server-side. Never put credentials in NEXT_PUBLIC variables.

### Accounts and security

- The browser uses the same-origin Next.js proxy. Keep WEB_ORIGIN set to the exact web origin for reset links, and list trusted frontend origins in CORS_ORIGINS. Use one consistent hostname. Cookies for localhost and 127.0.0.1 are separate.
- Set JWT_SECRET in backend/.env to a fresh high-entropy value. For a new .env without that variable, run the following once in backend. It appends the generated key without echoing it. Keep it private. If omitted, a random process key invalidates existing logins on restart.

```sh
uv run python -c 'import secrets; open(".env", "a").write("\nJWT_SECRET=" + secrets.token_urlsafe(48) + "\n")'
chmod 600 .env
```

- Use one API process for local development. Argon2id hashes passwords. Login accepts eight attempts per normalized email per rolling minute with a global cap of 100 login attempts per process. Limits reset on restart. The access JWT lasts 10 minutes by default. Session expiry is absolute at 14 days. Only the latest opaque refresh token is accepted. Both cookies are HttpOnly and SameSite Strict. Set SECURE_COOKIES=true under HTTPS. Plain loopback HTTP is for local use only.
- /profile edits the display name. Email is the immutable sign-in identifier. /account lists active browser sessions, lets you revoke another session and changes your password. Both password changes and resets invalidate every session and outstanding reset link for that account.
- Use /forgot-password to request a reset. Open the newest matching file in backend/storage/outbox (or STORAGE_ROOT/outbox), then use its full link including the fragment. The file is local mail for development and contains a sensitive bearer link. Delete it after use. Only the latest link works, once, for 20 minutes. No external mail is sent. The API never serves the outbox.
- Projects belong to the authenticated user. Names must be unique per owner ignoring case. Use /projects/new to create a project and select a project to edit or permanently delete it. Deletion is synchronous while projects contain metadata only.

### 4. Check the connection

```sh
curl -fsS http://localhost:3000/api/v1/health
curl -fsS http://localhost:3000/api/v1/health/db
```

Both should return status ok. The second performs SELECT 1. If the first fails, check Uvicorn and API_ORIGIN. If only the second fails, check PostgreSQL, database ownership, URL encoding and socket or port settings. Use the response request ID to locate the JSON request log. The dashboard checks every 30 seconds by default and supports manual retry. The interval is in memory. The theme persists in browser storage.

### 5. Validate changes

```sh
(cd backend && uv run ruff check && uv run ruff format --check && uv run pytest -q && uv run alembic check)
(cd frontend && npm run lint && npm run format:check && npm run typecheck && npm test && npm run build)
```

The configured PostgreSQL test skips when no .env or DATABASE_URL exists. A full check requires the database. Identity tests create and drop a unique PostgreSQL schema. The configured role needs CREATE on the database. Browser tests register real randomized accounts and create projects and reset emails. Run against a disposable local database. To use one, create a separate database owned by the application role, export its DATABASE_URL in the API terminal, then run migrations and launch both services as above. Set TEST_OUTBOX to the matching absolute outbox path in the frontend terminal if using custom storage.

To run Chromium tests with both services running:

```sh
cd frontend
npx playwright install chromium
npm run e2e
```

Alternatively set CHROMIUM_PATH to an installed Chromium executable and skip the download. To test the production build alongside development, add http://localhost:3001 to the backend CORS_ORIGINS JSON list and restart the API. Then run npm run start -- -p 3001 after building, then set E2E_BASE_URL=http://localhost:3001 for npm run e2e. Stop foreground servers with Ctrl+C. Use npm run format in frontend and uv run ruff format in backend to apply formatting.

## Dataset Hub

With PostgreSQL running, follow the setup commands above to sync the new Python dependencies and apply migrations through the current head. The ingestion subprocess requires Linux resource limits. No separate worker service is needed. Open a project and choose **Open datasets** for upload, the sample library or synthetic generation. Read the [Dataset Hub guide](docs/dataset-hub.md) for file requirements, versioning, the optional licensed import script and resource limits. The deployment is local. Set UPLOAD_LIMIT_MB in backend/.env to reduce the default 100 MiB upload limit. The Playwright suite includes dataset writes and downloads, so use disposable test storage.

## Data quality

From an earlier checkout, update with `(cd backend && uv sync --locked && uv run alembic upgrade head)` and `(cd frontend && npm ci)`. Restart both services as above. Open **Quality** on a Dataset Hub row or **Data quality** in a version's preview. Existing imports work without re-uploading. The first visit computes the report locally. [Profiling and scoring](docs/profiling.md) describes the checks, optional classification target, adjustable weights and sampling limits.

## Preprocessing

Upgrade an existing checkout with `(cd backend && uv sync --locked && uv run alembic upgrade head)` and `(cd frontend && npm ci)`. Restart both services as above. Open **Dataset Hub → Preview → Preprocess**. Build a pipeline manually or choose **Auto configure**, preview changes and save a revision. Exploratory cleaning creates downloadable Parquet versions. Predictive mode uses training-only fits and keeps holdout rows out of the comparison. See the [preprocessing guide](docs/preprocessing.md) for all operations, split policies and limits.

## Exploration studio

From an existing checkout, run `(cd backend && uv sync --locked && uv run alembic upgrade head)` and `(cd frontend && npm ci)`. Restart both services. Choose **Dataset Hub → Explore**. Use **Automatic EDA** for computed highlights, **Chart builder** for custom plots or **Hypothesis tests** for comparisons. See the [studio guide](docs/exploration.md) for sample caps, statistical assumptions and the API.

If port 8000 is reserved, use `uv run uvicorn app.main:create_app --factory --port 8018 --no-access-log` from backend and `API_ORIGIN=http://127.0.0.1:8018 npm run dev` from frontend.

### Phase 8 • AutoML Studio

On an existing installation run `(cd backend && uv sync --locked && uv run alembic upgrade head)` and `(cd frontend && npm ci)`. Start one API process and the web app as above. From **Dataset Hub → Train**, select a version, target and candidates. Start training, watch progress and compare validation metrics with the winner's final test result. See [AutoML Studio](docs/automl.md) for splitting, assumptions and resource limits.

### Phase 9 • Model evaluation and optimization

For an existing installation, update dependencies and apply the new migration. Use the database and environment configuration above. Run the API and frontend in separate terminals.

```sh
(cd backend && uv sync --locked && uv run alembic upgrade head)
(cd frontend && npm ci)
(cd backend && uv run uvicorn app.main:create_app --factory --port 8018 --no-access-log)
(cd frontend && API_ORIGIN=http://127.0.0.1:8018 npm run dev)
```

Open a completed run in **AutoML Studio → Evaluate & optimize**. Select optional tuning candidates, run the evaluation and rank the results by a validation metric. Compare two models and save the final selection. The [evaluation guide](docs/evaluation.md) explains metrics, search limits and how the holdout is protected.

### Phase 10 • Deep Learning Studio

With local PostgreSQL and the environment files above, run these commands from the repository root. The first dependency sync downloads the CPU PyTorch wheel. Start the last two commands in separate terminals.

```sh
(cd backend && uv sync --locked && uv run alembic upgrade head)
(cd frontend && npm ci)
(cd backend && uv run uvicorn app.main:create_app --factory --port 8018 --no-access-log)
(cd frontend && API_ORIGIN=http://127.0.0.1:8018 npm run dev)
```

Open **AutoML Studio → Deep Learning Studio** on an original dataset version. Choose a target, configure the hidden layers and click **Train network**. **View leaderboard** compares the network with its baseline and any selected classical models. See the [network builder and evaluation guide](docs/deep-learning.md).

### Phase 11 • Prediction Playground

Use the Phase 10 startup commands above with the updated dependency lock and migration. Retrain older models so the supervisor can register artifact checksums. Open a dataset → **Predictions**, or select a model in **Evaluation** and follow **Open Prediction Playground**. See the [walkthrough and interpretation guide](docs/predictions.md) for input formats, download contents, sample limits and privacy considerations.

### Phase 12 • SQL Playground

Update an existing installation and start the two services in separate terminals after setup.

```sh
(cd backend && uv sync --locked && uv run alembic upgrade head)
(cd frontend && npm ci)
(cd backend && uv run uvicorn app.main:create_app --factory --port 8018 --no-access-log)
(cd frontend && API_ORIGIN=http://127.0.0.1:8018 npm run dev)
```

Open **Dataset Hub → dataset → SQL Playground** and try **Count missing values by column**. The default offline mode supports a limited grammar. For LLM generation, configure Ollama as described in the [SQL guide](docs/sql-playground.md).

### Phase 13 • Intelligent data science assistant

On an existing installation, update dependencies and apply the migration. Run the last two commands in separate terminals.

```sh
(cd backend && uv sync --locked && uv run alembic upgrade head)
(cd frontend && npm ci)
(cd backend && uv run uvicorn app.main:create_app --factory --port 8018 --no-access-log)
(cd frontend && API_ORIGIN=http://127.0.0.1:8018 npm run dev)
```

Open **Dataset Hub → dataset → AI assistant** and ask “What problems exist in my dataset?” The default guided offline mode uses local Sentence Transformers and ChromaDB. See the [assistant guide](docs/ai-architecture.md) for local Ollama generation, optional pretrained embeddings, evidence and training confirmation.

## Project reports

Update an existing installation with `(cd backend && uv sync --locked && uv run alembic upgrade head)` and `(cd frontend && npm ci)`. Restart both services. Open a project, choose **Open reports**, select dataset versions and optional models, then preview and save. Download PDF, HTML, Excel, CSV tables or a Jupyter notebook from the saved report. The [report guide](docs/reports.md) explains what each export contains and how source deletion affects history.
