.DEFAULT_GOAL := help

UV ?= uv
PNPM ?= pnpm
DOCKER ?= docker

BACKEND_IMAGE ?= service-monitor:local
FRONTEND_IMAGE ?= service-monitor-frontend:local
LAMBDA_IMAGE ?= python-service-monitor-lambda:local
LAMBDA_PLATFORM ?= linux/amd64
PYTEST_ARGS ?=
FRONTEND_TEST_ARGS ?=

# Matches docker-compose.test.yml; never use the application database for tests.
TEST_DATABASE_URL ?= postgresql+psycopg://monitor_test:monitor_test_password@localhost:5433/service_monitor_test
TEST_ENV = DATABASE_URL="$(TEST_DATABASE_URL)" TEST_DATABASE_URL="$(TEST_DATABASE_URL)" MONITORING_ENABLED=false NOTIFICATIONS_ENABLED=false DISCORD_WEBHOOK_URL= LOG_FORMAT=text

.PHONY: help frontend-dev docker-build docker-backend docker-frontend lambda-build backend-dev test coverage frontend-test test-db

help:
	@printf '%s\n' \
	  'Run these commands from the repository root:' \
	  '' \
	  '  make frontend-dev   Start Vite at http://127.0.0.1:5173' \
	  '  make docker-build   Build backend and frontend Docker images locally' \
	  '  make lambda-build   Build and load the local Lambda image (linux/amd64)' \
	  '  make backend-dev    Start FastAPI with automatic reload' \
	  '  make test           Start the isolated test database and run all pytest tests' \
	  '  make coverage       Run all pytest tests with reports and the 95% coverage gate' \
	  '  make frontend-test  Run Vitest once' \
	  '' \
	  'Additional targets: docker-backend, docker-frontend, test-db' \
	  'Example: make test PYTEST_ARGS="-k services -v"'

frontend-dev:
	cd frontend && $(PNPM) dev

docker-build: docker-backend docker-frontend

docker-backend:
	$(DOCKER) build -f Dockerfile -t "$(BACKEND_IMAGE)" .

docker-frontend:
	$(DOCKER) build -f frontend/Dockerfile -t "$(FRONTEND_IMAGE)" frontend

lambda-build:
	$(DOCKER) buildx build --platform "$(LAMBDA_PLATFORM)" --provenance=false --load -f Dockerfile.lambda -t "$(LAMBDA_IMAGE)" .

backend-dev:
	API_RELOAD=true $(UV) run --locked service-monitor-api

test-db:
	$(DOCKER) compose -p service-monitor-test -f docker-compose.test.yml up -d --wait

test: test-db
	$(TEST_ENV) $(UV) run --locked pytest $(PYTEST_ARGS)

coverage: test-db
	$(TEST_ENV) $(UV) run --locked pytest $(PYTEST_ARGS) --cov=service_monitor --cov-report=term-missing --cov-report=xml --cov-report=html --cov-fail-under=95

frontend-test:
	cd frontend && $(PNPM) test $(FRONTEND_TEST_ARGS)
