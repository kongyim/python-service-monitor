# Full-stack implementation and verification

## Delivered functionality

Signal adds a React/TypeScript monitoring dashboard under `frontend/` while
preserving the existing Python package layout and all backend contracts. It
includes overview, service directory, service details, monitoring history,
analytics and system-status routes. The browser uses real FastAPI endpoints;
mocked HTTP exists only in unit tests.

The interface provides responsive desktop/tablet/mobile layouts, collapsible
navigation, light/dark themes with persisted preferences, keyboard-accessible
Radix dialogs, inline form validation, toast notifications, skeletons, empty
states, retryable errors and accessible chart-data tables. Route-level lazy
loading splits the larger charts and form libraries from the application shell.

Service creation and editing use React Hook Form and Zod. The form enforces
trimmed 1–100-character names and HTTP/HTTPS URLs with the backend's 2083-character
limit. Search, sorting and local pagination operate over the complete service
list. Activation and deactivation use PATCH. Confirmed deletion calls the
existing DELETE API, which deactivates the service while retaining history.

Monitoring submits one non-retried request, disables all monitoring buttons
while pending, handles HTTP 409 as normal contention and refreshes dependent
queries afterward. HTTP 503, validation failures, network errors and timeouts
have user-visible feedback. Abandoned read queries are cancelled; a monitoring
request is deliberately allowed to finish when navigating between pages.

Analytics are calculated by Pandas on the backend. The frontend only reshapes
chart data and derives check-weighted overview availability/mean latency from
complete per-service aggregates. It does not average percentiles or infer
measurements from a paginated sample. Filters send timezone-aware timestamps
and enforce the backend's 90-day maximum. CSV uses the same centralized error
and timeout handling as JSON requests.

## Final architecture

```mermaid
flowchart LR
    UI[React 19 + strict TypeScript]
    State[TanStack Query / typed API client]
    Proxy[Nginx or Vite proxy]
    API[Existing FastAPI routers]
    Coord[Process-local monitoring coordinator]
    HTTP[Async HTTPX checks]
    DB[(PostgreSQL)]
    Analytics[Pandas analytics]
    Schedule[APScheduler]
    Lambda[CLI / local Lambda entry points]
    UI --> State -->|relative /api| Proxy --> API
    API --> Coord --> HTTP
    Coord --> DB
    Schedule --> Coord
    Lambda --> Coord
    API --> DB
    API --> Analytics --> DB
```

OpenAPI is exported without connecting to a database, and TypeScript types are
generated from that snapshot. CI verifies both files for drift. Query keys
organize service, check, analytics and health caches. Reads have a 30-second
stale window and at most one automatic retry; run history and health poll once
per minute while visible. The overview reporting window advances after newly
completed runs appear.

The frontend image uses a Node build stage and an Nginx runtime. Nginx supplies
SPA fallback, a same-origin FastAPI reverse proxy, immutable hashed-asset
caching, uncached HTML, response headers and a container health check. The
existing Compose storage and migrations remain intact. A separate browser-test
Compose project uses tmpfs PostgreSQL and deterministic HTTP targets.

## Verification performed

Verification date: 1 January 2027. No remote images were published, repository
changes pushed or AWS infrastructure deployed.

| Check | Actual result |
| --- | --- |
| Baseline backend unit/API tests | 515 passed; 129 integration tests deselected |
| Baseline unit-only backend coverage | 88% rounded; not a replacement for full regression |
| Full backend regression, real PostgreSQL | 644 passed |
| Full backend coverage | 95.67%; existing 95% requirement passed |
| Ruff lint and formatting | Passed |
| Pyright strict checking | Passed |
| Frontend ESLint | Passed |
| Frontend Prettier check | Passed |
| Strict TypeScript and production build | Passed |
| Vitest / React Testing Library | 51 passed across 11 files |
| Frontend statement / branch coverage | 75.56% / 79.32% |
| Frontend function / line coverage | 66.14% / 76.13% |
| Chromium Playwright workflows | 2 passed against real Nginx/FastAPI/PostgreSQL |
| Backend and frontend Docker images | Built locally |
| Isolated full-stack Compose startup | Migrations completed; API, database, target and frontend healthy |
| Main and isolated Compose configuration | Both validated |
| Independent Vite development server | SPA route returned HTTP 200; proxied database readiness returned ready |

The browser workflows verify page navigation, CRUD/soft deletion, activation,
manual monitoring, run details, analytics, CSV download, system probes, direct
SPA links, dark-mode persistence, sidebar collapse and responsive layouts at
390px, 820px and 1440px. Screenshots come from real local checks (including an
intentional HTTP 503 target); no historical measurements were synthesized.
Chart data therefore initially contains one daily bucket.

Frontend coverage does not include Playwright execution. Route composition,
some recovery paths and third-party chart interactions have lower unit coverage;
the full-stack workflows exercise them separately. CI enforces frontend minima
of 75% statements/branches/lines and 60% functions. The existing backend
95% gate is unchanged.

