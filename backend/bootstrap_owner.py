"""Bootstrap owner account for production deployment (BO-01..12).

This module provides:
- Interactive CLI: python -m backend.bootstrap_owner
- Callable API: create_owner(username, password) for integration tests

Requirements (BO-01..12):
- Interactive username, getpass twice, refuse fallback echo
- Password min 12, max 128 chars
- No CLI args, no defaults, no secret logging
- Enforce CIHUY_DATA_ROOT and CIHUY_DB_PATH (absolute, existing, validated)
- SQLite mode=rw (read-write, never create)
- Validate schema v7 with existing validators
- BEGIN IMMEDIATE transaction, refuse any owner (incl inactive/duplicate)
- Standard PBKDF2-HMAC-SHA256 600k iterations with per-user salt
"""

from __future__ import annotations

import warnings
import getpass
from backend.auth import password_hash
import os
import secrets
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

from backend.database import (
    _configure_connection,
    resolve_database_path,
    resolve_production_root,
)
from backend import schema


def _check_production_env() -> tuple[Path, Path]:
    """Validate production environment and return (data_root, db_path).

    Raises:
        SystemExit: With error message if validation fails.
    """
    # CIHUY_DEV_MODE and CIHUY_TEST_MODE must be false
    dev_mode = os.environ.get("CIHUY_DEV_MODE", "false").lower()
    test_mode = os.environ.get("CIHUY_TEST_MODE", "false").lower()
    if dev_mode == "true" or test_mode == "true":
        sys.exit("CIHUY_DEV_MODE/CIHUY_TEST_MODE must be false for owner bootstrap")

    # CIHUY_DATA_ROOT required
    data_root_raw = os.environ.get("CIHUY_DATA_ROOT")
    if not data_root_raw:
        sys.exit("CIHUY_DATA_ROOT must be set")

    # CIHUY_DB_PATH required
    db_path_raw = os.environ.get("CIHUY_DB_PATH")
    if not db_path_raw:
        sys.exit("CIHUY_DB_PATH must be set")

    # Resolve and validate paths
    try:
        data_root = resolve_production_root(data_root_raw)
    except ValueError as e:
        sys.exit(f"CIHUY_DATA_ROOT invalid: {e}")

    if not data_root.exists():
        sys.exit(f"CIHUY_DATA_ROOT does not exist: {data_root}")

    if not data_root.is_dir():
        sys.exit(f"CIHUY_DATA_ROOT is not a directory: {data_root}")

    try:
        db_path = resolve_database_path(db_path_raw, production_root=data_root)
    except ValueError as e:
        sys.exit(f"CIHUY_DB_PATH invalid: {e}")

    if not db_path.exists():
        sys.exit(f"Database does not exist: {db_path} (mode=rw, no create)")

    if not db_path.is_file():
        sys.exit(f"Database path is not a file: {db_path}")

    # Verify database is under data_root
    try:
        db_path.relative_to(data_root)
    except ValueError:
        sys.exit(f"Database path is outside CIHUY_DATA_ROOT: {db_path}")

    return data_root, db_path


def _existing(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path.as_uri() + '?mode=rw', uri=True)
    try:
        db.row_factory = sqlite3.Row
        return _configure_connection(db)
    except Exception:
        db.close()
        raise


def _validate_schema_v7(db_path: Path) -> None:
    """Validate database schema is v7 using existing validators.

    Raises:
        SystemExit: If schema validation fails.
    """
    try:
        with closing(_existing(db_path)) as d:
            version = d.execute("pragma user_version").fetchone()[0]
            if version != 7:
                sys.exit(f"Database schema version is {version}, expected 7")
            # Run F6 validation (includes all prior validations)
            schema._validate_f6(d)
    except sqlite3.Error as e:
        sys.exit(f"Schema validation failed: {e}")
    except schema.MigrationError as e:
        sys.exit(f"Schema validation failed: {e}")


def _check_existing_owner(db_path: Path) -> bool:
    """Check if any owner (active or inactive) exists.

    Returns:
        True if any owner exists, False otherwise.
    """
    with closing(_existing(db_path)) as d:
        row = d.execute(
            "select 1 from cashier where role='owner' limit 1"
        ).fetchone()
        return row is not None


