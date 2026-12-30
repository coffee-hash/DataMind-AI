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
|…/datasets|Upload, validation feedback and version picker|
|…/datasets/[datasetId]/preview|Paginated table, types and missing counts|
|…/datasets/[datasetId]/clean|Ordered recipe, before/after preview and commit|
|…/datasets/[datasetId]/explore|Column controls, Plotly charts and equivalent summary table|
|…/training, …/runs/[runId]|Task, features, split, metric, budget, progress and comparison|
|…/models/[modelId]/predict, …/explain|Schema-driven form, batch output and attributions|
|…/assistant|Version-pinned thread with expandable sources|
|…/reports|Section picker, preview and download|
|…/jobs, …/settings|Cancel/retry, rename and confirmed deletion|

Use URL state for selection and shareable filters. Include account, project and version in TanStack Query keys. Clear on logout and invalidate after mutations. Zustand holds interface preferences only. Use React Hook Form and Zod for field feedback alongside backend validation. Centralize API errors and request IDs.

Use common spacing, type scale, borders and semantic color variables. Keep keyboard focus visible, name icon buttons, support reduced motion and restore focus on modal dismissal. Provide skeletons while fetching, actionable blank states, inline retry with a reference ID and live regions for notifications. Never communicate status by color alone. Restrict horizontal scrolling to data tables. Keep destructive actions separate with explicit confirmation.
