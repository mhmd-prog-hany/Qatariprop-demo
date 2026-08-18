# ============================================================
# QatariProp v2.0 — Developer Task Runner
# PostgreSQL + Multi-Tenant
# ============================================================
.DEFAULT_GOAL := help
.PHONY: help install install-dev run run-web run-cli \
        docker-up docker-up-tools docker-down docker-down-v \
        docker-logs docker-build docker-shell docker-db-shell docker-reset \
        migrate migrate-create migrate-down migrate-history \
        db-init db-seed db-seed-minimal db-reset db-shell \
        test test-unit test-integration test-cov \
        lint lint-fix format format-check typecheck check \
        env-setup logs clean clean-all version pg-status

PYTHON  := python3
PIP     := pip3
APP     := web_main:app
PORT    := 8000

BOLD  := $(shell tput bold 2>/dev/null)
RESET := $(shell tput sgr0 2>/dev/null)
GREEN := $(shell tput setaf 2 2>/dev/null)
CYAN  := $(shell tput setaf 6 2>/dev/null)
RED   := $(shell tput setaf 1 2>/dev/null)

help: ## Show this help
	@echo ""
	@echo "$(BOLD)QatariProp v2.0 — PostgreSQL Multi-Tenant$(RESET)"
	@echo "──────────────────────────────────────────────────"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "$(CYAN)%-22s$(RESET) %s\n", $$1, $$2}'
	@echo ""

# ── Install ───────────────────────────────────────────────────
install: ## Install production dependencies (includes psycopg2-binary)
	$(PIP) install -r requirements.txt

install-dev: ## Install all dependencies including dev tools
	$(PIP) install -r requirements.txt -r requirements-dev.txt

# ── Run ──────────────────────────────────────────────────────
run: run-web ## Alias for run-web

run-web: ## Start web server with hot-reload (requires PostgreSQL)
	@echo "$(CYAN)Starting QatariProp web server...$(RESET)"
	@echo "$(CYAN)Requires PostgreSQL at DATABASE_URL in .env$(RESET)"
	uvicorn $(APP) --host 0.0.0.0 --port $(PORT) --reload \
		--reload-dir . --log-level info

run-cli: ## Start the CLI application
	$(PYTHON) main.py

run-prod: ## Start production web server (4 workers, enterprise entry point)
	python -m alembic upgrade head
	uvicorn web_main_enterprise:app --host 0.0.0.0 --port $(PORT) --workers 4

# ── Docker ───────────────────────────────────────────────────
docker-build: ## Build Docker images
	docker compose build

docker-up: ## Start PostgreSQL + app (detached)
	docker compose up -d
	@echo ""
	@echo "$(GREEN)✓ Services started:$(RESET)"
	@echo "  App:      http://localhost:$(PORT)"
	@echo "  Postgres: localhost:5432"
	@echo ""
	@echo "$(CYAN)Run 'make docker-logs' to follow logs$(RESET)"

docker-up-tools: ## Start all services + pgAdmin at :5050
	docker compose --profile tools up -d
	@echo "$(GREEN)✓ pgAdmin: http://localhost:5050$(RESET)"

docker-down: ## Stop all services
	docker compose down

docker-down-v: ## Stop all services and destroy volumes (DESTRUCTIVE)
	@echo "$(RED)⚠ This destroys the PostgreSQL database volume!$(RESET)"
	docker compose down -v

docker-logs: ## Tail app logs
	docker compose logs -f app

docker-logs-db: ## Tail PostgreSQL logs
	docker compose logs -f postgres

docker-shell: ## Open shell in app container
	docker compose exec app bash

docker-db-shell: ## Open psql in PostgreSQL container
	docker compose exec postgres psql -U qatariprop -d qatariprop

docker-reset: ## Full reset: destroy volumes + rebuild + start
	$(MAKE) docker-down-v
	$(MAKE) docker-build
	$(MAKE) docker-up

# ── Database ──────────────────────────────────────────────────
migrate: ## Run all pending Alembic migrations
	@echo "$(CYAN)Running migrations against PostgreSQL...$(RESET)"
	alembic upgrade head