def _create_owner_account(
    db_path: Path, username: str, password: str
) -> dict[str, Any]:
    """Create owner account in database with BEGIN IMMEDIATE transaction.

    Args:
        db_path: Path to database file.
        username: Owner username.
        password: Owner password (already validated).

    Returns:
        Dict with keys: ok, user, role, error.
    """
    salt = secrets.token_bytes(16)
    hash_val = password_hash(password, salt)

    try:
        with closing(_existing(db_path)) as d:
            # BEGIN IMMEDIATE for atomicity
            d.execute("BEGIN IMMEDIATE")

            if d.execute('pragma user_version').fetchone()[0] != 7:
                return {"ok": False, "error": "Schema v7 diperlukan"}
            schema._validate_f6(d)
            # Check username not taken (any role) - first
            dup = d.execute(
                "select 1 from cashier where user=? limit 1", (username,)
            ).fetchone()
            if dup:
                d.rollback()
                return {"ok": False, "error": "Duplicate username"}

            # Check for existing owner (including inactive)
            existing = d.execute(
                "select is_active from cashier where role='owner' limit 1"
            ).fetchone()
            if existing:
                d.rollback()
                if existing["is_active"] == 0:
                    return {"ok": False, "error": "Inactive owner exists"}
                return {"ok": False, "error": "Owner already exists"}

            # Insert owner
            d.execute(
                "insert into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
                (username, salt, hash_val, "owner"),
            )
            d.commit()

        return {"ok": True, "user": username, "role": "owner"}

    except sqlite3.IntegrityError as e:
        return {"ok": False, "error": f"Database integrity error: {e}"}
    except sqlite3.Error as e:
        return {"ok": False, "error": f"Database error: {e}"}


def _prompt_username() -> str:
    """Prompt for username interactively."""
    while True:
        try:
            username = input("Username: ").strip()
        except EOFError:
            sys.exit("\nAborted")
        if username:
            return username
        print("Username cannot be empty")


def _read_password(prompt: str) -> str:
    """Read password without echoing it to the terminal.

    TTY input always uses getpass with hidden echo; if getpass cannot disable
    echo it aborts. Non-TTY automation (piped stdin/file) has no terminal
    echo, so only a bounded single stdin line is accepted; the secret is
    never printed, logged, or accepted as a command-line argument.
    """
    if sys.stdin.isatty():
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            try:
                return getpass.getpass(prompt)
            except getpass.GetPassWarning:
                sys.exit('Terminal tidak dapat menyembunyikan masukan.')
    # Non-TTY: stdin is a pipe/file (not a terminal), so no terminal echo.
    sys.stderr.write(prompt)
    sys.stderr.flush()
    line = sys.stdin.readline(1025)
    if not line:
        raise EOFError
    if len(line) > 1024:
        sys.exit('Password must be at most 128 characters')
    return line.rstrip('\r\n')


def _prompt_password() -> str:
    """Prompt for password twice with getpass, no fallback echo."""
    try:
        pwd1 = _read_password("Password: ")
        pwd2 = _read_password("Confirm password: ")
    except EOFError:
        sys.exit("\nAborted")

    if not pwd1.strip() or len(pwd1) < 12:
        sys.exit("Password must be at least 12 characters")
    if len(pwd1) > 128:
        sys.exit("Password must be at most 128 characters")
    if pwd1 != pwd2:
        sys.exit("Passwords do not match")
    return pwd1


def _main_interactive() -> None:
    """Interactive CLI entry point."""
    # Reject any command-line arguments
    if len(sys.argv) != 1:
        sys.exit("No command-line arguments accepted")

    # Validate production environment
    data_root, db_path = _check_production_env()

    # Validate schema v7
    _validate_schema_v7(db_path)

    # Interactive prompts first
    username = _prompt_username()
    password = _prompt_password()

    # Create owner (includes all checks in transaction)
    result = _create_owner_account(db_path, username, password)
    if not result["ok"]:
        sys.exit(result["error"])

    print("Owner created")


def create_owner(username: str, password: str) -> dict[str, Any]:
    """Create owner account using environment for configuration.

    This is the callable API for integration tests.

    Args:
        username: Owner username (non-empty string).
        password: Owner password (12-128 chars, validated).

    Returns:
        Dict with keys: ok (bool), user (str), role (str), error (str|None).

    Environment:
        Requires CIHUY_DATA_ROOT, CIHUY_DB_PATH, CIHUY_DEV_MODE=false,
        CIHUY_TEST_MODE=false to be set in os.environ.
    """
    # Validate inputs
    if not isinstance(username, str) or not username:
        return {"ok": False, "error": "Invalid username"}
    if not isinstance(password, str) or not password:
        return {"ok": False, "error": "Invalid password"}
    if not password.strip() or len(password) < 12:
        return {"ok": False, "error": "Password must be at least 12 characters"}
    if len(password) > 128:
        return {"ok": False, "error": "Password must be at most 128 characters"}

    # Validate production environment (reads from os.environ)
    try:
        data_root, db_path = _check_production_env()
    except SystemExit as e:
        return {"ok": False, "error": str(e)}

    # Validate schema v7
    try:
        _validate_schema_v7(db_path)
    except SystemExit as e:
        return {"ok": False, "error": str(e)}

    # Check for existing owner
    if _check_existing_owner(db_path):
        return {"ok": False, "error": "Owner already exists (active or inactive)"}

    # Create owner
    return _create_owner_account(db_path, username, password)


if __name__ == "__main__":
    _main_interactive()