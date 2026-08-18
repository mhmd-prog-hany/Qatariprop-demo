"""
infrastructure/upload_security/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
QatariProp Enterprise Upload Security Subsystem — Phase 2.

Public API — import everything you need from here:

    from infrastructure.upload_security import (
        UploadSecurityPipeline,
        UploadSecurityResult,
        UploadSecurityConfig,
        UploadSecurityError,
        UploadPolicyViolation,
    )

Architecture

  UploadSecurityPipeline
       MimeValidator        (libmagic deep inspection)
       ExtensionPolicyEngine (configurable whitelist)
       SizeGovernor         (per-category limits)
       VirusScanner         (ClamAV abstraction)
       SecurityAuditLogger  (structured security events)

Every component is independently testable and the pipeline is
assembled once at application startup via DI.
"""

from .config import UploadSecurityConfig
from .errors import UploadPolicyViolation, UploadSecurityError
from .pipeline import UploadSecurityPipeline, UploadSecurityResult

__all__ = [
    "UploadSecurityConfig",
    "UploadPolicyViolation",
    "UploadSecurityError",
    "UploadSecurityPipeline",
    "UploadSecurityResult",
]
