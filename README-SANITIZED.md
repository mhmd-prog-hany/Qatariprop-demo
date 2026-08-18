# Sanitized Distribution Report

This copy was prepared for public sharing. Supply your own credentials before running or deploying it.

## Files modified

- `.env`
- `.env.example`
- `docker-compose.yml`
- `infrastructure/config/settings.py`
- `infrastructure/ops/backup.py`
- `tests/conftest.py`
- `README-SANITIZED.md` (added)

## Files removed

- Git repository metadata: `.git/`
- Local assistant configuration: `.claude/`
- Python artifacts: all `__pycache__/`, `*.pyc`, `.pytest_cache/`, and `.ruff_cache/`
- Node dependencies: `web-ui-shadcn/node_modules/`
- Generated build output: `desktop/build/`
- Runtime logs: `logs/qatariprop.log`

No source files, manifests, lock files, deployment definitions, assets, or documentation were removed.

## Secrets sanitized

- PostgreSQL connection credentials and passwords
- JWT signing secret
- Session signing secret
- Application encryption key
- Payment gateway credentials and webhook secrets
- WhatsApp access token
- SMTP credentials
- Redis and Grafana passwords
- Sentry DSN
- OpenAI API key
- Backup encryption key
- Stripe and Paddle credentials
- QuickBooks, Xero, Google, Azure, and OIDC client credentials
- CSRF secret

## Placeholder values inserted

Placeholders use descriptive values such as `YOUR_DATABASE_URL_HERE`, `YOUR_POSTGRES_PASSWORD_HERE`, `YOUR_API_KEY_HERE`, `YOUR_ACCESS_TOKEN_HERE`, and `YOUR_SECRET_HERE`, with provider-specific names where useful.

## Manual configuration required

Copy `.env.example` to `.env`, replace every `YOUR_*_HERE` value applicable to your deployment, and generate unique high-entropy values for all signing and encryption secrets. Do not deploy with placeholder values. Optional integrations may be disabled when their credentials are not configured.

## Environment variables to provide

Required core values:

- `DATABASE_URL`, `POSTGRES_PASSWORD`
- `JWT_SECRET_KEY`, `SESSION_SECRET_KEY`, `ENCRYPTION_KEY`, `CSRF_SECRET`

Provide when the related feature is enabled:

- `HYPERPAY_ACCESS_TOKEN`, `HYPERPAY_CREDIT_CARD_ENTITY_ID`
- `TAP_SECRET_KEY`, `TAP_PUBLIC_KEY`
- `QPAY_USERNAME`, `QPAY_PASSWORD`, `QPAY_WEBHOOK_SECRET`
- `WHATSAPP_API_TOKEN`
- `SMTP_USERNAME`, `SMTP_PASSWORD`
- `REDIS_PASSWORD`, `SENTRY_DSN`, `GRAFANA_PASSWORD`
- `OPENAI_API_KEY`, `BACKUP_ENCRYPTION_KEY`
- `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY`, `STRIPE_WEBHOOK_SECRET`
- `PADDLE_VENDOR_ID`, `PADDLE_API_KEY`
- `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`
- `XERO_CLIENT_ID`, `XERO_CLIENT_SECRET`
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
- `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`
- `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`

## Intentionally excluded

Version-control history and local tool configuration were excluded because they are not required to build or run the project and may contain workstation-specific or historical confidential data. Generated caches, dependencies, build products, and logs were excluded as requested; regenerate them using the project manifests and build scripts.
