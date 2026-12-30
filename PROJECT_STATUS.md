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
