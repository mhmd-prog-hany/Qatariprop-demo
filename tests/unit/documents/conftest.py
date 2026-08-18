"""
Standalone conftest for document unit tests.
No database or external services needed.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../..'))

import pytest


@pytest.fixture(autouse=True)
def _tenant_context():
    """
    application/services/document_service.py calls require_tenant_context()
    on every operation (multitenancy enforcement). These are unit tests
    against a mocked repository with no real web request/session, so
    nothing sets that context — establish a minimal one here so the
    service layer behaves the way it would behind an authenticated
    request, and clear it after each test so contexts don't leak across
    tests.
    """
    from infrastructure.multitenancy.context import (
        set_tenant_context,
        clear_tenant_context,
        TenantContext,
    )

    set_tenant_context(TenantContext(
        owner_id=42,
        user_id=42,
        username="test_owner",
        role="owner",
    ))
    try:
        yield
    finally:
        clear_tenant_context()


@pytest.fixture(autouse=True)
def _no_real_clamav_dependency():
    """
    These are pure unit tests for LocalFileSystemStorage / DocumentService
    and were never meant to require a live ClamAV daemon (see module
    docstring above). The upload_security pipeline defaults to strict
    mode — reject when the scanner is unreachable — which is the right
    production default but breaks these tests in any environment without
    ClamAV running (e.g. this sandbox, most local dev setups).

    Scanner behaviour itself is already covered with a mocked ClamAV in
    tests/unit/upload_security/test_upload_security.py, so here we just
    reset the pipeline singleton with AV disabled for the duration of
    each test, then restore whatever was there before.
    """
    from infrastructure.upload_security import pipeline as _pipeline_mod
    from infrastructure.upload_security.config import UploadSecurityConfig

    previous = _pipeline_mod._pipeline_singleton
    test_config = UploadSecurityConfig.from_env()
    test_config = test_config.__class__(
        **{**test_config.__dict__, "av_enabled": False}
    )
    _pipeline_mod._pipeline_singleton = _pipeline_mod.build_upload_security_pipeline(test_config)
    try:
        yield
    finally:
        _pipeline_mod._pipeline_singleton = previous
