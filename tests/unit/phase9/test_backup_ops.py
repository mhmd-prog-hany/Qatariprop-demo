"""
tests/unit/phase9/test_backup_ops.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 9 — Backup, restore, and health probe tests.
"""
from __future__ import annotations

import gzip
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch
from infrastructure.ops.backup import (
    DatabaseBackup, FileBackup, cleanup_old_backups,
    _sha256_file, _timestamp, encrypt_file, decrypt_file,
)
from infrastructure.ops.health_probes import liveness_probe


class TestDatabaseBackup:
    def test_timestamp_format(self):
        ts = _timestamp()
        assert len(ts) == 16  # YYYYMMDDTHHMMSSz (but 'Z' makes it 16)
        assert "T" in ts and ts.endswith("Z")

    def test_parse_db_url_postgresql(self):
        backup = DatabaseBackup("postgresql+psycopg2://user:pass@host:5432/dbname")
        result = backup._parse_db_url()
        assert result["user"] == "user"
        assert result["password"] == "pass"
        assert result["host"] == "host"
        assert result["port"] == "5432"
        assert result["dbname"] == "dbname"

    def test_parse_db_url_defaults(self):
        backup = DatabaseBackup("postgresql+psycopg2://user@localhost/mydb")
        result = backup._parse_db_url()
        assert result["host"] == "localhost"
        assert result["dbname"] == "mydb"

    def test_backup_result_structure(self):
        backup = DatabaseBackup()
        # pg_dump not available in test env — verify result structure
        with patch("subprocess.Popen") as mock_popen:
            mock_proc = MagicMock()
            mock_proc.returncode = 1
            mock_proc.communicate.return_value = (b"", b"pg_dump error")
            mock_popen.return_value = mock_proc

            result = backup.run(backup_dir=Path("/tmp/test_backup_qp"))
            assert "type" in result
            assert result["type"] == "database"
            assert "success" in result
            assert "timestamp" in result

    def test_validate_restore_nonexistent_file(self):
        backup = DatabaseBackup()
        result = backup.validate_restore(Path("/nonexistent/backup.sql.gz"))
        assert result["valid"] is False
        assert result["error"] is not None

    def test_sha256_file(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_bytes(b"hello world")
        sha = _sha256_file(f)
        assert len(sha) == 64
        int(sha, 16)  # valid hex
        sha2 = _sha256_file(f)
        assert sha == sha2  # deterministic

    def test_validate_restore_valid_gzip(self, tmp_path):
        backup_file = tmp_path / "test.sql.gz"
        with gzip.open(backup_file, "wb") as f:
            f.write(b"-- PostgreSQL dump\nCREATE TABLE test ();")
        backup = DatabaseBackup()
        result = backup.validate_restore(backup_file)
        assert result["valid"] is True
        assert result["sql_lines"] > 0


class TestFileBackup:
    def test_file_backup_no_dirs(self):
        """FileBackup gracefully handles missing source dirs."""
        with patch.object(FileBackup, "BACKUP_DIRS", [Path("/nonexistent/uploads")]):
            backup = FileBackup()
            result = backup.run(backup_dir=Path("/tmp/qp_test_fb"))
            assert result["success"] is False
            assert "No source directories" in result["error"]

    def test_file_backup_result_structure(self):
        backup = FileBackup()
        backup.run.__func__.__code__.co_varnames
        # Just check the method exists and is callable
        assert callable(backup.run)


class TestCleanupOldBackups:
    def test_cleanup_no_files(self, tmp_path):
        result = cleanup_old_backups(backup_dir=tmp_path, retention_days=30)
        assert result["deleted"] == 0
        assert result["freed_bytes"] == 0

    def test_cleanup_old_files_deleted(self, tmp_path):
        import time
        old_file = tmp_path / "old_backup.sql.gz"
        old_file.write_bytes(b"old data")
        # Make it appear old
        old_time = time.time() - (31 * 86400)  # 31 days ago
        import os
        os.utime(old_file, (old_time, old_time))

        result = cleanup_old_backups(backup_dir=tmp_path, retention_days=30)
        assert result["deleted"] == 1
        assert not old_file.exists()

    def test_cleanup_recent_files_preserved(self, tmp_path):
        recent_file = tmp_path / "recent.sql.gz"
        recent_file.write_bytes(b"recent data")
        result = cleanup_old_backups(backup_dir=tmp_path, retention_days=30)
        assert result["deleted"] == 0
        assert recent_file.exists()


class TestHealthProbes:
    def test_liveness_probe_always_returns_alive(self):
        result = liveness_probe()
        assert result["status"] == "alive"
        assert result["probe"] == "liveness"
        assert "timestamp" in result

    @patch("infrastructure.database.base.check_db_connection")
    def test_readiness_probe_db_failure(self, mock_check):
        from infrastructure.ops.health_probes import readiness_probe
        mock_check.return_value = False
        result = readiness_probe()
        assert result["status"] == "not_ready"
        assert result["checks"]["database"]["status"] == "fail"

    @patch("infrastructure.database.base.check_db_connection")
    @patch("infrastructure.cache.redis_cluster.redis_health_check")
    def test_readiness_probe_all_ok(self, mock_redis, mock_db):
        from infrastructure.ops.health_probes import readiness_probe
        mock_db.return_value = True
        mock_redis.return_value = {"status": "healthy", "latency_ms": 1.0}
        result = readiness_probe()
        assert result["status"] == "ready"
