"""
tests/conftest.py
~~~~~~~~~~~~~~~~~~
Test configuration for QatariProp.

Uses a dedicated PostgreSQL test database (qatariprop_test).
All tests run inside transactions that are rolled back after each test
to keep the database clean — fast and safe.

Requirements:
  - PostgreSQL running with DATABASE_URL env var set
  - Or: docker compose up -d postgres (then run tests)
"""
from __future__ import annotations

import os
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session

from infrastructure.database.base import Base
from infrastructure.multitenancy.context import TenantContext, set_tenant_context, clear_tenant_context
from domain.models.enums import UserRole

# Use a dedicated test database — never the production one
_DEFAULT_TEST_URL = os.environ.get(
    "TEST_DATABASE_URL",
    os.environ.get("DATABASE_URL", "").replace("/qatariprop", "/qatariprop_test")
)
if not _DEFAULT_TEST_URL or "sqlite" in _DEFAULT_TEST_URL:
    _DEFAULT_TEST_URL = "postgresql+psycopg2://qatariprop:YOUR_DATABASE_PASSWORD_HERE@localhost:5432/qatariprop_test"

TEST_DATABASE_URL = _DEFAULT_TEST_URL


@pytest.fixture(scope="session")
def pg_engine():
    """Session-scoped engine pointing at the test PostgreSQL database."""
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={
            "connect_timeout": 10,
            "application_name": "QatariProp-Tests",
        },
        echo=False,
    )
    # Create all tables once for the test session
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def db_session(pg_engine) -> Session:
    """
    Function-scoped session wrapped in a savepoint.

    Each test gets a fresh savepoint that is rolled back on teardown,
    keeping the database clean without recreating tables.
    """
    connection = pg_engine.connect()
    transaction = connection.begin()
    SessionLocal = sessionmaker(bind=connection, expire_on_commit=False)
    session = SessionLocal()

    # Nested savepoint so test code can commit internally
    session.begin_nested()

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture()
def admin_context():
    """Set up an admin TenantContext (bypasses all tenant filters)."""
    ctx = TenantContext(
        owner_id=1,
        user_id=1,
        username="test_admin",
        role=UserRole.ADMIN,
        is_admin=True,
    )
    set_tenant_context(ctx)
    yield ctx
    clear_tenant_context()


@pytest.fixture()
def owner_context():
    """Set up an owner TenantContext (tenant-filtered)."""
    ctx = TenantContext(
        owner_id=42,
        user_id=42,
        username="test_owner",
        role=UserRole.OWNER,
        is_admin=False,
    )
    set_tenant_context(ctx)
    yield ctx
    clear_tenant_context()


# 
# Redis Fixture
# 
import redis as redis_lib

_DEFAULT_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/1")

# Auto-skip any test requiring Redis when it's not available
def _redis_available() -> bool:
    try:
        r = redis_lib.from_url(_DEFAULT_REDIS_URL, socket_connect_timeout=2)
        r.ping()
        return True
    except Exception:
        return False

requires_redis = pytest.mark.skipif(
    not _redis_available(),
    reason="Redis not available — set REDIS_URL or run: docker compose up -d redis",
)

requires_db = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL"),
    reason="PostgreSQL not available — set DATABASE_URL or run: docker compose up -d postgres",
)


@pytest.fixture(scope="session")
def redis_client():
    """
    Session-scoped Redis client using database 1 (test isolation).
    Each test should call redis_client.flushdb() at the start if it needs a clean slate,
    or rely on the auto-flush in the teardown below.
    """
    client = redis_lib.from_url(_DEFAULT_REDIS_URL, decode_responses=True)
    yield client
    # Clean up test keys after the whole test session
    client.flushdb()
    client.close()


@pytest.fixture()
def clean_redis(redis_client):
    """Flush test Redis DB before each test that uses this fixture."""
    redis_client.flushdb()
    yield redis_client
    redis_client.flushdb()


# 
# FastAPI TestClient Fixture
# 
from fastapi.testclient import TestClient
from unittest.mock import patch


@pytest.fixture(scope="session")
def app_client(pg_engine):
    """
    Session-scoped FastAPI TestClient.

    Patches the SQLAlchemy engine so the app uses the test database instead
    of the production one configured in .env.
    The client is authenticated as a superuser by default.
    """
    # Import the app lazily to avoid triggering startup before fixtures are ready
    from web_main import app

    with patch("infrastructure.database.base.get_engine", return_value=pg_engine):
        with TestClient(app, raise_server_exceptions=True) as client:
            yield client


@pytest.fixture()
def auth_headers(app_client) -> dict[str, str]:
    """
    Obtain a valid JWT token for the test admin user and return it as
    Authorization headers ready to be passed to app_client requests.

    Usage::
        def test_something(app_client, auth_headers):
            resp = app_client.get("/api/v1/properties/", headers=auth_headers)
    """
    resp = app_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    if resp.status_code == 200:
        token = resp.json().get("access_token", "")
        return {"Authorization": f"Bearer {token}"}
    # Fallback: return empty headers (test will fail at 401 — intentional)
    return {}


# 
# Factory helpers — create common domain objects for tests
# 

@pytest.fixture()
def make_property(db_session, admin_context):
    """
    Factory fixture that inserts a minimal Property and returns it.

    Usage::
        def test_something(make_property):
            prop = make_property(name="Tower A", city="Doha")
    """
    from domain.models.property import Property

    created = []

    def _factory(**kwargs):
        defaults = dict(
            owner_id=admin_context.owner_id,
            name="Test Property",
            name_ar="عقار تجريبي",
            city="Doha",
            property_type="apartment",
            total_units=10,
            status="active",
        )
        defaults.update(kwargs)
        prop = Property(**defaults)
        db_session.add(prop)
        db_session.flush()
        created.append(prop)
        return prop

    yield _factory

    # Cleanup handled by db_session transaction rollback


@pytest.fixture()
def make_tenant(db_session, admin_context):
    """Factory fixture for Tenant objects."""
    from domain.models.tenant import Tenant

    def _factory(**kwargs):
        defaults = dict(
            owner_id=admin_context.owner_id,
            full_name="Test Tenant",
            full_name_ar="مستأجر تجريبي",
            email="tenant@test.example",
            phone="+97412345678",
            nationality="QA",
            status="active",
        )
        defaults.update(kwargs)
        tenant = Tenant(**defaults)
        db_session.add(tenant)
        db_session.flush()
        return tenant

    yield _factory


# 
# Repository fixtures — used by unit tests in tests/unit/infrastructure/
# 

@pytest.fixture()
def user_repo(db_session):
    from infrastructure.database.repositories.user_repository import UserRepository
    return UserRepository(db_session)


@pytest.fixture()
def property_repo(db_session):
    from infrastructure.database.repositories.property_repository import PropertyRepository
    return PropertyRepository(db_session)


@pytest.fixture()
def tenant_repo(db_session):
    from infrastructure.database.repositories.tenant_repository import TenantRepository
    return TenantRepository(db_session)


@pytest.fixture()
def payment_repo(db_session):
    from infrastructure.database.repositories.payment_repository import PaymentRepository
    return PaymentRepository(db_session)


@pytest.fixture()
def contract_repo(db_session):
    from infrastructure.database.repositories.contract_repository import ContractRepository
    return ContractRepository(db_session)


# 
# Service fixtures — used by unit tests in tests/unit/application/
# 

@pytest.fixture()
def auth_service(user_repo):
    from application.services.auth_service import AuthService
    return AuthService(user_repo)


@pytest.fixture()
def property_service(property_repo):
    from application.services.property_service import PropertyService
    return PropertyService(property_repo)