The normal application database was not used for browser tests. The main
Compose file was validated; the complete application was started through the
isolated Compose file using the same backend/frontend Dockerfiles. No user
records or persistent database volumes were deleted. The GitHub Actions
workflow was updated and its commands run locally; no hosted CI run is claimed.

## Screenshots

- [Desktop light](screenshots/dashboard-light.png)
- [Desktop dark](screenshots/dashboard-dark.png)
- [Mobile](screenshots/dashboard-mobile.png)

## Run locally

### Full application

From the repository root:

```bash
cp -n .env.example .env
docker compose up -d --build
```

Open http://127.0.0.1:8080. Existing PostgreSQL data is retained. Local API docs
remain at http://127.0.0.1:8000/docs. Inspect status with `docker compose ps`.
Stop with `docker compose down`, without `-v`.

### Independent development processes

```bash
# Root, terminal 1
uv sync --locked
cp -n .env.example .env
docker compose up -d postgres
# Ensure DATABASE_URL matches this local PostgreSQL instance.
uv run alembic upgrade head
uv run service-monitor-api

# Root, terminal 2
cd frontend
corepack enable
pnpm install --frozen-lockfile
pnpm dev
```

Open http://127.0.0.1:5173. Use Node 24 LTS and Python 3.13. No AWS account,
real AWS credentials, external SaaS account or paid cloud service is required.

### Automated checks

```bash
# Root
uv run ruff check .
uv run ruff format --check .
uv run pyright
docker compose -p service-monitor-test -f docker-compose.test.yml up -d
TEST_DATABASE_URL=postgresql+psycopg://monitor_test:monitor_test_password@localhost:5433/service_monitor_test \
DATABASE_URL=postgresql+psycopg://monitor_test:monitor_test_password@localhost:5433/service_monitor_test \
MONITORING_ENABLED=false NOTIFICATIONS_ENABLED=false \
uv run pytest --cov=service_monitor --cov-fail-under=95

cd frontend
pnpm lint
pnpm format:check
pnpm typecheck
pnpm test:coverage
pnpm build
cd ..

docker compose -f docker-compose.e2e.yml up -d --build --wait
cd frontend
pnpm exec playwright install chromium
pnpm test:e2e
cd ..
docker compose -f docker-compose.e2e.yml down
```

Browser tests require the isolated stack marker and fixed loopback port 18080.
They create uniquely named services and deactivate only their own IDs in
cleanup. The tmpfs database disappears when its container stops.

## Limitations and security boundaries

- No authentication or authorization was added. This is not suitable for direct
  public internet exposure. Deploy behind restricted access with TLS and
  appropriate rate limiting before expanding access.
- User-controlled URLs allow SSRF, including private network/metadata access and
  redirects. Protocol validation is insufficient. Untrusted deployment needs
  target allowlisting, redirect/DNS validation and network egress restrictions.
- URLs are visible to dashboard users; do not embed credentials in them.
- CSV contains user-controlled names. Import as text in spreadsheets to avoid
  formula interpretation; the existing export contract remains unchanged.
- Coordinator protection is process-local. Multiple API workers or independent
  Lambda processes require distributed coordination for global exclusion.
- The backend exposes only completed runs, API liveness and database readiness.
  The UI explicitly marks scheduler/coordinator status unavailable. Health
  probes are not a guarantee of monitoring availability.
- Deletion is a reversible deactivation, and service names remain reserved.
- Service listing is unpaginated on the backend; browser pagination does not
  reduce its payload. Analytics can return large 90-day datasets. No claim of
  large-scale load testing or public deployment hardening is made.
- Only Chromium was exercised. Mobile checks use browser viewport emulation,
  not physical devices. Historical trends require observations over time.
- Existing local Lambda behavior is preserved and covered by the backend suite;
  its Docker runtime was not newly rebuilt in this frontend task. See the root
  README for local runtime-emulator instructions, distinct from AWS deployment.

## Suggested commits

1. `feat(frontend): add typed monitoring dashboard and service management`
2. `test(frontend): cover API errors and isolated full-stack browser workflows`
3. `build: integrate frontend Docker image and quality-gated CI`
4. `docs: document full-stack architecture, verification and deployment limits`

The implementation is left in the working tree for review. The dependency
lockfile is included; no Git commit or remote operation was performed.

## CV description

Built a full-stack service monitoring and analytics platform with React,
TypeScript, FastAPI and PostgreSQL, delivering service management, asynchronous
monitoring, Pandas-powered availability/P95 analytics and a responsive dashboard;
validated through 644 backend tests, 51 frontend tests and real-stack Chromium
workflows, with Docker and quality-gated CI integration.

## Master career reference description

**Project: Signal — Service Monitoring & Analytics Platform**

Designed and implemented a portfolio-scale full-stack infrastructure monitoring
platform by extending an existing Python 3.13/FastAPI application with a strict
TypeScript/React frontend in a monorepo. Preserved the backend application
services, repository layer, SQLAlchemy/Alembic persistence, asyncio/HTTPX
monitoring, APScheduler integration, Discord transition notifications,
structured logging and local AWS Lambda-compatible execution paths.

