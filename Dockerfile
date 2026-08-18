# ============================================================
# QatariProp — Production-Grade Multi-Stage Dockerfile
# ============================================================

# ── Stage 1: dependency builder ─────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /build

# System deps for building wheels (psycopg2, cryptography)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libffi-dev \
    libssl-dev \
    && rm -rf /var/lib/apt/lists/*

# Install pip dependencies into a local prefix
COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install --prefix=/install --no-cache-dir psycopg2-binary && \
    pip install --prefix=/install --no-cache-dir -r requirements.txt

# ── Stage 2: production runtime ─────────────────────────────
FROM python:3.11-slim AS production

# Security: non-root user
RUN addgroup --system --gid 1001 qatariprop && \
    adduser  --system --uid 1001 --ingroup qatariprop --no-create-home qatariprop

WORKDIR /app

# Runtime libs only
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libglib2.0-0 \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libharfbuzz-subset0 \
    libcairo2 \
    libgdk-pixbuf-2.0-0 \
    shared-mime-info \
    fonts-dejavu-core \
    fonts-noto-core \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy wheels from builder
COPY --from=builder /install /usr/local

# Copy application code (owned by app user)
COPY --chown=qatariprop:qatariprop . .

# Create runtime directories
RUN mkdir -p logs uploads reports && \
    chown -R qatariprop:qatariprop logs uploads reports

# Environment defaults (override via .env / compose)
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    APP_ENV=production \
    PORT=8000

USER qatariprop

EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
  CMD curl -fsS http://localhost:${PORT}/health || exit 1

# Start web server
CMD ["sh", "-c", "python -m alembic upgrade head && uvicorn web_main_enterprise:app --host 0.0.0.0 --port ${PORT} --workers 2"]

# ── Stage 3: development (hot-reload) ───────────────────────
FROM production AS development

USER root
RUN pip install --no-cache-dir watchfiles pytest pytest-asyncio httpx

ENV APP_ENV=development

USER qatariprop

CMD ["uvicorn", "web_main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
