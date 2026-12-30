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