Delivered six functional dashboard areas: operational overview, service
management, individual service analysis, monitoring history, cross-service
analytics and system health. Used React Router for lazy-loaded routes,
TanStack Query for server-state caching and invalidation, TanStack Table for
service-directory interactions, React Hook Form/Zod for validation, and
Recharts for visualizing backend-calculated availability and latency metrics.
Implemented a restrained green/neutral design with responsive navigation,
light/dark themes, accessible forms/dialogs and tabular chart alternatives.

Generated browser API types from the FastAPI OpenAPI contract and centralized
HTTP errors, cancellation and timeouts. Respected process-local monitoring
coordination, treating HTTP 409 as an expected busy condition and preventing
accidental duplicate submissions. Kept substantial analytics in Python/Pandas,
used complete aggregates for weighted dashboard metrics, and represented
missing measurements and unsupported operational state explicitly.

Added a multi-stage frontend container, Nginx SPA routing and API proxying,
Compose integration, frozen dependency installation and frontend quality gates
in GitHub Actions. Maintained the existing backend 95% coverage gate and GHCR
publishing permissions while making image publication depend on frontend and
browser checks. Built and ran both images locally without cloud infrastructure.

Established isolated verification with a dedicated PostgreSQL test database,
a separate tmpfs browser-test stack and deterministic HTTP endpoints. The
backend regression suite passed 644 tests at 95.67% coverage. Frontend tests
covered validation, mutations, API/network failures, monitoring contention,
loading/error states, analytics, pagination and formatting; Chromium workflows
verified real service-management and monitoring operations plus responsive
layouts and theme persistence. Documented SSRF, authentication, CSV and
process-local coordination limitations rather than claiming public-deployment
readiness or actual AWS deployment.

## Reference documentation

The Vite and owned UI-component setup follows the supported integration patterns
in the [Vite guide](https://vite.dev/guide/) and
[shadcn/ui Vite documentation](https://ui.shadcn.com/docs/installation/vite).
UI primitives are owned source files built on Radix, Tailwind and CVA, with the
shadcn component registry configuration in `frontend/components.json`.

## File inventory

Modified existing files:

- `.dockerignore`
- `.github/workflows/ci.yml`
- `.gitignore`
- `README.md`
- `docker-compose.yml`

New files:

- `docker-compose.e2e.yml`
- `docs/full-stack-delivery.md`
- `docs/screenshots/dashboard-dark.png`
- `docs/screenshots/dashboard-light.png`
- `docs/screenshots/dashboard-mobile.png`
- `frontend/.dockerignore`
- `frontend/.env.example`
- `frontend/.prettierignore`
- `frontend/.prettierrc.json`
- `frontend/Dockerfile`
- `frontend/components.json`
- `frontend/e2e/dashboard.spec.ts`
- `frontend/e2e/stack-marker.json`
- `frontend/eslint.config.js`
- `frontend/index.html`
- `frontend/nginx.conf`
- `frontend/openapi.json`
- `frontend/package.json`
- `frontend/playwright.config.ts`
- `frontend/pnpm-lock.yaml`
- `frontend/src/api/client.test.ts`
- `frontend/src/api/client.ts`
- `frontend/src/api/queries.ts`
- `frontend/src/api/schema.d.ts`
- `frontend/src/app/app.tsx`
- `frontend/src/app/styles.css`
- `frontend/src/components/layout/layout.test.tsx`
- `frontend/src/components/layout/layout.tsx`
- `frontend/src/components/ui/button.tsx`
- `frontend/src/components/ui/dialog.tsx`
- `frontend/src/components/ui/states.tsx`
- `frontend/src/features/analytics/analytics-page.test.tsx`
- `frontend/src/features/analytics/analytics-page.tsx`
- `frontend/src/features/analytics/charts.test.tsx`
- `frontend/src/features/analytics/charts.tsx`
- `frontend/src/features/analytics/range-filter.tsx`
- `frontend/src/features/dashboard/dashboard-page.test.tsx`
- `frontend/src/features/dashboard/dashboard-page.tsx`
- `frontend/src/features/monitoring/check-table.tsx`
- `frontend/src/features/monitoring/history-page.test.tsx`
- `frontend/src/features/monitoring/history-page.tsx`
- `frontend/src/features/monitoring/monitor-button.test.tsx`
- `frontend/src/features/monitoring/monitor-button.tsx`
- `frontend/src/features/services/service-detail-page.test.tsx`
- `frontend/src/features/services/service-detail-page.tsx`
- `frontend/src/features/services/service-form.tsx`
- `frontend/src/features/services/services-page.tsx`
- `frontend/src/features/services/services.test.tsx`
- `frontend/src/features/system/system-page.test.tsx`
- `frontend/src/features/system/system-page.tsx`
- `frontend/src/lib/utils.test.ts`
- `frontend/src/lib/utils.ts`
- `frontend/src/main.tsx`
- `frontend/src/test/helpers.tsx`
- `frontend/src/test/setup.ts`
- `frontend/tsconfig.json`
- `frontend/vite.config.ts`
- `scripts/e2e_target.py`
- `scripts/export_openapi.py`