migrate-create: ## Create migration (usage: make migrate-create MSG="add owner_id")
	@test -n "$(MSG)" || (echo "$(RED)Usage: make migrate-create MSG='description'$(RESET)" && exit 1)
	alembic revision --autogenerate -m "$(MSG)"

migrate-down: ## Rollback one migration
	alembic downgrade -1

migrate-history: ## Show migration history
	alembic history --verbose

migrate-current: ## Show current revision
	alembic current

db-init: ## Initialize PostgreSQL schema (direct, no Alembic)
	@echo "$(CYAN)Initializing PostgreSQL schema...$(RESET)"
	$(PYTHON) -c "\
from infrastructure.database.base import init_db, check_db_connection; \
assert check_db_connection(), 'Cannot connect to PostgreSQL'; \
init_db(); \
print('✓ Schema ready')"

db-seed: ## Seed PostgreSQL with sample data
	@echo "$(CYAN)Seeding PostgreSQL...$(RESET)"
	$(PYTHON) scripts/seed_data.py

db-seed-minimal: ## Seed minimal data (admin user only)
	$(PYTHON) -c "from scripts.seed_data import run_seed; run_seed(minimal=True)"

db-reset: ## Clear and re-seed PostgreSQL (DESTRUCTIVE)
	$(PYTHON) -c "from scripts.seed_data import run_seed; run_seed(clear=True)"

db-shell: ## Open psql shell (reads DATABASE_URL from .env)
	@$(PYTHON) -c "\
from infrastructure.config.settings import get_settings; \
s = get_settings(); \
import subprocess, re; \
url = s.DATABASE_URL; \
print('Connecting to:', url[:40], '...'); \
subprocess.run(['psql', url])"

pg-status: ## Show PostgreSQL pool and connection status
	$(PYTHON) -c "\
from infrastructure.database.base import get_db_info, check_db_connection; \
ok = check_db_connection(); \
info = get_db_info(); \
print('PostgreSQL:', 'CONNECTED ✓' if ok else 'UNREACHABLE ✗'); \
[print(f'  {k}: {v}') for k, v in info.items()]"

# ── Testing ──────────────────────────────────────────────────
test: ## Run all tests
	pytest tests/ -v --tb=short

test-unit: ## Run unit tests only
	pytest tests/unit/ -v --tb=short

test-integration: ## Run integration tests (requires PostgreSQL)
	pytest tests/integration/ -v --tb=short

test-cov: ## Run tests with HTML coverage report
	pytest tests/ --cov=. --cov-report=term-missing --cov-report=html

# ── Code Quality ──────────────────────────────────────────────
lint: ## Lint with ruff
	ruff check .

lint-fix: ## Lint + auto-fix
	ruff check --fix .

format: ## Format code with ruff
	ruff format .

format-check: ## Check formatting
	ruff format --check .

typecheck: ## Type-check with mypy
	mypy . --ignore-missing-imports --no-strict-optional

check: lint format-check ## Run all quality checks

# ── Utilities ────────────────────────────────────────────────
env-setup: ## Copy .env.example → .env (if not exists)
	@test -f .env && echo ".env already exists" || \
		(cp .env.example .env && echo "$(GREEN)✓ .env created. Edit DATABASE_URL before starting.$(RESET)")

logs: ## Tail application log file
	tail -f logs/qatariprop.log

clean: ## Remove bytecode and caches
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage

clean-all: clean ## Clean + remove uploads and reports
	rm -rf uploads/ reports/

version: ## Show version info
	@$(PYTHON) -c "\
from infrastructure.config.settings import get_settings; \
s = get_settings(); \
print(f'QatariProp v{s.APP_VERSION} ({s.APP_ENV})'); \
print(f'Database: PostgreSQL'); \
print(f'URL: {s.DATABASE_URL[:40]}...')"

# ── Desktop Build (PyInstaller) ───────────────────────────────
# PyInstaller لا يدعم cross-compilation — كل أمر يجب تشغيله على المنصة المستهدفة.
# الـ CI/CD pipeline (ci.yml) يحل هذا تلقائياً عبر matrix على 3 runners مختلفة.

.PHONY: build-desktop build-desktop-deps clean-desktop

build-desktop-deps: ## Install PyInstaller and desktop build deps
	@echo "$(CYAN)Installing PyInstaller...$(RESET)"
	$(PIP) install pyinstaller
	@echo "$(GREEN)✓ PyInstaller ready$(RESET)"

