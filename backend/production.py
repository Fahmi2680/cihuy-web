"""Production entrypoint: static frontend + same-origin API on one port.

This module intentionally keeps the existing API handler and adds a static file
server for the Vite ``dist`` output. It is for a single Railway/replica instance:
CSRF tokens, session guards, rate-limit counters, photo locks, and backup/restore
are all in-process.

The database path and media directories must be below an explicit
production root (``CIHUY_DATA_ROOT`` / ``--data-root``, default ``/data`` in
the Docker entrypoint). This is the P0-2 production path policy.

Schema version 7 (v7) is used for production initialization via
``initialize_database(..., schema_version=7, production=True)``.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import sqlite3
import sys
import tempfile
import threading
from contextlib import closing
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from .database import (
    ENV_PRODUCTION_DATA_ROOT,
    resolve_database_path,
    resolve_production_root,
)
from .schema import initialize_database
from .server import API

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STATIC_DIR = REPO_ROOT / "frontend" / "dist"
DEFAULT_PORT = 8080
SCHEMA_VERSION = 7
MEDIA_DIRS = ("photos", "product_photos", "backup")

_CONTENT_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".ico": "image/x-icon",
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".xml": "application/xml; charset=utf-8",
}


class ProductionServer(ThreadingHTTPServer):
    """Threaded server with predictable shutdown and a single static root."""

    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 128
    db_path: str
    static_dir: str


class ProductionAPI(API):
    """Serve ``/api`` through the existing handler and static files otherwise."""

    server_version = "CihuyProduction"
    sys_version = ""

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self._handle_get(head=False)

    def do_HEAD(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        path = urlsplit(self.path).path
        if path == "/api/health":
            self._handle_health(head=True)
            return
        if path == "/api" or path.startswith("/api/"):
            # The existing API is JSON/POST-oriented; HEAD is not a read API.
            self._send_error(405, "Method tidak diizinkan", code="method_not_allowed")
            return
        self._serve_static(path, head=True)

    def _handle_get(self, *, head: bool) -> None:
        path = urlsplit(self.path).path
        if path == "/api/health":
            self._handle_health(head=head)
            return
        if path == "/api" or path.startswith("/api/"):
            super().do_GET()
            return
        self._serve_static(path, head=head)

    def _handle_health(self, *, head: bool) -> None:
        checks = {
            "database": False,
            "schema": False,
            "wal": False,
            "media": False,
            "storage": False,
            "static": False,
        }
        schema_version: int | None = None
        db_path = Path(getattr(self.server, "db_path", ""))
        static_dir = Path(getattr(self.server, "static_dir", ""))
        media_dirs = [db_path.parent / name for name in MEDIA_DIRS]

        def writable_dir(path: Path) -> bool:
            """Prove a directory is writable with a real temp file."""
            try:
                if not path.is_dir() or path.is_symlink():
                    return False
                with tempfile.NamedTemporaryFile(
                    dir=path, prefix=".cihuy-health-", delete=True
                ):
                    return True
            except OSError:
                return False

        # Read-write probe: proves the volume is writable and WAL is active
        # without creating a new database when the path is wrong.
        try:
            with closing(
                sqlite3.connect(f"file:{db_path}?mode=rw", uri=True)
            ) as conn:
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA busy_timeout=5000")
                journal_mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
                checks["wal"] = str(journal_mode).lower() == "wal"
                integrity = conn.execute("PRAGMA integrity_check").fetchone()
                checks["database"] = bool(
                    integrity is not None and integrity[0] == "ok"
                )
                row = conn.execute("PRAGMA user_version").fetchone()
                schema_version = int(row[0]) if row is not None else None
                checks["schema"] = schema_version == SCHEMA_VERSION
        except (sqlite3.Error, OSError, ValueError):
            pass

        media_writable = all(writable_dir(path) for path in media_dirs)
        checks["media"] = media_writable
        checks["storage"] = media_writable and writable_dir(db_path.parent)

        index = static_dir / "index.html"
        try:
            checks["static"] = index.is_file() and os.access(index, os.R_OK)
        except OSError:
            pass

        ok = all(checks.values())
        payload: dict[str, object] = {"ok": ok, "checks": checks}
        if schema_version is not None:
            payload["schema_version"] = schema_version
        status = HTTPStatus.OK if ok else HTTPStatus.SERVICE_UNAVAILABLE
        self._send_json(status, payload, head=head)

    def _serve_static(self, path: str, *, head: bool) -> None:
        static_dir = Path(getattr(self.server, "static_dir", "")).resolve()
        raw_path = path.lstrip("/")
        parts = [part for part in PurePosixPath(raw_path).parts if part not in ("", ".")]
        if any(part.startswith(".") for part in parts):
            self._send_error(404, "Not found")
            return

        candidate = static_dir
        if parts:
            candidate = static_dir.joinpath(*parts)
        try:
            candidate = candidate.resolve()
            candidate.relative_to(static_dir)
        except (OSError, ValueError):
            self._send_error(404, "Not found")
            return

        if candidate.is_dir():
            index = candidate / "index.html"
            if not index.is_file():
                self._send_error(404, "Not found")
                return
            candidate = index

        if candidate.is_file():
            self._send_file(candidate, head=head)
            return

        # SPA fallback only for non-asset routes. Unknown /api/* is handled above
        # and never falls through to HTML.
        last = parts[-1] if parts else ""
        if "." not in last:
            index = static_dir / "index.html"
            if index.is_file():
                self._send_file(index, head=head, cache="no-cache")
                return
        self._send_error(404, "Not found")

    def _send_file(self, path: Path, *, head: bool, cache: str | None = None) -> None:
        try:
            data = path.read_bytes()
        except OSError:
            self._send_error(404, "Not found")
            return
        content_type = _CONTENT_TYPES.get(path.suffix.lower())
        if content_type is None:
            import mimetypes

            content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if cache is None:
            cache = "public, max-age=31536000, immutable" if path.parent.name == "assets" else "no-cache"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        if not head:
            self.wfile.write(data)

    def _send_json(self, status: HTTPStatus, payload: dict[str, object], *, head: bool) -> None:
        data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if not head:
            self.wfile.write(data)

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        # Log method/path without query strings (they can carry idempotency keys).
        if isinstance(code, HTTPStatus):
            code = code.value
        path = urlsplit(self.path).path
        sys.stderr.write(
            f"{self.address_string()} - - [{self.log_date_time_string()}] "
            f"{self.command} {path} {code} {size}\n"
        )
        sys.stderr.flush()


def _production_env_ok() -> tuple[bool, str]:
    dev = os.environ.get("CIHUY_DEV_MODE", "false").lower() == "true"
    test = os.environ.get("CIHUY_TEST_MODE", "false").lower() == "true"
    if dev or test:
        return False, "CIHUY_DEV_MODE/CIHUY_TEST_MODE must be false in production"
    if not os.environ.get("CIHUY_ALLOWED_ORIGINS", "").strip():
        return False, "CIHUY_ALLOWED_ORIGINS must be set explicitly"
    return True, ""


def _ensure_writable_directory(path: Path, label: str) -> None:
    """Create/validate a runtime directory and prove writability."""
    if path.is_symlink():
        raise PermissionError(f"runtime storage must not be a symlink: {label}")
    path.mkdir(parents=True, exist_ok=True)
    if not path.is_dir() or path.is_symlink():
        raise PermissionError(f"runtime storage is not a directory: {label}")
    try:
        with tempfile.NamedTemporaryFile(
            dir=path, prefix=f".cihuy-{label}-", delete=True
        ):
            pass
    except OSError as exc:
        raise PermissionError(f"runtime storage not writable: {label}") from exc


def _ensure_runtime_dirs(db_path: Path, data_root: Path | None = None) -> None:
    """Create and validate media/backup storage under the database parent.

    The production root must already exist (a missing volume must fail closed).
    Symlinked media directories are rejected; a real temp file proves write
    access before the database is opened or created.
    """
    root = data_root or db_path.parent
    if root.is_symlink() or not root.is_dir():
        raise PermissionError("production data root is unavailable")
    _ensure_writable_directory(db_path.parent, "database")
    for name in MEDIA_DIRS:
        _ensure_writable_directory(db_path.parent / name, name)


def _resolve_port(cli_port: int | None) -> int:
    if cli_port is not None:
        return cli_port
    raw = os.environ.get("PORT") or os.environ.get("CIHUY_BACKEND_PORT")
    if not raw:
        return DEFAULT_PORT
    try:
        port = int(raw)
    except ValueError as exc:
        raise ValueError(f"invalid port: {raw!r}") from exc
    if not 1 <= port <= 65535:
        raise ValueError(f"port out of range: {port}")
    return port


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Dimsum Cihuy production web (static + API)")
    parser.add_argument("--host", default=os.environ.get("BIND_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=None, help="defaults to PORT/CIHUY_BACKEND_PORT/8080")
    parser.add_argument("--db", default=None, help="SQLite path (or CIHUY_DB_PATH)")
    parser.add_argument(
        "--data-root",
        default=None,
        help=(
            "Explicit production mount root (or CIBUY_DATA_ROOT). "
            "The database and media directories must live below it."
        ),
    )
    parser.add_argument(
        "--static-dir",
        default=None,
        help=f"Vite dist directory (default: {DEFAULT_STATIC_DIR})",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    ok, reason = _production_env_ok()
    if not ok:
        print(f"production configuration rejected: {reason}", file=sys.stderr, flush=True)
        return 2

    db_raw = args.db or os.environ.get("CIHUY_DB_PATH")
    if not db_raw:
        print("CIHUY_DB_PATH (or --db) is required", file=sys.stderr, flush=True)
        return 2
    static_raw = args.static_dir or os.environ.get("CIHUY_STATIC_DIR") or str(DEFAULT_STATIC_DIR)
    static_dir = Path(static_raw).resolve()
    index = static_dir / "index.html"
    if not index.is_file():
        print(f"static index not found: {index}", file=sys.stderr, flush=True)
        return 2

    data_root_raw = args.data_root or os.environ.get(ENV_PRODUCTION_DATA_ROOT)
    try:
        root = resolve_production_root(data_root_raw)
        if root is not None and not root.is_dir():
            print(
                "production data root is unavailable; refusing to start",
                file=sys.stderr,
                flush=True,
            )
            return 1
        if root is not None:
            # Make the explicit root effective for schema initialization and
            # every later connection in this process.
            os.environ[ENV_PRODUCTION_DATA_ROOT] = str(root)

        db_path = resolve_database_path(db_raw, production_root=data_root_raw)
        # Validate/create storage before opening or creating the database, so a
        # media permission failure cannot leave a new database behind.
        _ensure_runtime_dirs(db_path, root)
        initialize_database(db_path, schema_version=SCHEMA_VERSION, production=True)
        port = _resolve_port(args.port)
    except (ValueError, OSError, PermissionError) as exc:
        print(f"startup configuration failed: {exc}", file=sys.stderr, flush=True)
        return 1
    except Exception as exc:  # migration/startup errors must be visible, not silent
        print(f"database initialization failed: {exc}", file=sys.stderr, flush=True)
        return 1

    http = ProductionServer((args.host, port), ProductionAPI)
    http.db_path = str(db_path)
    http.static_dir = str(static_dir)

    stop = threading.Event()

    def _handle_signal(_signum: int, _frame: object) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    worker = threading.Thread(
        target=http.serve_forever,
        kwargs={"poll_interval": 0.5},
        name="cihuy-http",
        daemon=True,
    )
    worker.start()
    print(
        f"production backend listening on {args.host}:{port}, static={static_dir}",
        flush=True,
    )
    try:
        while not stop.wait(0.5):
            pass
    finally:
        print("shutting down", flush=True)
        http.shutdown()
        http.server_close()
        worker.join(timeout=5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())