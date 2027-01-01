# Signal — Full-Stack Service Monitoring & Analytics

![CI](https://github.com/kongyim/python-service-monitor/actions/workflows/ci.yml/badge.svg)

A full-stack service monitoring platform with a React/TypeScript dashboard,
Python 3.13, FastAPI and PostgreSQL. The frontend lives in `frontend/`;
the existing Python application, CLI and Lambda entry points remain intact.

The platform monitors website and API availability, records
response times, detects service status transitions, sends
Discord notifications and provides historical analytics.

## Dashboard

![Actual dashboard, light mode](docs/screenshots/dashboard-light.png)

[Dark mode](docs/screenshots/dashboard-dark.png) ·
[Mobile layout](docs/screenshots/dashboard-mobile.png)

These screenshots are captured by Playwright against the real FastAPI/PostgreSQL
stack using deterministic local HTTP targets. They show test services, not
production infrastructure. The application has no demo-data fallback.

- Overview: registered/active services, latest completed run, check-weighted
  availability and mean latency for the last seven days, per-service trends.
- Services: search, sorting, client-side pagination, activation/deactivation,
  creation/editing with React Hook Form and Zod, confirmed soft deletion.
- Service details: configuration, latest result, date-filtered checks/errors,
  availability, mean and P95 response times calculated by Pandas.
- Monitoring history: server-side pagination, recorded timestamps, elapsed
  duration and detailed check results.
- Analytics: service/date filters (maximum 90 days), availability comparison,
  average/P95 latency comparison, daily trends and CSV export.
- System status: independent API liveness and database-readiness probes.
- Responsive navigation, collapsible sidebar, persistent light/dark themes,
  keyboard-accessible dialogs, loading/error/empty states and toast feedback.

## Features

- Concurrent HTTP health checks using asyncio and HTTPX
- Configurable monitoring concurrency and request timeouts
- REST API for service management and monitoring
- PostgreSQL persistence with SQLAlchemy and Alembic
- Historical monitoring results and availability statistics
- Response-time analytics and CSV export using Pandas
- Automated monitoring using APScheduler
- Concurrency protection and graceful shutdown
- Domain events for service failures and recoveries
- Discord webhook notifications
- Structured JSON logging and request correlation IDs
- Docker-based development and deployment
- GitHub Actions CI/CD with automated testing
- AWS Lambda-compatible monitoring handler
- Local serverless invocation and scheduling simulation

## Technology Stack

| Category           | Technologies                       |
| ------------------ | ---------------------------------- |
| Frontend           | React 19, TypeScript 5, Vite 8, pnpm 10 |
| UI                 | Tailwind CSS 4, shadcn/ui (owned Radix components), Lucide |
| Frontend data      | React Router, TanStack Query/Table, Recharts |
| Frontend testing   | Vitest 5, React Testing Library, Playwright |
| Language           | Python 3.13                        |
| Package Management | uv                                 |
| API Framework      | FastAPI, Pydantic                  |
| HTTP Client        | HTTPX                              |
| Concurrency        | asyncio                            |
| Database           | PostgreSQL                         |
| ORM                | SQLAlchemy                         |
| Migrations         | Alembic                            |
| Scheduling         | APScheduler                        |
| Analytics          | Pandas                             |
| Testing            | pytest, pytest-asyncio, pytest-cov |
| Code Quality       | Ruff, Pyright                      |
| Containerisation   | Docker, Docker Compose             |
| CI/CD              | GitHub Actions, GHCR               |
| Serverless         | AWS Lambda Runtime Emulator        |

## Architecture

```mermaid
flowchart TD
    Browser[React + TypeScript dashboard]
    Proxy[Vite dev proxy / Nginx production]
    Browser -->|relative /api requests| Proxy
    Proxy --> API
    API[FastAPI REST API]
    Scheduler[APScheduler]
    Local[Local Lambda Scheduler]
    Lambda[Lambda Handler]
    Coordinator[Monitoring Coordinator]
    Monitor[Monitoring Application Service]
    Checker[Async HTTP Checker]
    Repositories[Repositories]
    DB[(PostgreSQL)]
    Events[Monitoring Events]
    Discord[Discord Notifications]
    Analytics[Pandas Analytics]

    API --> Coordinator
    Scheduler --> Coordinator
    Local --> Lambda
    Lambda --> Coordinator
    Coordinator --> Monitor
    Monitor --> Checker
    Monitor --> Repositories
    Repositories --> DB
    Monitor --> Events
    Events --> Discord
    DB --> Analytics
    API --> Analytics
```

Monitoring entry points reuse the same application service,
keeping business logic separate from the API and scheduling
infrastructure.

Database lifecycle ownership lives in `db/session.py`:
`database_sessions()` creates a pooled engine and disposes it on exit.
FastAPI owns one factory for its lifespan; Lambda owns one per invocation.
Every request or scheduled job opens its own session from that factory.
The context manager does not commit transactions. Routes and application
services retain explicit `session.begin()` boundaries, including separate
transactions before and after monitoring HTTP requests.

Repositories use SQLAlchemy directly: relationship cascades persist runs
and results together, PostgreSQL `RETURNING` retrieves service timestamps,
and a shared pagination function preserves totals for empty pages.
Domain dataclasses keep ORM objects out of API and analytics code.
See [database refactoring notes](docs/database-refactoring.md) for the
library comparison, examples, and verification results.

## Project Structure

```text
frontend/
├── src/
│   ├── app/                 # Router, query provider, theme tokens and CSS
│   ├── api/                 # Generated OpenAPI types, client and query keys
│   ├── components/          # Layout and owned UI primitives
│   ├── features/            # Dashboard, services, monitoring, analytics, system
│   ├── lib/                 # Formatting and date helpers
│   └── test/                # Isolated frontend test fixtures
├── e2e/                     # Real-stack Playwright workflows
├── Dockerfile
├── nginx.conf
├── openapi.json
└── pnpm-lock.yaml

src/service_monitor/
├── analytics/
├── api/
│   └── routers/
├── application/
├── aws/
├── background/
├── db/
├── notifications/
├── repositories/
├── checker.py
├── events.py
├── logging_config.py
├── logging_context.py
├── logging_formatters.py
├── models.py
├── protocols.py
├── runner.py
├── settings.py
└── transitions.py

tests/
├── integration/
└── ...

scripts/
└── run_lambda_scheduler.py

migrations/
.github/workflows/
Dockerfile
Dockerfile.lambda
docker-compose.yml
docker-compose.test.yml
pyproject.toml
uv.lock
```

## Getting Started

### Prerequisites

- Python 3.13
- uv
- Docker
- Docker Compose v2
- Node.js 24 LTS (minimum 22.12) and Corepack/pnpm 10.28.2

### Install Dependencies

```bash
git clone https://github.com/kongyim/python-service-monitor.git
cd python-service-monitor

uv sync --locked
```

### Configure Environment Variables

Create a local environment file if one does not already exist.

```bash
cp -n .env.example .env
```

Configure the database connection and monitoring settings
before starting the application.

Never commit real database credentials or Discord webhook URLs.

## Makefile shortcuts

Run `make` or `make help` from the repository root to list the available tasks.
Install the dependencies first (`uv sync --locked` and, inside `frontend/`,
`pnpm install --frozen-lockfile`). Development servers also need the local
environment and database setup described below.

| Command | Task |
| --- | --- |
| `make frontend-dev` | Start the Vite development server on port 5173 |
| `make docker-build` | Build both backend and frontend Docker images locally |
| `make lambda-build` | Build and load the Lambda image for `linux/amd64` |
| `make backend-dev` | Start FastAPI with automatic reload |
| `make test` | Start the isolated test database and run the full pytest suite |
| `make coverage` | Run the full pytest suite with terminal/XML/HTML reports and the 95% coverage gate |
| `make frontend-test` | Run frontend Vitest tests once |

`make docker-backend` and `make docker-frontend` build individual images.
Image builds do not publish or start containers. Lambda builds retain the
`--provenance=false --load` options used by the local runtime instructions.

`make test` and `make coverage` require Docker to be running. They wait for the
dedicated PostgreSQL test container on port 5433, use its test database URL for
both Python database settings, and disable scheduling and notifications. The
existing integration fixtures apply migrations. The test database stays running
for subsequent runs; stop it with:

```bash
docker compose -p service-monitor-test -f docker-compose.test.yml stop
```

Pass optional test arguments or override image names when needed:

```bash
make test PYTEST_ARGS="-k services -v"
make frontend-test FRONTEND_TEST_ARGS="src/api/client.test.ts"
make docker-backend BACKEND_IMAGE=service-monitor:dev
```

Run the two development servers in separate terminals. Backend reload respects
the configured API host and port, which default to `127.0.0.1:8000`.

## Run with Docker Compose

```bash
docker compose up -d --build
```

Open **http://127.0.0.1:8080**. Nginx serves the production SPA and proxies
`/api/*` to FastAPI. The API documentation remains available on port 8000.
Compose waits for PostgreSQL, applies Alembic migrations, then starts the API
and dashboard. Existing `postgres_data` storage is preserved. PostgreSQL is
bound only to loopback for independent backend development; it is not public.

Stop containers with `docker compose down` when finished. Do not use `down -v`
unless you intentionally want to destroy your database.

View running containers:

```bash
docker compose ps
```

View API logs:

```bash
docker compose logs -f api
```

## Run the API Locally

Start PostgreSQL:

```bash
docker compose up -d postgres
```

Apply database migrations:

```bash
uv run alembic upgrade head
```

Start the API:

```bash
uv run service-monitor-api
```

Interactive API documentation:

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

## Run the Frontend Locally

In a separate terminal, with the backend already running:

```bash
cd frontend
corepack enable
pnpm install --frozen-lockfile
pnpm dev
```

Open http://127.0.0.1:5173. Vite forwards `/api` to `http://127.0.0.1:8000`
and strips the prefix. Production Nginx uses the same relative URLs, so no
permissive CORS policy is required. `pnpm build` performs strict TypeScript
checking and produces `frontend/dist/`.

Frontend configuration (optional `frontend/.env.local`):

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `/api` | Browser-visible API prefix; build-time only |
| `API_PROXY_TARGET` | `http://127.0.0.1:8000` | Vite server proxy destination |

Only public configuration belongs in `VITE_*` variables. Database credentials
and Discord webhooks remain on the Python backend. For Docker production,
keep the relative `/api` default.

Backend variables are documented in `.env.example`: `DATABASE_URL`,
`API_HOST`, `API_PORT`, `API_RELOAD`, `MONITORING_ENABLED`,
`MONITORING_INTERVAL_SECONDS`, `MONITORING_MAX_CONCURRENCY`,
`MONITORING_SHUTDOWN_TIMEOUT_SECONDS`, `NOTIFICATIONS_ENABLED`,
`DISCORD_WEBHOOK_URL`, `LOG_LEVEL`, and `LOG_FORMAT`. Set notifications and
scheduled monitoring to false while experimenting if you do not want automatic
checks or outbound notifications. Compose's local database credentials must
match the existing database; changing initialization variables does not change
credentials inside an existing volume.

## API integration

`frontend/src/api/schema.d.ts` is generated from the actual FastAPI OpenAPI
schema. Update both snapshots after backend schema changes:

```bash
uv run python scripts/export_openapi.py
cd frontend
pnpm api:generate
```

CI checks snapshot drift. Query keys and request functions live in
`frontend/src/api/queries.ts`. TanStack Query deduplicates active reads, caches
for 30 seconds, and polls run history/health once per minute while visible.
Mutations invalidate dependent service, check and analytics caches. Requests
support cancellation and timeouts; mutations are never automatically retried.
The monitoring button is disabled globally while its request is pending.
HTTP 409 is normal coordinator contention, HTTP 503 indicates unavailability,
and a timeout warns that a submitted run may still finish on the backend.

Metrics are bounded and labelled: dashboard availability is total successful
checks divided by all checks in the complete seven-day analytics response.
Mean response time is weighted by check count; Pandas rounds per-service means
to two decimals. P95 is never averaged across services. Empty datasets show
unavailable values, not fabricated 100% availability. Charts retain missing
buckets as gaps and include exact-value tables. The service list uses the
complete `/services?active_only=false` response; its sorting/filtering/pagination
are client-side. History uses backend pagination. `DELETE /services/{id}` is
an existing soft delete, retaining configuration and history.

## API

The API provides endpoints for:

- Service registration and management
- Manual monitoring execution
- Monitoring run history
- Individual service history
- Availability statistics
- Analytics and CSV export
- Application health probes

Example requests:

```bash
curl http://127.0.0.1:8000/health/live
```

```bash
curl http://127.0.0.1:8000/health/ready
```

```bash
curl "http://127.0.0.1:8000/checks?limit=5"
```

Trigger a manual monitoring run:

```bash
curl -X POST http://127.0.0.1:8000/checks \
  -H "Content-Type: application/json" \
  -d '{"max_concurrency": 5}'
```

See the generated OpenAPI documentation for the complete
endpoint list, request parameters and response schemas.

## Background Monitoring

Enable scheduled monitoring through environment variables:

```env
MONITORING_ENABLED=true
MONITORING_INTERVAL_SECONDS=60
MONITORING_MAX_CONCURRENCY=5
```

The monitoring coordinator prevents overlapping executions
within a single application process.

During application shutdown, new work is rejected and
existing scheduled work is given time to complete.

## Notifications

Discord notifications can be enabled for monitoring status
transitions:

- Initial service failure
- Service becomes unavailable
- Service recovers

Configure the webhook URL through environment variables.

Notifications are disabled during automated tests.

## Structured Logging

Enable JSON logging:

```env
LOG_LEVEL=INFO
LOG_FORMAT=json
```

Logs include contextual information such as request IDs,
correlation IDs, monitoring triggers, execution duration
and monitoring results where applicable.

## Testing

Start the dedicated test database:

```bash
docker compose \
  -p service-monitor-test \
  -f docker-compose.test.yml \
  up -d
```

Run unit and API tests:

```bash
MONITORING_ENABLED=false \
NOTIFICATIONS_ENABLED=false \
uv run pytest -m "not integration"
```

Run the full regression suite:

```bash
LOG_FORMAT=text \
MONITORING_ENABLED=false \
NOTIFICATIONS_ENABLED=false \
uv run pytest \
  --cov=service_monitor \
  --cov-report=term-missing \
  --cov-report=html \
  --cov-fail-under=95
```

The test suite includes:

- Business logic unit tests
- API request and response tests
- PostgreSQL integration tests
- Database constraint tests
- Transaction rollback tests
- Concurrency and cancellation tests
- Graceful shutdown tests
- Structured logging tests
- Notification tests
- Analytics tests
- Lambda handler tests

## Frontend and Browser Tests

```bash
cd frontend
pnpm lint
pnpm format:check
pnpm typecheck
pnpm test:coverage
pnpm build
cd ..
```

Real-stack browser tests use a completely separate Compose project, tmpfs
PostgreSQL database, no production `.env` file, disabled notifications and
scheduler, and deterministic local HTTP targets. The database has no host port.
Tests are hardcoded to port **18080**, not the application on 8080.

```bash
docker compose -f docker-compose.e2e.yml up -d --build --wait
cd frontend
pnpm exec playwright install chromium
pnpm test:e2e
cd ..
docker compose -f docker-compose.e2e.yml down
```

Browser tests create uniquely named services and deactivate only those IDs in
`finally` blocks. Stopping the dedicated tmpfs database removes its disposable
data; no user database or named volume is touched. Screenshots are regenerated
under `docs/screenshots/`. Unit tests mock HTTP only within tests; the delivered
application always calls FastAPI. Browser tests use the built Nginx image,
including SPA routing and the reverse proxy.

See [implementation and verification report](docs/full-stack-delivery.md) for
actual results, coverage, file inventory, security boundaries and career text.

## Code Quality

```bash
uv run ruff check .
uv run ruff format --check .
uv run pyright
```

## CI/CD

GitHub Actions runs five jobs:

1. Backend Ruff/Pyright, OpenAPI snapshot verification and unit tests
2. PostgreSQL integration and full regression tests
3. Frontend frozen-lockfile install, generated-type drift check, ESLint,
   Prettier, TypeScript, Vitest coverage and production build
4. Isolated Docker stack and Chromium browser workflows, with reports
5. Backend and frontend Docker build/publishing after all quality jobs pass

The full regression job enforces a minimum coverage
threshold of 95%.

Docker publishing runs only after the preceding jobs
have passed.

Container registry:

```text
ghcr.io/kongyim/python-service-monitor
ghcr.io/kongyim/python-service-monitor-frontend
```

## Local Serverless Execution

The project also includes a Lambda-compatible handler that
reuses the existing monitoring application service.

Build the Lambda container:

```bash
docker buildx build \
  --platform linux/amd64 \
  --provenance=false \
  --load \
  -f Dockerfile.lambda \
  -t python-service-monitor-lambda:local \
  .
```

Prepare a container-compatible database URL using
host.docker.internal and start the container:

```bash
docker run --rm \
  --platform linux/amd64 \
  -p 127.0.0.1:9000:8080 \
  -e DATABASE_URL \
  -e NOTIFICATIONS_ENABLED=false \
  -e LOG_FORMAT=json \
  python-service-monitor-lambda:local
```

The DATABASE_URL environment variable must be exported in
the shell before running this command.

Invoke the Lambda handler:

```bash
curl -X POST \
  "http://127.0.0.1:9000/2015-03-31/functions/function/invocations" \
  -H "Content-Type: application/json" \
  -d '{}'
```

Simulate scheduled invocations:

```bash
uv run python scripts/run_lambda_scheduler.py
```

The Lambda runtime has been tested locally using Docker.
No live AWS deployment is required.

The local scheduler simulates repeated invocations rather
than the full behaviour of Amazon EventBridge Scheduler.

## Security and deployment boundaries

This is a local/trusted-network portfolio application, **not safe for direct
public internet exposure**. Authentication, authorization, TLS termination,
rate limiting and CSRF protection for a future authenticated deployment are
outside this implementation. Keep the default loopback bindings or place the
stack behind an appropriately secured access gateway.

User-supplied monitoring URLs are an SSRF capability: the backend can reach
private addresses, loopback and cloud metadata endpoints, and follows redirects.
HTTP/HTTPS validation alone does not prevent SSRF. Before accepting untrusted
users, enforce an explicit target allowlist and outbound network restrictions;
validate DNS resolution and every redirect, handle DNS rebinding, and block
metadata/private networks according to the intended deployment policy. Do not
store credentials in service URLs, which are displayed in the UI. Local test
targets intentionally use private Docker addresses.

CSV contains user-controlled service names; spreadsheet applications may
interpret cells as formulas. Treat exports as untrusted data and import text
columns explicitly. No spreadsheet-formula sanitization was added to the
existing CSV contract. Large service directories and 90-day analytical datasets
are not virtualized or server-paginated by the existing API.

## Engineering Decisions and Limitations

- Health endpoints expose liveness and database readiness only. Scheduler and
  coordinator status are explicitly unavailable in the UI.
- Historical runs are stored after completion; in-progress and failed-to-persist
  runs cannot be displayed. Run duration uses persisted timestamps.
- Dashboard service status refers to the latest completed run; inactive or
  newly registered endpoints may not appear in that run.
- P95 and historical trends are limited to the selected maximum 90-day window.
- Soft-deleted service names remain reserved by the backend uniqueness constraint.

- Application services separate business logic from
  framework-specific code.
- Repositories encapsulate database access.
- Dependency injection supports isolated testing.
- Database transactions do not remain open during HTTP
  health checks.
- Monitoring results are persisted before notifications
  are dispatched.
- Concurrency protection is process-local rather than
  distributed.
- Multiple monitoring processes would require a shared
  coordination mechanism.
- Notification delivery is not backed by a durable
  transactional outbox.
- Serverless execution is validated locally rather than
  deployed to AWS.

## Project Purpose

This project was developed as a practical, end-to-end
engineering exercise to explore Python backend development,
asynchronous programming, software architecture, automated
testing, database persistence, containerisation and CI/CD.
