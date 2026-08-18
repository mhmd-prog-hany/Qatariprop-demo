"""
infrastructure/config/logging_config.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Logging configuration for QatariProp.
إعداد نظام السجلات.
"""

from __future__ import annotations

import logging
import logging.handlers
import sys

from infrastructure.config.settings import get_settings


def setup_logging() -> None:
    """
    Configure application-wide logging.

    Sets up:
    - Console handler with Rich formatting
    - Rotating file handler for persistent logs
    - Log level from settings

    إعداد نظام السجلات على مستوى التطبيق.
    """
    settings = get_settings()
    log_level = getattr(logging, settings.APP_LOG_LEVEL.upper(), logging.INFO)

    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Remove existing handlers
    root_logger.handlers.clear()

    # --- Console handler ---
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(log_level)
    console_formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    console_handler.setFormatter(console_formatter)

    # In production, only log WARNING+ to console
    if settings.is_production:
        console_handler.setLevel(logging.WARNING)

    root_logger.addHandler(console_handler)

    # --- File handler ---
    try:
        log_path = settings.get_log_path()
        file_handler = logging.handlers.RotatingFileHandler(
            filename=log_path,
            maxBytes=10 * 1024 * 1024,  # 10 MB
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(
            fmt="%(asctime)s [%(levelname)s] %(name)s %(funcName)s:%(lineno)d — %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)
    except Exception:
        pass  # If log file can't be created, just use console

    # Quiet noisy libraries
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.DEBUG if settings.DATABASE_ECHO else logging.WARNING
    )
    logging.getLogger("alembic").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
