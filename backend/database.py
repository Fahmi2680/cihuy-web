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
* When `CIHUY_DATA_ROOT` is explicitly configured, the database must live under
  that production mount root. Testing/development roots are not accepted as
  production unless a dev/test mode is explicitly active.

Database path resolution requires explicit configuration:

  1. Explicit db_path argument, or
  2. CIHUY_DB_PATH environment variable

No default fallback is applied. Approved roots are:
  * <repo>/.local/dev/    (development)
  * <repo>/.local/test/   (test, unique per execution)
  * <repo>/.local/uat/    (UAT)
  * <repo>/.local/demo/   (demo)
  * <repo>/.local/testing/ (shared testing)
  * $CIHUY_DATA_ROOT/     (explicit production mount, default Docker /data)
"""

from __future__ import annotations

import os
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ANDROID_REPO = (REPO_ROOT.parent / "cihuy-android").resolve()
ANDROID_OPERATIONAL_DB = (ANDROID_REPO / ".local/plaju-central.sqlite").resolve()

DEFAULT_DEV_DB = REPO_ROOT / ".local/dev/cihuy-web.sqlite"
DEFAULT_TEST_DIR = REPO_ROOT / ".local/test"
DEFAULT_UAT_DIR = REPO_ROOT / ".local/uat"
DEFAULT_DEMO_DIR = REPO_ROOT / ".local/demo"
DEFAULT_TESTING_DIR = REPO_ROOT / ".local/testing"
DEFAULT_PRODUCTION_DATA_ROOT = Path("/data")
ENV_PRODUCTION_DATA_ROOT = "CIHUY_DATA_ROOT"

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
    str(DEFAULT_TESTING_DIR).lower(),
)


def _is_under(child: Path | str, parent: Path | str) -> bool:
    """Case-insensitive path containment check (Windows-safe)."""
    child_s = str(child).lower()
    parent_s = str(parent).lower()
    return child_s == parent_s or child_s.startswith(parent_s + os.sep)


def _is_under_approved_root(resolved: Path) -> bool:
    """Return True if resolved path is under an approved development/test root."""
    return any(_is_under(resolved, root) for root in APPROVED_ROOTS)


def _has_forbidden_fragment(resolved: Path) -> bool:
    """Return True if any path component matches a forbidden fragment."""
    parts = [p.lower() for p in resolved.parts]
    return any(fragment in parts for fragment in FORBIDDEN_PATH_FRAGMENTS)


def _is_android_repo_path(resolved: Path) -> bool:
    """Return True if resolved path is inside the Android repository."""
    return _is_under(resolved, ANDROID_REPO)


def _is_operational_db(resolved: Path) -> bool:
    """Return True if resolved path is the Android operational database."""
    return str(resolved).lower() == str(ANDROID_OPERATIONAL_DB).lower()


def _has_traversal(raw_str: str) -> bool:
    """Return True if the raw path contains a .. component."""
    return ".." in raw_str.replace("\\", "/").split("/")


def _reject_symlink_components(raw_str: str) -> None:
    """Reject any existing symlink component before canonical resolution.

    Checking each component (rather than only the final path) prevents a
    symlinked parent directory from escaping the approved/production root.
    """
    absolute = os.path.abspath(raw_str)
    current = ""
    for part in absolute.split(os.sep):
        if part in ("", os.sep):
            continue
        current = os.path.join(current, part) if current else part
        if os.path.islink(current):
            raise ValueError("Database path must not contain symbolic links.")


def _is_dev_test_mode() -> bool:
    """True only when an explicit development/test mode is active."""
    return (
        os.environ.get("CIHUY_DEV_MODE", "false").lower() == "true"
        or os.environ.get("CIHUY_TEST_MODE", "false").lower() == "true"
    )


def resolve_production_root(raw: str | Path | None = None) -> Path | None:
    """Validate and return the explicit production data root.

    ``CIHUY_DATA_ROOT`` is used when ``raw`` is None. The root must be absolute,
    must not be the filesystem root, and must not contain the Android
    repository or its operational database. A missing volume is allowed here;
    the production entrypoint/startup checks that it exists before creating data.
    """
    if raw is None:
        raw = os.environ.get(ENV_PRODUCTION_DATA_ROOT)
    if not raw:
        return None

    raw_str = str(raw)
    _reject_symlink_components(raw_str)
    root = Path(raw_str)
    if not root.is_absolute():
        # On Windows, "/data" is a drive-relative root path; treat it as the
        # current drive root so the documented Railway path still validates.
        if str(root).replace("\\", "/").startswith("/") and root.drive == "":
            root = Path(os.path.abspath(str(root)))
        else:
            raise ValueError("Production data root must be an absolute path.")
    resolved_root = root.resolve()
    if resolved_root == Path("/") or resolved_root == Path(
        os.path.abspath(os.sep)
    ):
        raise ValueError("Production data root must not be the filesystem root.")
    if _is_android_repo_path(resolved_root) or resolved_root == ANDROID_OPERATIONAL_DB:
        raise ValueError(
            "Production data root must not be the Android repository or "
            "operational database."
        )
    if _is_under(ANDROID_REPO, resolved_root) or _is_under(
        ANDROID_OPERATIONAL_DB, resolved_root
    ):
        raise ValueError(
            "Production data root must not contain the Android repository or "
            "operational database."
        )
    return resolved_root


def resolve_database_path(
    db_path: str | Path | None = None,
    *,
    production_root: str | Path | None = None,
) -> Path:
    """Resolve and validate the database path. Fail-closed.

    Args:
        db_path: Explicit database path. If None, uses CIHUY_DB_PATH env var.
            If neither is provided, raises ValueError (no implicit fallback).
        production_root: Optional explicit production mount root. If omitted,
            ``CIHUY_DATA_ROOT`` is used when set. When a production root is
            active, the database must be under it; approved development/test
            roots are only accepted when an explicit dev/test mode is active.

    Returns:
        A resolved, validated absolute Path to the database file.

    Raises:
        ValueError: If the path is missing, unsafe, targets the Android
            repository/operational data, contains forbidden fragments,
            uses symlinks/traversal, or resolves outside the allowed roots.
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
    if _has_traversal(raw_str):
        raise ValueError(
            "Database path must not contain path traversal components (..)."
        )

    # Reject symlinks before resolve(); resolve() would otherwise follow them.
    _reject_symlink_components(raw_str)

    # Resolve canonical path (normalizes separators; symlinks already rejected).
    resolved = Path(raw_str).resolve()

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

    root = resolve_production_root(production_root)
    if root is not None:
        if resolved == root:
            raise ValueError(
                "Database path must be a file below the production data root."
            )
        if _is_dev_test_mode():
            allowed_roots = APPROVED_ROOTS + (str(root),)
            if not any(_is_under(resolved, candidate) for candidate in allowed_roots):
                raise ValueError(
                    "Database path is outside approved roots "
                    f"({', '.join(allowed_roots)}). Refusing to open."
                )
            if _is_under(resolved, root):
                relative = resolved.relative_to(root)
                if _has_forbidden_fragment(relative):
                    raise ValueError(
                        "Database path contains a forbidden fragment. Refusing to open."
                    )
            elif _has_forbidden_fragment(resolved):
                raise ValueError(
                    "Database path contains a forbidden fragment. Refusing to open."
                )
            return resolved

        # Production mode: only the explicit mount root is allowed. This is
        # what prevents a .local/test or .local/uat database from being used
        # as the production database.
        if not _is_under(resolved, root):
            raise ValueError(
                "Database path is outside the production data root "
                f"({root}). Refusing to open; development/test/UAT databases "
                "cannot be used as production."
            )
        relative = resolved.relative_to(root)
        if _has_forbidden_fragment(relative):
            raise ValueError(
                "Database path contains a forbidden fragment. Refusing to open."
            )
        return resolved

    # No explicit production root: retain the existing approved roots.
    if not _is_under_approved_root(resolved):
        raise ValueError(
            "Database path is outside approved roots "
            f"({', '.join(APPROVED_ROOTS)}). Refusing to open."
        )
    if _has_forbidden_fragment(resolved):
        raise ValueError(
            "Database path contains a forbidden fragment. Refusing to open."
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


def _configure_connection(connection: sqlite3.Connection) -> sqlite3.Connection:
    """Apply production-safe SQLite settings to a new connection."""
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("PRAGMA foreign_keys=on")
    mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
    if str(mode).lower() != "wal":
        raise sqlite3.OperationalError(
            f"SQLite WAL mode is unavailable (got {mode!r}); refusing to open."
        )
    return connection


def connect(path: str | Path) -> sqlite3.Connection:
    """Open a SQLite connection with isolation settings.

    * foreign_keys=ON
    * busy_timeout=5000 ms
    * journal_mode=WAL (with WAL/SHM support; fail closed if unavailable)
    * row_factory=sqlite3.Row

    The caller is responsible for closing the connection.
    """
    resolved = resolve_database_path(path)
    d = _configure_connection(sqlite3.connect(str(resolved), timeout=5))
    d.row_factory = sqlite3.Row
    return d


def connect_validated(path: str | Path) -> sqlite3.Connection:
    """Open a validated SQLite connection (alias of connect with validation).

    Validates the path before opening, then returns the connection.
    """
    resolved = resolve_database_path(path)
    d = _configure_connection(sqlite3.connect(str(resolved), timeout=5))
    d.row_factory = sqlite3.Row
    return d


def default_dev_database() -> Path:
    """Return the default development database path (constant only, not implicit)."""
    return DEFAULT_DEV_DB


def default_test_directory() -> Path:
    """Return the default test database directory."""
    return DEFAULT_TEST_DIR
