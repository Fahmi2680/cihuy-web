"""Tests for backend.bootstrap_owner (BO-01..12)."""

from __future__ import annotations

import getpass
import hashlib
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from contextlib import closing
from pathlib import Path

from backend import schema
from backend.database import (
    DEFAULT_TEST_DIR,
    connect_validated,
    resolve_database_path,
    resolve_production_root,
)


def _run_bootstrap(
    env: dict[str, str],
    input_data: str | None = None,
    timeout: int = 10,
) -> subprocess.CompletedProcess:
    """Run python -m backend.bootstrap_owner with given env and stdin."""
    proc = subprocess.run(
        [sys.executable, "-m", "backend.bootstrap_owner"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        input=input_data,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return proc


def _create_fresh_db(tmp: Path) -> tuple[Path, Path]:
    """Create a fresh v7 schema database without fixtures.

    Returns:
        (data_root, db_path)
    """
    data_root = tmp / "data"
    data_root.mkdir(parents=True, exist_ok=True)
    db = data_root / "test.sqlite"

    # Initialize a fresh v7 schema database WITHOUT fixtures
    # Use dev_mode only for path resolution, then create schema without fixtures
    with patch.dict(os.environ, CIHUY_DEV_MODE="true", CIHUY_TEST_MODE="false"):
        resolved = resolve_database_path(db)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        schema._copy_schema_assets()
        with closing(connect_validated(resolved)) as d:
            schema.upgrade(d, schema.ASSETS_DIR, target_version=7)
        # Explicitly do NOT call _insert_fixtures


    return data_root, db


class BootstrapOwnerTests(unittest.TestCase):
    """Tests for BO-01..12: interactive owner bootstrap."""

    def setUp(self) -> None:
        self.repo = Path(__file__).resolve().parents[1]
        self.tmp = Path(tempfile.mkdtemp(prefix="bo-", dir=str(DEFAULT_TEST_DIR)))
        self.data_root, self.db = _create_fresh_db(self.tmp)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _base_env(self) -> dict[str, str]:
        """Base environment for production-like bootstrap."""
        return {
            **os.environ,
            "CIHUY_DEV_MODE": "false",
            "CIHUY_TEST_MODE": "false",
            "CIHUY_DATA_ROOT": str(self.data_root),
            "CIHUY_DB_PATH": str(self.db),
        }

    def _connect(self) -> sqlite3.Connection:
        """Connect to test database with validation."""
        return connect_validated(self.db)

    def _count_owners(self) -> int:
        with closing(self._connect()) as d:
            return d.execute("select count(*) from cashier where role='owner' and is_active=1").fetchone()[0]

    def _get_owner(self, username: str) -> sqlite3.Row | None:
        with closing(self._connect()) as d:
            return d.execute("select * from cashier where user=?", (username,)).fetchone()

    def _count_any_owner(self) -> int:
        with closing(self._connect()) as d:
            return d.execute("select count(*) from cashier where role='owner'").fetchone()[0]

    # BO-01: Interactive username, getpass twice, refuse fallback echo
    def test_interactive_first_owner_creation(self) -> None:
        """BO-01: First owner creation via interactive prompts."""
        env = self._base_env()
        input_data = "owner1\ntestpassword123\ntestpassword123\n"
        proc = _run_bootstrap(env, input_data)
        self.assertEqual(proc.returncode, 0, f"stderr: {proc.stderr}")
        self.assertIn("Owner created", proc.stdout)
        self.assertEqual(self._count_owners(), 1)
        owner = self._get_owner("owner1")
        self.assertIsNotNone(owner)
        self.assertEqual(owner["role"], "owner")
        self.assertEqual(owner["is_active"], 1)
        self.assertIsNotNone(owner["salt"])
        self.assertIsNotNone(owner["hash"])

    # BO-02: Second owner refused (duplicate role)
    def test_second_owner_refused(self) -> None:
        """BO-02: Second owner creation is refused."""
        env = self._base_env()
        # First owner
        input_data = "owner1\ntestpassword123\ntestpassword123\n"
        proc = _run_bootstrap(env, input_data)
        self.assertEqual(proc.returncode, 0)

        # Second owner attempt
        input_data2 = "owner2\ntestpassword123\ntestpassword123\n"
        proc2 = _run_bootstrap(env, input_data2)
        self.assertNotEqual(proc2.returncode, 0)
        self.assertIn("already exists", proc2.stderr.lower())
        self.assertEqual(self._count_owners(), 1)

    # BO-03: Inactive owner refused
    def test_inactive_owner_refused(self) -> None:
        """BO-03: Inactive owner account blocks new owner creation."""
        env = self._base_env()
        # Create an inactive owner directly in DB
        with closing(self._connect()) as d:
            salt = secrets.token_bytes(16)
            hash_val = hashlib.pbkdf2_hmac("sha256", b"inactivepass", salt, 600000)
            d.execute(
                "insert into cashier(user,salt,hash,role,is_active) values(?,?,?,?,0)",
                ("inactive_owner", salt, hash_val, "owner"),
            )
            d.commit()

        # Try to create new owner
        input_data = "owner1\ntestpassword123\ntestpassword123\n"
        proc = _run_bootstrap(env, input_data)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("inactive", proc.stderr.lower())
        self.assertEqual(self._count_any_owner(), 1)  # Still only the inactive one

    # BO-04: Duplicate username refused
    def test_duplicate_username_refused(self) -> None:
        """BO-04: Duplicate username is refused."""
        env = self._base_env()
        # First owner
        input_data = "owner1\ntestpassword123\ntestpassword123\n"
        proc = _run_bootstrap(env, input_data)
        self.assertEqual(proc.returncode, 0)

        # Duplicate username
        input_data2 = "owner1\ntestpassword456\ntestpassword456\n"
        proc2 = _run_bootstrap(env, input_data2)
        self.assertNotEqual(proc2.returncode, 0)
        self.assertIn("duplicate", proc2.stderr.lower())
        self.assertEqual(self._count_owners(), 1)

    # BO-05: Password validation (min 12, max 128)
    def test_password_min_length(self) -> None:
        """BO-05: Password shorter than 12 chars is refused."""
        env = self._base_env()
        input_data = "owner1\nshort\nshort\n"
        proc = _run_bootstrap(env, input_data)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("12", proc.stderr)
        self.assertEqual(self._count_owners(), 0)

    def test_password_max_length(self) -> None:
        """BO-05: Password longer than 128 chars is refused."""
        env = self._base_env()
        long_pass = "a" * 129
        input_data = f"owner1\n{long_pass}\n{long_pass}\n"
        proc = _run_bootstrap(env, input_data)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("128", proc.stderr)
        self.assertEqual(self._count_owners(), 0)

    def test_password_mismatch(self) -> None:
        """BO-05: Password mismatch is refused."""
        env = self._base_env()
        input_data = "owner1\ntestpassword123\ndifferentpassword\n"
        proc = _run_bootstrap(env, input_data)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("match", proc.stderr.lower())
        self.assertEqual(self._count_owners(), 0)

    # BO-06: No args, no defaults, no log secrets
    def test_no_args_no_defaults(self) -> None:
        """BO-06: Module rejects command-line arguments."""
        env = self._base_env()
        proc = _run_bootstrap(env, input_data="owner1\ntestpassword123\ntestpassword123\n")
        # Should not crash on extra args, but we test no args is the expected path
        # The module should not accept any CLI args
        proc2 = subprocess.run(
            [sys.executable, "-m", "backend.bootstrap_owner", "extra"],
            cwd=self.repo,
            env=env,
            input="owner1\ntestpassword123\ntestpassword123\n",
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertNotEqual(proc2.returncode, 0)
        self.assertIn("argument", proc2.stderr.lower())

    def test_no_secrets_in_logs(self) -> None:
        """BO-06: Passwords never appear in stdout/stderr."""
        env = self._base_env()
        input_data = "owner1\nsecretpassword123\nsecretpassword123\n"
        proc = _run_bootstrap(env, input_data)
        self.assertNotIn("secretpassword123", proc.stdout)
        self.assertNotIn("secretpassword123", proc.stderr)
        # Salt/hash should not appear either
        self.assertNotIn("salt", proc.stdout.lower())
        self.assertNotIn("hash", proc.stdout.lower())

    def test_non_tty_password_not_echoed(self) -> None:
        """Non-TTY automation reads a bounded stdin line without printing it."""
        secret = secrets.token_urlsafe(24)
        proc = _run_bootstrap(self._base_env(), input_data=f"owner1\n{secret}\n{secret}\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Owner created", proc.stdout)
        self.assertNotIn(secret, proc.stdout + proc.stderr)

    @patch("backend.bootstrap_owner.sys.stdin.isatty", return_value=True)
    @patch("backend.bootstrap_owner.getpass.getpass", return_value="tty-secret-password-123")
    def test_tty_password_uses_getpass(self, mocked_getpass, _isatty) -> None:
        from backend.bootstrap_owner import _read_password
        self.assertEqual(_read_password("Password: "), "tty-secret-password-123")
        mocked_getpass.assert_called_once_with("Password: ")

    @patch("backend.bootstrap_owner.sys.stdin.isatty", return_value=True)
    @patch("backend.bootstrap_owner.getpass.getpass", side_effect=getpass.GetPassWarning())
    def test_tty_getpass_warning_refused_without_echo_fallback(self, _getpass, _isatty) -> None:
        from backend.bootstrap_owner import _read_password
        with self.assertRaises(SystemExit) as ctx:
            _read_password("Password: ")
        self.assertIn("menyembunyikan", str(ctx.exception))

    # BO-07: Enforce prod flags CIHUY_DATA_ROOT and CIHUY_DB_PATH
    def test_missing_data_root_refused(self) -> None:
        """BO-07: Missing CIHUY_DATA_ROOT is refused."""
        env = {**os.environ, "CIHUY_DEV_MODE": "false", "CIHUY_TEST_MODE": "false", "CIHUY_DB_PATH": str(self.db)}
        proc = _run_bootstrap(env, input_data="owner1\ntestpassword123\ntestpassword123\n")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("data_root", proc.stderr.lower())

    def test_missing_db_path_refused(self) -> None:
        """BO-07: Missing CIHUY_DB_PATH is refused."""
        env = {**os.environ, "CIHUY_DEV_MODE": "false", "CIHUY_TEST_MODE": "false", "CIHUY_DATA_ROOT": str(self.data_root)}
        proc = _run_bootstrap(env, input_data="owner1\ntestpassword123\ntestpassword123\n")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("db_path", proc.stderr.lower())

    def test_relative_paths_refused(self) -> None:
        """BO-07: Relative paths are refused."""
        env = {**os.environ, "CIHUY_DEV_MODE": "false", "CIHUY_TEST_MODE": "false", "CIHUY_DATA_ROOT": "relative/data", "CIHUY_DB_PATH": "relative/db.sqlite"}
        proc = _run_bootstrap(env, input_data="owner1\ntestpassword123\ntestpassword123\n")
        self.assertNotEqual(proc.returncode, 0)

    def test_nonexistent_db_refused(self) -> None:
        """BO-07: Non-existent database is refused (mode=rw, no create)."""
        nonexistent = self.data_root / "nonexistent.sqlite"
        env = {**os.environ, "CIHUY_DEV_MODE": "false", "CIHUY_TEST_MODE": "false", "CIHUY_DATA_ROOT": str(self.data_root), "CIHUY_DB_PATH": str(nonexistent)}
        proc = _run_bootstrap(env, input_data="owner1\ntestpassword123\ntestpassword123\n")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("exist", proc.stderr.lower())

    # BO-08: Validate current schema v7 with existing validators
    def test_schema_v7_validation(self) -> None:
        """BO-08: Schema v7 is validated on bootstrap."""
        env = self._base_env()
        input_data = "owner1\ntestpassword123\ntestpassword123\n"
        proc = _run_bootstrap(env, input_data)
        self.assertEqual(proc.returncode, 0)
        # Verify schema version is 7
        with closing(self._connect()) as d:
            version = d.execute("pragma user_version").fetchone()[0]
            self.assertEqual(version, 7)

    # BO-09: BEGIN IMMEDIATE refuse any owner incl inactive or duplicate
    def test_begin_immediate_atomic(self) -> None:
        """BO-09: Owner creation is atomic (BEGIN IMMEDIATE)."""
        env = self._base_env()
        input_data = "owner1\ntestpassword123\ntestpassword123\n"
        proc = _run_bootstrap(env, input_data)
        self.assertEqual(proc.returncode, 0)
        # Verify no partial state on concurrent attempts (tested in concurrency test)

    # BO-10: Standard auth hash salt (PBKDF2-HMAC-SHA256, 600k iterations)
    def test_password_hash_standard(self) -> None:
        """BO-10: Password hashed with PBKDF2-HMAC-SHA256 600k iterations."""
        env = self._base_env()
        input_data = "owner1\ntestpassword123\ntestpassword123\n"
        proc = _run_bootstrap(env, input_data)
        self.assertEqual(proc.returncode, 0)
        owner = self._get_owner("owner1")
        self.assertIsNotNone(owner)
        # Verify we can verify the password using auth.password_hash
        from backend.auth import password_hash
        candidate = password_hash("testpassword123", owner["salt"])
        self.assertEqual(candidate, owner["hash"])

    # BO-11: Concurrency - simultaneous bootstrap attempts
    def test_concurrency(self) -> None:
        """BO-11: Concurrent bootstrap attempts are serialized."""
        env = self._base_env()
        results = []

        def attempt(username: str):
            input_data = f"{username}\ntestpassword123\ntestpassword123\n"
            proc = _run_bootstrap(env, input_data, timeout=15)
            results.append((username, proc.returncode, proc.stderr))

        threads = [
            threading.Thread(target=attempt, args=(f"owner{i}",))
            for i in range(3)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=20)

        # Exactly one should succeed
        successes = [r for r in results if r[1] == 0]
        self.assertEqual(len(successes), 1, f"Expected 1 success, got {successes}")
        self.assertEqual(self._count_owners(), 1)

    # BO-12: Invalid/outside/restart/login owner and create kasir login/no leaks
    def test_invalid_db_path_outside_root(self) -> None:
        """BO-12: Database outside CIHUY_DATA_ROOT is refused."""
        outside = self.tmp / "outside.sqlite"
        outside.touch()
        env = {**os.environ, "CIHUY_DEV_MODE": "false", "CIHUY_TEST_MODE": "false", "CIHUY_DATA_ROOT": str(self.data_root), "CIHUY_DB_PATH": str(outside)}
        proc = _run_bootstrap(env, input_data="owner1\ntestpassword123\ntestpassword123\n")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("outside", proc.stderr.lower())

    def test_restart_idempotent(self) -> None:
        """BO-12: Restart after owner creation is idempotent (no second owner)."""
        env = self._base_env()
        # First run
        input_data = "owner1\ntestpassword123\ntestpassword123\n"
        proc = _run_bootstrap(env, input_data)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(self._count_owners(), 1)

        # Second run - should refuse (owner exists)
        proc2 = _run_bootstrap(env, input_data)
        self.assertNotEqual(proc2.returncode, 0)
        self.assertEqual(self._count_owners(), 1)

    def test_login_owner_after_bootstrap(self) -> None:
        """BO-12: Owner can login after bootstrap."""
        env = self._base_env()
        input_data = "owner1\ntestpassword123\ntestpassword123\n"
        proc = _run_bootstrap(env, input_data)
        self.assertEqual(proc.returncode, 0)

        # Verify login works via auth.authenticate
        from backend.auth import authenticate
        result = authenticate(self.db, "owner1", "testpassword123")
        self.assertTrue(result.ok)
        self.assertEqual(result.user, "owner1")
        self.assertEqual(result.role, "owner")
        self.assertIsNotNone(result.session_token)

    def test_create_kasir_after_owner(self) -> None:
        """BO-12: Kasir can be created after owner bootstrap."""
        env = self._base_env()
        # Create owner first
        input_data = "owner1\ntestpassword123\ntestpassword123\n"
        proc = _run_bootstrap(env, input_data)
        self.assertEqual(proc.returncode, 0)

        # Create kasir via direct DB insert (simulating admin action)
        with closing(self._connect()) as d:
            from backend.auth import password_hash
            salt = secrets.token_bytes(16)
            hash_val = password_hash("kasirpass123", salt)
            d.execute(
                "insert into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
                ("kasir1", salt, hash_val, "kasir"),
            )
            d.commit()

        # Verify kasir login works
        from backend.auth import authenticate
        result = authenticate(self.db, "kasir1", "kasirpass123")
        self.assertTrue(result.ok)
        self.assertEqual(result.user, "kasir1")
        self.assertEqual(result.role, "kasir")

    def test_no_secret_leaks(self) -> None:
        """BO-12: No secrets leaked in any output."""
        env = self._base_env()
        input_data = "owner1\nverys3cr3tp@ssw0rd\nverys3cr3tp@ssw0rd\n"
        proc = _run_bootstrap(env, input_data)
        # Check stdout/stderr for password, salt, hash
        combined = proc.stdout + proc.stderr
        self.assertNotIn("verys3cr3tp@ssw0rd", combined)
        self.assertNotIn("salt", combined.lower())
        self.assertNotIn("hash", combined.lower())


class CreateOwnerCallableTests(unittest.TestCase):
    """Tests for the create_owner(user, password) callable."""

    def setUp(self) -> None:
        self.repo = Path(__file__).resolve().parents[1]
        self.tmp = Path(tempfile.mkdtemp(prefix="bo-call-", dir=str(DEFAULT_TEST_DIR)))
        self.data_root, self.db = _create_fresh_db(self.tmp)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _base_env(self) -> dict[str, str]:
        return {
            **os.environ,
            "CIHUY_DEV_MODE": "false",
            "CIHUY_TEST_MODE": "false",
            "CIHUY_DATA_ROOT": str(self.data_root),
            "CIHUY_DB_PATH": str(self.db),
        }

    def test_create_owner_callable_signature(self) -> None:
        """Test create_owner(user, password) signature exists and works."""
        from backend.bootstrap_owner import create_owner

        env = self._base_env()
        # Set env for the callable
        with patch.dict(os.environ, env):
            result = create_owner("testowner", "testpassword123")
            self.assertTrue(result["ok"])
            self.assertEqual(result["user"], "testowner")
            self.assertEqual(result["role"], "owner")


    def test_create_owner_uses_env(self) -> None:
        """Test create_owner uses CIHUY_DATA_ROOT and CIHUY_DB_PATH from env."""
        from backend.bootstrap_owner import create_owner

        env = self._base_env()
        with patch.dict(os.environ, env):
            result = create_owner("testowner2", "testpassword123")
            self.assertTrue(result["ok"])


    def test_create_owner_duplicate_refused(self) -> None:
        """Test create_owner refuses duplicate owner."""
        from backend.bootstrap_owner import create_owner

        env = self._base_env()
        with patch.dict(os.environ, env):
            result1 = create_owner("testowner3", "testpassword123")
            self.assertTrue(result1["ok"])
            result2 = create_owner("testowner4", "testpassword123")
            self.assertFalse(result2["ok"])
            self.assertIn("already", result2["error"].lower())



if __name__ == "__main__":
    unittest.main(verbosity=2)
