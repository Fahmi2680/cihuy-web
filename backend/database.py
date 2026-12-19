"""Database connection and path validation for the web backend.

Provides isolated SQLite database management for the Dimsum Mentai Cihuy web
application. All database paths are resolved canonically and validated to
ensure:

* The Android operational database is never used.
* Paths targeting the Android repository or operational data are rejected.
* Development and test databases are strictly separated.
* UAT databases live under the ignored `<repo>/.local/uat/` root for the
  Windows startup scripts (never operational or Android data).
* Synthetic fixtures only — no operational data is copied.
* Fail-closed: no implicit fallback to any database.

Database path resolution requires explicit configuration:

  1. Explicit db_path argument, or
  2. CIHUY_DB_PATH environment variable

No default fallback is applied. Approved roots are:
  * <repo>/.local/dev/    (development)
  * <repo>/.local/test/   (test, unique per execution)
"""

from __future__ import annotations

import os
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ANDROID_REPO = Path("C:/capstone/cihuy-android").resolve()
ANDROID_OPERATIONAL_DB = (ANDROID_REPO / ".local/plaju-central.sqlite").resolve()

DEFAULT_DEV_DB = REPO_ROOT / ".local/dev/cihuy-web.sqlite"
DEFAULT_TEST_DIR = REPO_ROOT / ".local/test"
DEFAULT_UAT_DIR = REPO_ROOT / ".local/uat"
DEFAULT_DEMO_DIR = REPO_ROOT / ".local/demo"

# Sensitive path fragments that must never appear in a resolved database path.
FORBIDDEN_PATH_FRAGMENTS = (
    "cihuy-android",
    "plaju-central.sqlite",
    "operational",
    "production",
)

# Approved database roots (lowercase for Windows case-insensitive comparison).
APPROVED_ROOTS = (
    str(DEFAULT_DEV_DB.parent).lower(),
    str(DEFAULT_TEST_DIR).lower(),
    str(DEFAULT_UAT_DIR).lower(),
    str(DEFAULT_DEMO_DIR).lower(),
)


def _is_under_approved_root(resolved: Path) -> bool:
    """Return True if resolved path is under an approved development/test root."""
    resolved_lower = str(resolved).lower()
    return any(
        resolved_lower == root or resolved_lower.startswith(root + os.sep)
        for root in APPROVED_ROOTS
    )


def _has_forbidden_fragment(resolved: Path) -> bool:
    """Return True if any path component matches a forbidden fragment."""
    parts = [p.lower() for p in resolved.parts]
    return any(fragment in parts for fragment in FORBIDDEN_PATH_FRAGMENTS)


def _is_android_repo_path(resolved: Path) -> bool:
    """Return True if resolved path is inside the Android repository."""
    android_lower = str(ANDROID_REPO).lower()
    resolved_lower = str(resolved).lower()
    return resolved_lower == android_lower or resolved_lower.startswith(
        android_lower + os.sep
    )


def _is_operational_db(resolved: Path) -> bool:
    """Return True if resolved path is the Android operational database."""
    return str(resolved).lower() == str(ANDROID_OPERATIONAL_DB).lower()


def resolve_database_path(db_path: str | Path | None = None) -> Path:
    """Resolve and validate the database path. Fail-closed.

    Args:
        db_path: Explicit database path. If None, uses CIHUY_DB_PATH env var.
            If neither is provided, raises ValueError (no implicit fallback).

    Returns:
        A resolved, validated absolute Path to the database file.

    Raises:
        ValueError: If the path is missing, unsafe, targets the Android
            repository/operational data, contains forbidden fragments,
            uses symlinks/traversal, or resolves outside approved roots.
    """
    raw = db_path or os.environ.get("CIHUY_DB_PATH")
    if not raw:
        raise ValueError(
            "Database path must be explicitly configured. "
            "Set CIHUY_DB_PATH or pass db_path explicitly. "
            "No implicit fallback to any database is allowed."
        )

    raw_str = str(raw)

    # Reject path traversal in the raw input before resolution.
    normalized_raw = raw_str.replace("\\", "/")
    if ".." in normalized_raw.split("/"):
        raise ValueError(
            "Database path must not contain path traversal components (..)."
        )

    # Resolve canonical path (follows symlinks, normalizes separators).
    resolved = Path(raw_str).resolve()

    # Reject symlinks: if the original path was a symlink, refuse.
    if Path(raw_str).is_symlink():
        raise ValueError("Database path must not be a symbolic link.")

    # Windows case-insensitive: normalize for comparison.
    resolved_lower = str(resolved).lower()

    # Reject Android operational database.
    if resolved_lower == str(ANDROID_OPERATIONAL_DB).lower():
        raise ValueError(
            "Database path resolves to the Android operational database. "
            "This is forbidden."
        )

    # Reject paths inside the Android repository.
    if _is_android_repo_path(resolved):
        raise ValueError(
            "Database path is inside the Android repository. This is forbidden."
        )

    # Reject forbidden path fragments.
    if _has_forbidden_fragment(resolved):
        raise ValueError(
            "Database path contains a forbidden fragment. Refusing to open."
        )

    # Must be under an approved development or test root.
    if not _is_under_approved_root(resolved):
        raise ValueError(
            "Database path is outside approved roots "
            f"({', '.join(APPROVED_ROOTS)}). Refusing to open."
        )

    return resolved


def resolve_test_database_path(test_id: str | None = None) -> Path:
    """Resolve a unique temporary test database path.

    Each call returns a distinct path under <repo>/.local/test/ so that test
    executions never share a database file.

    Args:
        test_id: Optional identifier incorporated into the file name for
            debuggability. Invalid characters are sanitized.

    Returns:
        A resolved Path to a unique test database file.
    """
    DEFAULT_TEST_DIR.mkdir(parents=True, exist_ok=True)
    safe_id = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in (test_id or "test"))
    unique = f"{safe_id}_{uuid.uuid4().hex[:8]}.sqlite"
    return DEFAULT_TEST_DIR / unique


def connect(path: str | Path) -> sqlite3.Connection:
    """Open a SQLite connection with isolation settings.

    * foreign_keys=ON
    * row_factory=sqlite3.Row
    * timeout=5 seconds

    The caller is responsible for closing the connection.
    """
    resolved = resolve_database_path(path)
    d = sqlite3.connect(str(resolved), timeout=5)
    d.row_factory = sqlite3.Row
    d.execute("pragma foreign_keys=on")
    return d


def connect_validated(path: str | Path) -> sqlite3.Connection:
    """Open a validated SQLite connection (alias of connect with validation).

    Validates the path before opening, then returns the connection.
    """
    resolved = resolve_database_path(path)
    d = sqlite3.connect(str(resolved), timeout=5)
    d.row_factory = sqlite3.Row
    d.execute("pragma foreign_keys=on")
    return d


def default_dev_database() -> Path:
    """Return the default development database path (constant only, not implicit)."""
    return DEFAULT_DEV_DB


def default_test_directory() -> Path:
    """Return the default test database directory."""
    return DEFAULT_TEST_DIR
