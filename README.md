# QatariProp

A multi-tenant property management platform built for the Qatari and Gulf real estate market. QatariProp covers the full lifecycle of property operations — from lease management and rent collection to maintenance workflows, tenant portals, and enterprise-grade reporting — deployed as a web application, desktop client, and mobile app from a single Python codebase.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Features](#features)
- [Technology Stack](#technology-stack)
- [Prerequisites](#prerequisites)
- [Getting Started](#getting-started)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [Database Migrations](#database-migrations)
- [Testing](#testing)
- [Docker](#docker)
- [Monitoring](#monitoring)
- [Project Structure](#project-structure)
- [API Reference](#api-reference)
- [Contributing](#contributing)

---

## Overview

QatariProp is designed for property management companies operating in Qatar and the broader Gulf region. It ships with first-class Arabic language support, QAR as the default currency, QPay/HyperPay/Tap payment gateway integrations, and Gulf-specific VAT and accounting rules built into the core.

The platform is multi-tenant by default. Each organisation's data is fully isolated at the database query layer, and the application will refuse to start if the tenant isolation configuration is insecure.

---

## Architecture

QatariProp follows a layered, domain-driven design:

```
presentation/       HTTP routers, Jinja2 templates, REST API (v1), mobile API
application/        Use cases and application services
domain/             Entities, value objects, domain events, enums
infrastructure/     Database (SQLAlchemy + Alembic), Redis, observability, rate limiting
integrations/       Payment gateways, accounting adapters (QuickBooks, Xero, Gulf Ledger)
identity/           Authentication, SSO, session management
services/           Cross-cutting services (PDF generation, etc.)
mobile/             React Native client (TypeScript)
desktop/            Electron wrapper with embedded Python backend
```

The entry point for development is `web_main.py`. The production entry point is `web_main_enterprise.py`, which layers Phase 3–15 capabilities (rate limiting, Prometheus metrics, Sentry, Redis caching, APScheduler jobs, accounting integrations, SSO, and enterprise health checks) on top of the base application without modifying it.

---

## Features

**Core Property Management**
- Property and unit management with full document storage
- Lease and contract lifecycle (draft, active, renewal, termination)
- Tenant and owner portals with self-service access
- Rent scheduling, payment tracking, and automated reminders
- Expense management and financial reporting

**Maintenance Operations**
- Work order creation, assignment, and tracking
- Vendor management and cost recording
- Smart property / IoT integration hooks

**Financial**
- Multi-currency support with QAR as the default
- Gulf VAT engine with revenue recognition rules
- Stripe subscription billing for SaaS plan management
- Payment gateway adapters: QPay (native Qatar), HyperPay, Tap
- Accounting integrations: QuickBooks, Xero, Gulf Ledger

**Enterprise**
- Multi-tenant architecture with strict data isolation
- Single Sign-On (SSO) via corporate identity providers
- White-label support per tenant
- Role-based access control with audit logging
- API platform with per-key rate limiting and usage analytics
- Commission management for agents
- AI-assisted property valuation and CRM

**Operations**
- Prometheus metrics endpoint and Grafana dashboards
- Sentry error tracking
- Redis-backed caching and rate limiting
- APScheduler background jobs
- Health check endpoints for load balancers
- Structured JSON logging

**Clients**
- Responsive web UI built with Tailwind CSS and a shadcn component library
- Progressive Web App (PWA) with service worker
- React Native mobile app (iOS and Android) with offline sync and push notifications
- Electron desktop app with a bundled Python backend (Windows/macOS)

---

## Technology Stack

| Layer | Technology |
|---|---|
| Language | Python 3.11+ |
| Web framework | FastAPI + Uvicorn |
| ORM | SQLAlchemy 2.0 |
| Migrations | Alembic |
| Database | PostgreSQL 16 |
| Cache / Rate limiting | Redis 7 |
| Background jobs | APScheduler |
| Validation | Pydantic v2 |
| Authentication | python-jose (JWT) + Starlette sessions |
| PDF generation | WeasyPrint + fpdf2 |
| Observability | Prometheus, Grafana, Sentry |
| CSS | Tailwind CSS + PostCSS |
| Mobile | React Native (TypeScript) |
| Desktop | Electron + PyInstaller |
| Containerisation | Docker + Docker Compose |

---

## Prerequisites

- Python 3.11 or higher
- PostgreSQL 16
- Redis 7
- Node.js 18+ (for the CSS pipeline and mobile client)
- Docker and Docker Compose (recommended for local development)

---

## Getting Started

### 1. Clone the repository

```bash
git clone <repository-url>
cd qatariprop_saas
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Open `.env` and set the required values. At minimum, the following three secret keys must be set before the application will start:

```bash
# Generate a secure random value for each key
python -c "import secrets; print(secrets.token_hex(32))"

JWT_SECRET_KEY=<generated-value>
SESSION_SECRET_KEY=<generated-value>
ENCRYPTION_KEY=<generated-value>
```

Each key must be at least 32 characters, unique from the other two, and not match any known placeholder. The application enforces this at startup.

### 3. Install Python dependencies

```bash
pip install -r requirements.txt

# For development (adds testing and linting tools)
pip install -r requirements-dev.txt
```

Alternatively, use the Makefile shortcuts:

```bash
make install        # production dependencies only
make install-dev    # production + development dependencies
```

---

## Configuration

All configuration is driven by environment variables. See `.env.example` for the full reference. Key variables are listed below.

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | Yes | — | PostgreSQL connection string |
| `JWT_SECRET_KEY` | Yes | — | Signs API Bearer tokens |
| `SESSION_SECRET_KEY` | Yes | — | Signs web session cookies |
| `ENCRYPTION_KEY` | Yes | — | Encrypts sensitive data at rest |
| `APP_ENV` | No | `development` | `development` or `production` |
| `APP_LANG` | No | `ar` | Default UI language (`ar` or `en`) |
| `DEFAULT_CURRENCY` | No | `QAR` | Displayed currency |
| `ADMIN_BYPASS_TENANT_FILTER` | No | `false` | Cross-tenant admin access (non-production only) |
| `REDIS_URL` | No | `redis://localhost:6379` | Redis connection string |
| `SENTRY_DSN` | No | — | Sentry error tracking DSN |

Payment gateway variables (HyperPay, Tap, QPay, Stripe) and accounting integration variables (QuickBooks, Xero) are documented in `.env.example`.

---

## Running the Application

### Development (hot-reload)

Requires PostgreSQL and Redis running locally or via Docker.

```bash
make run
# or directly:
uvicorn web_main:app --host 0.0.0.0 --port 8000 --reload
```

### Production

```bash
make run-prod
# or directly:
python -m alembic upgrade head
uvicorn web_main_enterprise:app --host 0.0.0.0 --port 8000 --workers 4
```

The enterprise entry point activates rate limiting, Prometheus metrics, Sentry, Redis caching, background jobs, and all Phase 12–15 enterprise extensions on top of the base application.

### CLI

```bash
make run-cli
# or:
python main.py
```

---

## Database Migrations

QatariProp uses Alembic for schema migrations. All migration files live under `infrastructure/database/migrations/`.

```bash
# Apply all pending migrations
make migrate

# Create a new migration (autogenerate from model changes)
make migrate-create name="describe_the_change"

# Roll back the last migration
make migrate-down

# Show migration history
make migrate-history
```

To initialise a fresh database and apply the base seed data:

```bash
make db-init
make db-seed
```

---

## Testing

```bash
# Run all tests
make test

# Unit tests only
make test-unit

# Integration tests only
make test-integration

# Generate coverage report
make test-cov
```

Tests require a running PostgreSQL instance. Configure `DATABASE_URL` in your `.env` or use the test-specific compose file:

```bash
docker compose -f docker-compose.test.yml up -d
make test
```

---

## Docker

Docker Compose is the recommended way to run the full stack locally.

```bash
# Start the application and database
make docker-up

# Include pgAdmin on port 5050
make docker-up-tools

# Include Prometheus and Grafana (see Monitoring section)
docker compose --profile monitoring up -d

# Tear down (preserves volumes)
make docker-down

# Tear down and delete all data volumes
make docker-down-v

# Rebuild images after dependency changes
make docker-build

# Open a shell inside the running app container
make docker-shell
```

The compose file exposes the following ports by default:

| Service | Port |
|---|---|
| Application | 8000 |
| PostgreSQL | 5432 |
| Redis | 6379 |
| pgAdmin | 5050 |
| Prometheus | 9090 |
| Grafana | 3000 |

---

## Monitoring

Activate the monitoring profile to start Prometheus and Grafana alongside the application:

```bash
docker compose --profile monitoring up -d
```

- Prometheus scrapes the `/metrics` endpoint on the application.
- Grafana is pre-configured with dashboards for request rates, latency, error rates, and background job health.
- Sentry captures unhandled exceptions when `SENTRY_DSN` is set.

The application also exposes:
- `GET /health` — basic liveness check used by Docker and load balancers
- `GET /metrics` — Prometheus-format metrics (requires the enterprise entry point)
- `GET /admin/jobs` — APScheduler job status
- `GET /admin/cache` — Redis cache status

---

## Project Structure

```
qatariprop_saas/
├── web_main.py                  # Base application entry point
├── web_main_enterprise.py       # Enterprise entry point (Phase 3-15)
├── main.py                      # CLI entry point
├── requirements.txt
├── requirements-dev.txt
├── docker-compose.yml
├── docker-compose.prod.yml
├── docker-compose.test.yml
├── Dockerfile
├── Makefile
├── alembic.ini
│
├── domain/                      # Core domain models and value objects
│   ├── models/                  # Property, Tenant, Contract, Payment, etc.
│   ├── value_objects/           # Money, Address
│   └── events/
│
├── application/                 # Application use cases
│
├── infrastructure/              # Database, cache, observability
│   ├── database/
│   │   ├── repositories/
│   │   └── migrations/
│   ├── cache/                   # Redis client
│   ├── observability/           # Prometheus middleware, Sentry
│   └── rate_limiting/
│
├── presentation/
│   └── web/
│       ├── routers/             # FastAPI routers (web + API v1)
│       │   ├── api_v1/          # REST API for mobile clients
│       │   └── enterprise/      # SSO, accounting, white-label, etc.
│       └── static/              # Built CSS, JS, PWA manifest
│
├── integrations/
│   ├── accounting/              # QuickBooks, Xero, Gulf Ledger
│   └── payments/                # QPay, HyperPay, Tap, Stripe
│
├── identity/                    # Auth, SSO
├── services/                    # PDF, cross-cutting services
├── mobile/                      # React Native app
├── desktop/                     # Electron desktop wrapper
├── monitoring/                  # Prometheus and Grafana config
├── scripts/                     # DB init, seed, and utility scripts
└── tests/
```

---

## API Reference

The REST API is versioned under `/api/v1/`. Interactive documentation is available at:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

Authentication uses Bearer tokens issued via `POST /api/v1/auth/login`. Include the token in the `Authorization` header for all protected endpoints.

---

## Contributing

1. Fork the repository and create a feature branch from `main`.
2. Install development dependencies: `make install-dev`.
3. Make your changes and add tests.
4. Run the full check suite before opening a pull request:

```bash
make check   # runs lint, format-check, and typecheck
make test
```

5. Keep commits focused and write clear commit messages.
6. Open a pull request with a description of what changed and why.

All code must pass `ruff` linting and `pyright` type checking (configured in `ruff.toml`). The CI pipeline runs these checks automatically on every pull request.
