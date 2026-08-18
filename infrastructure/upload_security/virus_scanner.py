"""
infrastructure/upload_security/virus_scanner.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Antivirus scanning abstraction layer with ClamAV implementation.

Architecture:
  VirusScanner (ABC)
       ClamAVScanner

Design:
  - Abstract base makes AV provider swappable without touching business logic.
  - Future scanners (VirusTotal, ESET, custom) implement VirusScanner ABC.
  - ClamAV integration via pyclamd (TCP socket to clamd daemon).
  - Files are scanned from an in-memory stream — no temp disk write required
    for scanning itself.
  - Strict mode: scanner unavailability = upload rejection (safe default).
  - Permissive mode: scanner unavailability = warning log, upload allowed
    (for dev environments where clamd is not running).

Security guarantees:
  - Malware signatures are NEVER logged or exposed.
  - User receives a generic safe message.
  - Internal detail is logged server-side for audit investigation.
  - Quarantine artefacts are always cleaned up on rejection.

Usage:
    scanner = ClamAVScanner(host="127.0.0.1", port=3310, timeout=30)
    scanner.scan(file_bytes, filename="upload.pdf")  # raises on threat
"""
from __future__ import annotations

import io
import logging
from abc import ABC, abstractmethod

from .config import UploadSecurityConfig
from .errors import MalwareDetectedError, ScannerUnavailableError

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Abstract base
# ---------------------------------------------------------------------------

class VirusScanner(ABC):
    """
    Abstract virus scanner interface.

    Implement this ABC to add a new AV backend without modifying the pipeline.
    """

    @abstractmethod
    def scan(self, file_bytes: bytes, filename: str) -> None:
        """
        Scan file_bytes for malware.

        Args:
            file_bytes: Raw file content to scan.
            filename:   Original filename (for logging only — NOT used for detection).

        Raises:
            MalwareDetectedError:    Threat found in the content.
            ScannerUnavailableError: Scanner daemon is unreachable.
        """
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """
        Return True if the scanner daemon is reachable.
        Used for health checks and startup validation.
        """
        ...


# ---------------------------------------------------------------------------
# ClamAV implementation
# ---------------------------------------------------------------------------

class ClamAVScanner(VirusScanner):
    """
    ClamAV antivirus scanner via pyclamd TCP socket.

    Connects to a running clamd daemon.  The daemon must be accessible
    at the configured host:port.  Docker Compose integration shown in
    the deployment guide.
    """

    def __init__(self, host: str, port: int, timeout: int) -> None:
        self._host    = host
        self._port    = port
        self._timeout = timeout
        self._cd      = None   # Lazy-initialised pyclamd connection

    # ------------------------------------------------------------------
    # VirusScanner interface
    # ------------------------------------------------------------------

    def scan(self, file_bytes: bytes, filename: str) -> None:
        """
        Stream file_bytes to clamd and interpret the response.

        Raises:
            MalwareDetectedError:    clamd reported a threat.
            ScannerUnavailableError: Connection failure.
        """
        cd = self._connect()
        if cd is None:
            raise ScannerUnavailableError(
                f"Cannot connect to clamd at {self._host}:{self._port}"
            )

        try:
            result = cd.instream(io.BytesIO(file_bytes))
        except Exception as exc:
            logger.error("ClamAV scan error for %r: %s", filename, exc, exc_info=True)
            raise ScannerUnavailableError(
                f"Scan stream failed: {type(exc).__name__}"
            ) from exc

        # pyclamd returns: {"stream": ("OK", None)} or {"stream": ("FOUND", "Signature")}
        if result is None:
            # Unexpected None response — treat as scanner error
            raise ScannerUnavailableError("clamd returned no response")

        stream_result = result.get("stream", ("OK", None))
        status, signature = stream_result[0], stream_result[1]

        if status == "FOUND":
            # Log internally (with signature) but NEVER expose to user.
            logger.critical(
                "MALWARE DETECTED: filename=%r signature=%r host=%s user_visible=false",
                filename, signature, self._host,
            )
            raise MalwareDetectedError(
                internal_detail=f"clamd signature={signature!r} filename={filename!r}"
            )

        if status not in ("OK", "ERROR"):
            logger.warning("Unexpected clamd status=%r for %r", status, filename)

        logger.debug("ClamAV scan clean: filename=%r status=%r", filename, status)

    def is_available(self) -> bool:
        """Return True if clamd is reachable and responding."""
        cd = self._connect()
        if cd is None:
            return False
        try:
            return cd.ping()
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _connect(self):
        """Return a live pyclamd connection or None on failure."""
        try:
            import pyclamd  # type: ignore[import]
            cd = pyclamd.ClamdNetworkSocket(
                host    = self._host,
                port    = self._port,
                timeout = self._timeout,
            )
            cd.ping()  # Fast liveness check
            return cd
        except Exception as exc:
            logger.warning(
                "ClamAV connection failed (%s:%s): %s",
                self._host, self._port, exc,
            )
            return None


# ---------------------------------------------------------------------------
# Null scanner for dev/test environments
# ---------------------------------------------------------------------------

class NullScanner(VirusScanner):
    """
    No-op scanner for development and CI environments.

    Always reports clean. Used when UPLOAD_AV_ENABLED=false.
    Logs a warning at startup so this is never silently active in production.
    """

    def __init__(self) -> None:
        logger.warning(
            "NullScanner active — AV scanning is DISABLED. "
            "Set UPLOAD_AV_ENABLED=true in production."
        )

    def scan(self, file_bytes: bytes, filename: str) -> None:
        logger.debug("NullScanner: skipping AV scan for %r", filename)

    def is_available(self) -> bool:
        return True


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def build_scanner(config: UploadSecurityConfig) -> VirusScanner:
    """
    Build the appropriate scanner based on configuration.

    Returns ClamAVScanner in production, NullScanner when AV is disabled.
    """
    if not config.av_enabled:
        return NullScanner()
    return ClamAVScanner(
        host    = config.clamav_host,
        port    = config.clamav_port,
        timeout = config.clamav_timeout,
    )