build-desktop: build-desktop-deps ## Build desktop app for CURRENT OS only
	@echo "$(CYAN)Building desktop app for current OS...$(RESET)"
	@echo "$(CYAN)⚠️  Cross-compilation is NOT supported — run on each target OS separately$(RESET)"
	@# Build React frontend first if dist doesn't exist
	@if [ ! -d web-ui-shadcn/dist ]; then \
		echo "$(CYAN)Building frontend first...$(RESET)"; \
		cd web-ui-shadcn && npm ci && npm run build; \
	fi
	pyinstaller \
		--onedir \
		--name "QatariProp" \
		--add-data "web-ui-shadcn/dist:web-ui-shadcn/dist" \
		--add-data "presentation/templates:presentation/templates" \
		--add-data "presentation/static:presentation/static" \
		--hidden-import=psycopg2 \
		--hidden-import=uvicorn.logging \
		--hidden-import=uvicorn.loops.auto \
		--hidden-import=uvicorn.protocols.http.auto \
		--clean \
		web_main.py
	@echo "$(GREEN)✓ Build complete → dist/QatariProp/$(RESET)"

clean-desktop: ## Remove PyInstaller build artifacts
	rm -rf dist/ build/ *.spec

# ── CI / CD helpers ──────────────────────────────────────────
.PHONY: ci-test ci-lint ci-security

ci-test: ## Run all tests locally (requires PostgreSQL + Redis)
	pytest tests/ --tb=short -q \
		--cov=. \
		--cov-report=term-missing \
		--cov-report=html:reports/htmlcov

ci-lint: ## Run all linters (ruff + mypy + eslint + tsc)
	ruff check . && ruff format --check .
	mypy domain application infrastructure --ignore-missing-imports
	cd web-ui-shadcn && npm run lint && npx tsc --noEmit

ci-security: ## Run local security scan (bandit + pip-audit)
	bandit -r . --exclude ./tests,./web-ui-shadcn,./mobile,./desktop -f screen
	pip-audit -r requirements.txt

# ── Integration Test Environment ──────────────────────────────
.PHONY: test-env-up test-env-down test-integration-env test-all

test-env-up: ## Start PostgreSQL + Redis for integration tests (ports 5433 + 6380)
	@echo "$(CYAN)Starting test environment...$(RESET)"
	docker compose -f docker-compose.test.yml up -d --wait
	@echo "$(GREEN)✓ Test DB  → postgresql://qatariprop:test_password_local@localhost:5433/qatariprop_test$(RESET)"
	@echo "$(GREEN)✓ Test Redis → redis://localhost:6380/1$(RESET)"
	@# Run migrations against the test DB
	DATABASE_URL=postgresql://qatariprop:test_password_local@localhost:5433/qatariprop_test \
		alembic upgrade head
	@echo "$(GREEN)✓ Migrations applied$(RESET)"

test-env-down: ## Stop and remove the test environment
	docker compose -f docker-compose.test.yml down -v

test-integration-env: test-env-up ## Start test env, run integration tests, then tear down
	@echo "$(CYAN)Running integration tests...$(RESET)"
	DATABASE_URL=postgresql://qatariprop:test_password_local@localhost:5433/qatariprop_test \
	REDIS_URL=redis://localhost:6380/1 \
		pytest tests/integration tests/enterprise \
		-m "not slow" \
		--tb=short \
		-q \
		--junitxml=reports/junit-integration.xml \
		|| ($(MAKE) test-env-down && exit 1)
	$(MAKE) test-env-down

test-all: test-env-up ## Run ALL tests (unit + integration) with full environment
	DATABASE_URL=postgresql://qatariprop:test_password_local@localhost:5433/qatariprop_test \
	REDIS_URL=redis://localhost:6380/1 \
		pytest tests/ \
		--tb=short \
		-q \
		--cov=. \
		--cov-report=html:reports/htmlcov \
		--cov-report=term-missing \
		--junitxml=reports/junit-all.xml
	$(MAKE) test-env-down
	@echo "$(GREEN)✓ Full test report → reports/htmlcov/index.html$(RESET)"
