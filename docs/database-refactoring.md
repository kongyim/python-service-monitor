# Database simplification

## Problems and strategy

The original implementation duplicated engine creation, factory setup, and
`try/finally` disposal across entry points. The repository demo did not dispose
its engine. Check repositories repeated pagination validation, counting, and
page construction. Run insertion manually assigned foreign keys and flushed
twice. Service writes issued explicit refresh queries for generated timestamps.
Analytics rows were unpacked and then repacked field by field. An unused
`HttpServiceChecker` stub and an unused initial FastAPI instance remained.

The existing transaction ownership, domain dataclasses, protocols, migrations,
and separate API schemas were useful and are retained.

| Option | Assessment for this repository |
| --- | --- |
| SQLAlchemy 2.1 | Selected. Existing sessions, relationship cascades, eager defaults, typed selects, filtered aggregates, and PostgreSQL `DISTINCT ON` cover the required operations. |
| Advanced Alchemy | Its CRUD and pagination helpers are useful for larger collections of uniform repositories. Here only service CRUD is conventional; history and analytics remain custom queries. Adapters would still be needed for domain values and existing SQLAlchemy integrity-error handling, reducing the benefit of another dependency. |
| SQLModel | Combines Pydantic and SQLAlchemy models, but replacing the existing ORM/domain/API model boundaries would broaden this refactor without addressing the main duplication. |

