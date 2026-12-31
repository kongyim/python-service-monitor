# Python Service Monitor

![CI](https://github.com/kongyim/python-service-monitor/actions/workflows/ci.yml/badge.svg)

An asynchronous service monitoring platform built with Python,
FastAPI and PostgreSQL.

The platform monitors website and API availability, records
response times, detects service status transitions, sends
Discord notifications and provides historical analytics.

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
- Docker Compose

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

## Run with Docker Compose

```bash
docker compose up -d --build
```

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

## Code Quality

```bash
uv run ruff check .
uv run ruff format --check .
uv run pyright
```

## CI/CD

GitHub Actions runs three jobs:

1. Code quality checks and unit tests
2. PostgreSQL integration and full regression tests
3. Docker image build and publishing

The full regression job enforces a minimum coverage
threshold of 95%.

Docker publishing runs only after the preceding jobs
have passed.

Container registry:

```text
ghcr.io/kongyim/python-service-monitor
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

## Engineering Decisions and Limitations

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