References: [SQLAlchemy async sessions and defaults](https://docs.sqlalchemy.org/en/21/orm/extensions/asyncio.html),
[PostgreSQL query support](https://docs.sqlalchemy.org/en/21/dialects/postgresql.html),
[Advanced Alchemy repositories](https://advanced-alchemy.litestar.dev/latest/reference/repository.html),
and [SQLModel features](https://sqlmodel.tiangolo.com/features/).

No new dependencies. `uv lock` and `uv sync --locked` succeeded without changing
`pyproject.toml` or `uv.lock`.

## Resulting ownership and behavior

- `database_sessions()` owns the engine and guarantees disposal, including
  factory-construction failures and cancellation. It yields a standard
  `async_sessionmaker`, not a session or an automatic transaction.
- FastAPI owns one pool per lifespan. Shutdown still drains scheduled work,
  closes the HTTP client, and finally disposes the engine.
- Lambda creates and disposes its pool per invocation, so a later `asyncio.run()`
  cannot reuse connections from an earlier event loop.
- Requests and jobs continue to open individual sessions. The existing FastAPI
  yield dependency and scheduler session context are already minimal and remain.
- Routes/application services own commits. Monitoring still ends the service-read
  transaction before HTTP checks and commits run/results before notifications.
- SQLAlchemy persists a run and its related results in one flush; integrity errors
  still propagate to the caller's transaction context for rollback.
- Service timestamps use `RETURNING`, with eager defaults enabled on the mapper.
  This changes ORM loading behavior, not table definitions.
- Pagination shares validation and count logic. Two queries deliberately retain
  the correct total even when the requested page is empty. Historical service
  relationships remain eagerly loaded.
- Filtered aggregates preserve null/empty statistics. `DISTINCT ON` preserves
  latest timestamp ordering and the result-ID tie-breaker in one query.
- Explicit service/run/history mappings retain immutable domain values. Analytics
  uses typed SQLAlchemy rows to construct the same domain dataclass directly.

## Before and after examples

Lifecycle before:

```python
engine = create_db_engine(settings.database_url)
try:
    session_factory = create_session_factory(engine)
    # Use individual sessions; application code owns transactions.
finally:
    await engine.dispose()
```

Lifecycle after:

```python
async with database_sessions(settings.database_url) as session_factory:
    # Same individual sessions and explicit transactions.
```

Run persistence before, abbreviated:

```python
session.add(run)
await session.flush()
records = [CheckResultORM(check_run_id=run.id, ...) for item in results]
session.add_all(records)
await session.flush()
```

After, abbreviated:

```python
run = CheckRunORM(..., results=[CheckResultORM(...) for item in results])
session.add(run)
await session.flush()
```

Pagination callers now supply their ordered query and existing domain mapper:

```python
return await paginate(
    self._session,
    select(CheckRunORM).order_by(CheckRunORM.id.desc()),
    self._to_domain,
    offset=offset,
    limit=limit,
)
```

## Size and changed files

Physical Python lines, including blanks/comments, counted once per file under
`src/`; new helper files are included. No tests or demos were deleted to reduce
these counts.

| Scope | Before | After | Reduction |
| --- | ---: | ---: | ---: |
| All production Python | 4,390 | 4,272 | 118 (2.7%) |
| Database and repositories | 967 | 880 | 87 (9.0%) |
| Repositories | 531 | 448 | 83 (15.6%) |

Created:

- `src/service_monitor/repositories/pagination.py`
- `tests/test_database_sessions.py`
- `docs/database-refactoring.md`

Modified production files:

- `src/service_monitor/db/session.py`, `db/models.py`
- `src/service_monitor/db/demo.py`, `db/check_demo.py`, `db/repository_demo.py`, `db/seed.py`
- `src/service_monitor/repositories/services.py`, `repositories/checks.py`, `repositories/analytics.py`
- `src/service_monitor/api/app.py`
- `src/service_monitor/aws/lambda_handler.py`
- `src/service_monitor/analytics/demo.py`

Modified tests/documentation:

- `tests/test_lambda_handler.py` (moved mock targets to the lifecycle owner)
- `tests/test_monitoring_service.py`
- `tests/integration/test_database.py`
- `tests/integration/test_check_repository.py`
- `README.md`

No files removed. No migration, table, constraint, index, protocol, public route,
request schema, or response schema changes. Generated OpenAPI was compared with
the baseline and is identical.

## Verification

Baseline: 637 tests passed, 95.43% full coverage, with the 95% threshold enforced.
Final: 644 tests passed, **95.67%** coverage; the 95% threshold is unchanged.
Unit/API subset: 515 passed, 129 integration tests deselected.

- `uv lock` and `uv sync --locked`: passed; lockfile unchanged.
- `uv run ruff check . --fix`: passed.
- `uv run ruff format .`: passed.
- `uv run pyright`: zero errors and warnings.
- `MONITORING_ENABLED=false NOTIFICATIONS_ENABLED=false uv run pytest -m "not integration"`: passed.
- `LOG_FORMAT=text MONITORING_ENABLED=false NOTIFICATIONS_ENABLED=false uv run pytest --cov=service_monitor --cov-report=term-missing --cov-fail-under=95`: passed.
- API Docker image build: passed (`service-monitor:db-refactor`).
- Lambda linux/amd64 Docker image build: passed (`service-monitor-lambda:db-refactor`).
- Fresh Alembic upgrade and schema check: passed in isolated PostgreSQL.
- Local API/Lambda runtime smoke verification: passed.

Build/test logs were kept in `/tmp/service-monitor-*.log`; local verification
images remain available. No images were published.

Additional regression coverage checks lifecycle cancellation, independent
sessions, implicit rollback on session close, migration metadata compatibility,
filtered pagination beyond the last page, and suppressed notifications when
flush or commit fails. Existing constraint, failed-transaction recovery, API,
background-job, logging, and graceful-shutdown tests are retained.

Docker smoke verification uses a new isolated temporary PostgreSQL container,
with disposable storage, and removes only containers/network created for the
check. It runs fresh migrations and `alembic check`, starts the API, checks both
health probes, creates a service pointing at the local API, and uses the existing
local scheduler for three Lambda Runtime Emulator invocations. It verifies three
distinct persisted runs, each with one healthy result, then checks graceful API
shutdown. No real AWS resources or existing database records are involved.

## Limitations and commit message

The query implementation intentionally targets PostgreSQL and the project's
existing SQLAlchemy 2.1 requirement. Concurrency coordination remains
process-local and notifications still have no durable outbox; those are existing
architectural limitations. No load benchmark or live AWS deployment was performed.
No changes were committed or pushed during this refactor.

Recommended commit message:

```text
refactor: simplify SQLAlchemy repositories and database lifecycle
```
