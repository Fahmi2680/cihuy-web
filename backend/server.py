"""HTTP server for the Dimsum Mentai Cihuy web backend.

Runs on loopback (127.0.0.1) on a dedicated development port (default 8775,
NOT the Android port 8765). Same-origin architecture — no CORS middleware.

Authentication contract (web target, browser):
  * POST /api/login        — public, sets HttpOnly session cookie, returns {ok: true}
  * POST /api/logout       — cookie + CSRF, revokes session, clears cookie
  * GET  /api/session      — cookie, validates session, returns {ok: true, user, role}
  * GET  /api/csrf-token   — cookie, returns CSRF token for mutation protection

All other mutation endpoints (shift, sale, catalog, etc.) are NOT authorized in
F1 and return a structured "not implemented" error — never a fake success.

Security:
  * HttpOnly cookie (SameSite=Lax, Path=/; Secure only in production HTTPS)
  * CSRF token required on state-changing POST requests
  * No bearer tokens in JSON responses
  * Structured error responses, no stack traces or DB paths exposed
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from contextlib import closing

from .auth import authenticate, revoke_session, update_password, validate_session
from .csrf import (
    PREAUTH_COOKIE_NAME,
    SESSION_GUARD_HEADER,
    clear_csrf_for_session,
    consume_csrf_token,
    generate_csrf_token,
    generate_preauth_token,
    require_csrf_for,
    session_guard_for,
    validate_csrf_token,
    validate_session_guard,
    validate_preauth_token,
)
from .dashboard import sales_report, dashboard_state
from .database import connect_validated, resolve_database_path
from . import f5, f6, f8, inventory, initial_inventory
from .schema import MigrationError, initialize_database, stock
from .rbac import (
    OWNER_ONLY_OPERATIONS,
    ROLE_KASIR,
    ROLE_OWNER,
    AuthContext,
    require_role,
)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DEFAULT_BACKEND_PORT = 8780
SESSION_TTL_SECONDS = 12 * 3600  # 12 hours
PREAUTH_TTL_SECONDS = 5 * 60  # Pre-auth CSRF context: 5 minutes
MAX_REQUEST_BODY = 8192  # bytes — reject oversized JSON bodies
MAX_SAFE_INT = 2**53 - 1  # JavaScript safe-integer bound (SEC-01)
SHARED_STOCK_ID = 5  # catalog internal shared dimsum stock (mvp.sql)
APPROVED_BRANCH = "PLAJU"
SHARED_STOCK_QTY = 8  # approved baseline: 8 shared units per package
_SHIFT_MUTATION_LOCK = threading.Lock()  # serializes close/delivery across HTTP threads in this process

from datetime import date, datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo

    _JAKARTA_TZ = ZoneInfo("Asia/Jakarta")
except Exception:  # Windows tanpa tzdata: WIB tetap UTC+7 (tanpa DST)
    _JAKARTA_TZ = timezone(timedelta(hours=7), "Asia/Jakarta")


def _jakarta_today() -> date:
    """Tanggal bisnis Asia/Jakarta dari jam server (bukan jam browser)."""
    return datetime.now(_JAKARTA_TZ).date()


def _delivery_reference_for(business_date: date, seq: int) -> str:
    return f"KRM-{business_date:%d%m%Y}-{seq:02d}"


_DELIVERY_OPERATION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{7,63}$")

DEV_MODE = os.environ.get("CIHUY_DEV_MODE", "false").lower() == "true"
BACKEND_PORT = int(os.environ.get("CIHUY_BACKEND_PORT", str(DEFAULT_BACKEND_PORT)))

# Secure cookie only in production HTTPS; local dev over HTTP omits Secure.
COOKIE_SECURE = not DEV_MODE
COOKIE_SAMESITE = "Lax"
COOKIE_PATH = "/"
COOKIE_NAME = "session_token"

# Allowed browser origins for state-changing operations.
_DEFAULT_ALLOWED_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
ALLOWED_ORIGINS = tuple(
    o.strip()
    for o in os.environ.get("CIHUY_ALLOWED_ORIGINS", _DEFAULT_ALLOWED_ORIGINS).split(",")
    if o.strip()
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_db_path(handler: BaseHTTPRequestHandler) -> Optional[str]:
    """Get the database path configured on the actual server instance.

    This ensures each handler uses the database belonging to its server
    instance, not a global value (FIX 05).
    """
    return getattr(handler.server, "db_path", None)


def _get_preauth_token(handler: BaseHTTPRequestHandler) -> Optional[str]:
    """Extract the pre-auth CSRF token from the csrf_preauth cookie."""
    cookie = handler.headers.get("Cookie", "")
    for part in cookie.split(";"):
        part = part.strip()
        if part.startswith(f"{PREAUTH_COOKIE_NAME}="):
            return part.split("=", 1)[1]
    return None


def _get_csrf_token(handler: BaseHTTPRequestHandler) -> Optional[str]:
    """Extract the CSRF token from the X-CSRF-Token header."""
    return handler.headers.get("X-CSRF-Token")


def _get_origin(handler: BaseHTTPRequestHandler) -> Optional[str]:
    """Extract the Origin header from the request."""
    return handler.headers.get("Origin")


def _validate_origin(origin: Optional[str]) -> bool:
    """Validate the Origin header against allowed origins.

    Returns True if the origin is allowed, False otherwise.
    Missing Origin is rejected for state-changing operations.
    """
    if not origin:
        return False
    return origin in ALLOWED_ORIGINS


def _get_session_guard(handler: BaseHTTPRequestHandler) -> Optional[str]:
    """Extract the expected opaque, non-authenticating session guard."""
    return handler.headers.get(SESSION_GUARD_HEADER)


def _error_response(
    handler: BaseHTTPRequestHandler,
    status: int,
    message: str,
    code: Optional[str] = None,
    retryable: Optional[bool] = None,
) -> None:
    payload: dict = {"ok": False, "error": message}
    if code is not None:
        payload["code"] = code
    if retryable is not None:
        payload["retryable"] = retryable
    _json_response(handler, status, payload)


def _csrf_failed_response(
    handler: BaseHTTPRequestHandler,
    message: str = "CSRF token tidak valid",
) -> None:
    _error_response(handler, 403, message, code="csrf_failed", retryable=True)


def _session_changed_response(handler: BaseHTTPRequestHandler) -> None:
    _error_response(
        handler, 403, "Sesi berubah; muat ulang sesi", code="session_changed", retryable=False
    )


def _forbidden_response(handler: BaseHTTPRequestHandler, message: str) -> None:
    _error_response(handler, 403, message, code="forbidden", retryable=False)


def _check_session_guard(
    handler: BaseHTTPRequestHandler, session_token: Optional[str]
) -> bool:
    """Reject a presented stale guard; absent guard keeps legacy direct clients."""
    expected = _get_session_guard(handler)
    if expected is None:
        return True
    if validate_session_guard(session_token, expected):
        return True
    _session_changed_response(handler)
    return False


def _check_csrf(handler: BaseHTTPRequestHandler, session_token: Optional[str]) -> bool:
    """Guard-first, then session-bound CSRF; both failures are pre-handler."""
    if not _check_session_guard(handler, session_token):
        return False
    if not validate_csrf_token(session_token, _get_csrf_token(handler)):
        _csrf_failed_response(handler)
        return False
    return True


def _is_safe_int(value, low=None, high=MAX_SAFE_INT):
    """Strict integer check (no bool/fractional/oversized)."""
    if type(value) is not int or isinstance(value, bool):
        return False
    if value < -high:
        return False
    if low is not None and value < low:
        return False
    return value <= high


def _json_response(
    handler: BaseHTTPRequestHandler,
    status: int,
    payload: dict,
    set_cookie: Optional[str] = None,
    clear_cookie: bool = False,
    preauth_cookie: Optional[str] = None,
    clear_preauth_cookie: bool = False,
) -> None:
    """Send a JSON response with optional Set-Cookie header(s).

    Args:
        preauth_cookie: Value for the csrf_preauth cookie (anonymous CSRF bootstrap).
        clear_preauth_cookie: If True, clear the csrf_preauth cookie after login.
    """
    data = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(data)))
    # Security headers — never expose stack traces or DB paths.
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Referrer-Policy", "no-referrer")

    if clear_cookie:
        secure_attr = "; Secure" if COOKIE_SECURE else ""
        handler.send_header(
            "Set-Cookie",
            f"{COOKIE_NAME}=; HttpOnly; SameSite={COOKIE_SAMESITE}; Path={COOKIE_PATH}; "
            f"Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT{secure_attr}",
        )
    elif set_cookie:
        secure_attr = "; Secure" if COOKIE_SECURE else ""
        handler.send_header(
            "Set-Cookie",
            f"{COOKIE_NAME}={set_cookie}; HttpOnly; SameSite={COOKIE_SAMESITE}; "
            f"Path={COOKIE_PATH}; Max-Age={SESSION_TTL_SECONDS}{secure_attr}",
        )

    if clear_preauth_cookie:
        secure_attr = "; Secure" if COOKIE_SECURE else ""
        handler.send_header(
            "Set-Cookie",
            f"{PREAUTH_COOKIE_NAME}=; HttpOnly; SameSite={COOKIE_SAMESITE}; Path={COOKIE_PATH}; "
            f"Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT{secure_attr}",
        )
    elif preauth_cookie is not None:
        secure_attr = "; Secure" if COOKIE_SECURE else ""
        handler.send_header(
            "Set-Cookie",
            f"{PREAUTH_COOKIE_NAME}={preauth_cookie}; HttpOnly; SameSite={COOKIE_SAMESITE}; "
            f"Path={COOKIE_PATH}; Max-Age={PREAUTH_TTL_SECONDS}{secure_attr}",
        )

    handler.end_headers()
    try:
        handler.wfile.write(data)
    except (BrokenPipeError, ConnectionAbortedError):
        # Klien memutuskan sebelum membaca respons; commit sudah selesai.
        return


def _db_unavailable_body() -> dict[str, Any]:
    """Structured 503 body for transient SQLite contention.

    The message is generic by design: it must not expose SQL, paths or tracebacks.
    ``retryable`` lets the frontend keep the pending journal and retry with the
    original idempotency key after the lock is released.
    """
    return {
        "ok": False,
        "error": "Database sementara tidak tersedia. Coba kembali.",
        "code": "DB_UNAVAILABLE",
        "retryable": True,
    }


def _json_db_unavailable(handler: BaseHTTPRequestHandler) -> None:
    _json_response(handler, 503, _db_unavailable_body())


def _read_body(handler: BaseHTTPRequestHandler) -> bytes:
    """Read and validate the request body."""
    size = int(handler.headers.get("Content-Length", "0"))
    if not 0 < size <= MAX_REQUEST_BODY:
        raise ValueError("Ukuran permintaan tidak valid")
    handler._body_started = True
    return handler.rfile.read(size)


def _parse_json(handler: BaseHTTPRequestHandler) -> dict:
    """Parse a JSON request body, rejecting invalid JSON/content types."""
    content_type = handler.headers.get("Content-Type", "")
    if "application/json" not in content_type:
        raise ValueError("Objek JSON diperlukan")
    body = _read_body(handler)
    try:
        parsed = json.loads(body)
    except (UnicodeError, ValueError):
        raise ValueError("Permintaan tidak valid")
    if not isinstance(parsed, dict):
        raise ValueError("Objek JSON diperlukan")
    return parsed


def _get_session_token(handler: BaseHTTPRequestHandler) -> Optional[str]:
    """Extract the session token from the Cookie header."""
    cookie = handler.headers.get("Cookie", "")
    for part in cookie.split(";"):
        part = part.strip()
        if part.startswith(f"{COOKIE_NAME}="):
            return part.split("=", 1)[1]
    return None


def _get_csrf_token(handler: BaseHTTPRequestHandler) -> Optional[str]:
    """Extract the CSRF token from the X-CSRF-Token header."""
    return handler.headers.get("X-CSRF-Token")


# ---------------------------------------------------------------------------
# Route handlers (F1 authorized only)
# ---------------------------------------------------------------------------
def _handle_login(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/login — public, requires pre-auth CSRF token, sets HttpOnly cookie."""
    db_path = _get_db_path(handler)
    if not db_path:
        _json_response(
            handler,
            500,
            {"ok": False, "error": "Konfigurasi database tidak tersedia"},
        )
        return

    # Login CSRF protection: validate pre-auth CSRF token from cookie.
    preauth_token = _get_preauth_token(handler)
    csrf_token = _get_csrf_token(handler)
    if not validate_preauth_token(preauth_token):
        _csrf_failed_response(
            handler, "CSRF token pre-otentikasi diperlukan untuk masuk"
        )
        return
    # The X-CSRF-Token header must match the pre-auth token from the cookie.
    if csrf_token != preauth_token:
        _csrf_failed_response(
            handler, "CSRF token tidak cocok dengan konteks pre-otentikasi"
        )
        return

    try:
        body = _parse_json(handler)
    except ValueError as e:
        _json_response(handler, 400, {"ok": False, "error": str(e)})
        return

    username = body.get("user")
    password = body.get("password")

    result = authenticate(db_path, username, password)
    if not result.ok:
        error_payload: dict = {"ok": False, "error": result.error}
        if result.status == 403:
            error_payload.update(code="forbidden", retryable=False)
        _json_response(handler, result.status, error_payload)
        return

    # Successful login: set session cookie, clear pre-auth context.
    # Session identity rotation is handled inside authenticate() (deletes existing sessions).
    _json_response(
        handler,
        200,
        {
            "ok": True,
            "user": result.user,
            "role": result.role,
        },
        set_cookie=result.session_token,
        clear_preauth_cookie=True,
    )


def _handle_password(handler: BaseHTTPRequestHandler, op: str) -> None:
    context, failed = _auth_ctx(handler)
    if failed or context is None:
        return
    db_path, actor = context
    token = _get_session_token(handler)
    if not token or not db_path:
        _error_response(handler, 401, "Sesi tidak berlaku")
        return
    try:
        body = _parse_json(handler)
    except (ValueError, RecursionError):
        _error_response(handler, 400, "Permintaan tidak valid")
        return
    result = update_password(db_path, token, actor["user"], op, body)
    if not result.ok:
        _error_response(handler, result.status, result.error or "Permintaan tidak valid")
        return
    changed_self = op == "password-change"
    if changed_self:
        clear_csrf_for_session(token)
    _json_response(handler, 200, {"ok": True}, clear_cookie=changed_self)


def _handle_logout(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/logout — cookie + CSRF, revokes session, clears cookie."""
    db_path = _get_db_path(handler)
    token = _get_session_token(handler)

    # Validate session first (must be authenticated to logout).
    if token:
        ctx = validate_session(db_path, token)
        if ctx:
            # CSRF protection on logout — session-bound token.
            if not _check_csrf(handler, token):
                return
            revoke_session(db_path, token)
            clear_csrf_for_session(token)

    _json_response(handler, 200, {"ok": True}, clear_cookie=True)


def _handle_session(handler: BaseHTTPRequestHandler) -> None:
    """GET /api/session — validates session, returns {ok, user, role}."""
    db_path = _get_db_path(handler)
    token = _get_session_token(handler)
    if not token:
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
        return
    ctx = validate_session(db_path, token)
    if not ctx:
        # Machine-readable signal for the client to re-bootstrap anonymously
        # instead of mistaking a stale cookie for bad credentials. The stale
        # cookie is intentionally kept here so the reloaded UI can retry
        # login in the same browser context without manual cookie deletion.
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku", "code": "bootstrap_stale", "retryable": False})
        return
    csrf = generate_csrf_token(token)
    _json_response(
        handler,
        200,
        {
            "ok": True,
            "user": ctx["user"],
            "role": ctx["role"],
            "csrf_token": csrf,
            "session_guard": session_guard_for(token),
        },
    )


def _handle_csrf_token(handler: BaseHTTPRequestHandler) -> None:
    """GET /api/csrf-token.

    Anonymous (no session cookie): returns a pre-auth CSRF token and sets
    the csrf_preauth cookie for login bootstrap.

    Authenticated (valid session cookie): returns a session-bound CSRF token
    for mutation protection.
    """
    db_path = _get_db_path(handler)
    session_token = _get_session_token(handler)

    if session_token:
        # Authenticated context — return session-bound CSRF token.
        ctx = validate_session(db_path, session_token)
        if not ctx:
            # Stale/expired/revoked/unknown cookie: fall back to anonymous
            # pre-auth CSRF so login bootstrap can proceed without deleting
            # the cookie manually. The invalid cookie is cleared explicitly.
            preauth = generate_preauth_token()
            _json_response(
                handler,
                200,
                {
                    "ok": True,
                    "csrf_token": preauth,
                    "expires_in": 300,
                    "preauth": True,
                    "stale_session": True,
                },
                preauth_cookie=preauth,
                clear_cookie=True,
            )
            return
        if not _check_session_guard(handler, session_token):
            return
        csrf = generate_csrf_token(session_token)
        _json_response(
            handler,
            200,
            {
                "ok": True,
                "csrf_token": csrf,
                "session_guard": session_guard_for(session_token),
                "expires_in": 600,
            },
        )
    else:
        # Anonymous context — pre-auth CSRF bootstrap for login.
        preauth = generate_preauth_token()
        _json_response(
            handler,
            200,
            {
                "ok": True,
                "csrf_token": preauth,
                "expires_in": 300,
                "preauth": True,
            },
            preauth_cookie=preauth,
        )

# ---------------------------------------------------------------------------
# Read-only dashboard operations (F2 authorized)
# ---------------------------------------------------------------------------

def _handle_state(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/state — read-only dashboard state.

    Returns current stock, branch, role, active shift status, and recent
    history. Read-only — no business mutations.
    """
    db_path = _get_db_path(handler)
    token = _get_session_token(handler)
    if not token:
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
        return

    ctx = validate_session(db_path, token)
    if not ctx:
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
        return
    if not _check_csrf(handler, token):
        return
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    if 'key' in body:
        _json_response(handler, 501, {"ok": False, "error": "Pemulihan transaksi by-key ditunda ke fase F4", "not_implemented": True})
        return
    if body:
        _json_response(handler, 400, {"ok": False, "error": "Parameter state tidak dikenal"})
        return
    try:
        state = dashboard_state(connect_validated(db_path), ctx)
        _json_response(handler, 200, {"ok": True, **state})
    except MigrationError as exc:
        _json_response(handler, 503, {"ok": False, "error": "Metrik tidak tersedia"})
    except sqlite3.Error as exc:
        _json_response(handler, 503, {"ok": False, "error": "Metrik tidak tersedia"})
    except PermissionError as exc:
        _forbidden_response(handler, str(exc))
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})


def _handle_report(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/report — read-only reporting.

    Returns sales report for a period. Read-only — no business mutations.
    """
    db_path = _get_db_path(handler)
    token = _get_session_token(handler)
    if not token:
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
        return

    ctx = validate_session(db_path, token)
    if not ctx:
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
        return

    if ctx["role"] != "owner":
        _forbidden_response(handler, "Akses ditolak; hanya owner yang berwenang")
        return

    if not _check_csrf(handler, token):
        return

    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    requested_format = body.get("format", "legacy")
    if requested_format not in {"legacy", "f6"}:
        _json_response(handler, 400, {"ok": False, "error": "format laporan tidak valid"})
        return
    unknown = body.keys() - {"date", "period", "shift_id", "branch_id", "date_from", "date_to", "format"}
    if unknown:
        _json_response(handler, 400, {"ok": False, "error": "Parameter laporan tidak dikenal"})
        return

    filters = {k: v for k, v in body.items() if k in ("date", "period", "shift_id", "branch_id", "date_from", "date_to")}
    try:
        with closing(connect_validated(db_path)) as db:
            if requested_format == "f6":
                report = f6.financial_report(db, ctx, filters)
                _json_response(handler, 200, {"ok": True, "report": report["report"]})
                return
            report = sales_report(db, filters)
        _json_response(handler, 200, {"ok": True, "report": report})
    except PermissionError as exc:
        _forbidden_response(handler, str(exc))
    except sqlite3.Error as exc:
        _json_response(handler, 503, {"ok": False, "error": "Metrik tidak tersedia"})
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
    except f6.F6Error as exc:
        _json_response(handler, exc.status, {"ok": False, "error": exc.message, "code": exc.code})


# ---------------------------------------------------------------------------
# F6: riwayat, laporan, rekonsiliasi QRIS, bukti pembayaran, backup
# ---------------------------------------------------------------------------

def _f6_context(handler: BaseHTTPRequestHandler) -> tuple[str, dict[str, str]] | None:
    db_path = _get_db_path(handler)
    token = _get_session_token(handler)
    if not token:
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
        return None
    try:
        ctx = validate_session(db_path, token)
    except sqlite3.Error:
        _json_db_unavailable(handler)
        return None
    if not ctx:
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
        return None
    if not _check_csrf(handler, token):
        return None
    return db_path, ctx


def _handle_f6_json(handler: BaseHTTPRequestHandler, operation: str) -> None:
    db_path, ctx = _f6_context(handler)
    if db_path is None:
        return
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    try:
        if operation == "history":
            action = body.get("action") or "list"
            if action not in {"list", "detail"}:
                _json_response(handler, 400, {"ok": False, "error": "action harus list atau detail"})
                return
            with closing(connect_validated(db_path)) as db:
                if action == "detail":
                    result = f6.history_detail(db, ctx, body)
                else:
                    result = f6.history_list(db, ctx, body)
        elif operation == "transaction-detail":
            with closing(connect_validated(db_path)) as db:
                result = f6.history_detail(db, ctx, body)
        elif operation == "shift-history":
            with closing(connect_validated(db_path)) as db:
                result = f6.shift_history(db, ctx, body)
        elif operation == "qr-reconciliation":
            action = body.get("action") or "list"
            if action == "add":
                with closing(connect_validated(db_path)) as db:
                    db.execute("BEGIN IMMEDIATE")
                    try:
                        result = f6.qr_reconciliation_save(db, ctx, body)
                        db.commit()
                    except Exception:
                        db.rollback()
                        raise
            else:
                with closing(connect_validated(db_path)) as db:
                    result = f6.qr_reconciliation(db, ctx, action, body)
        elif operation == "backup":
            result = f6.backup_action(db_path, ctx, body)
        else:
            _json_response(handler, 400, {"ok": False, "error": "Operasi F6 tidak dikenal"})
            return
        _json_response(handler, 200, result)
    except f6.F6Error as exc:
        _json_response(handler, exc.status, {"ok": False, "error": exc.message, "code": exc.code})
    except PermissionError as exc:
        _forbidden_response(handler, str(exc))
    except sqlite3.Error:
        _json_db_unavailable(handler)


def _handle_photo_upload(handler: BaseHTTPRequestHandler) -> None:
    db_path, ctx = _f6_context(handler)
    if db_path is None:
        return
    try:
        result = f6.photo_upload(db_path, ctx, handler)
        _json_response(handler, 200, result)
    except f6.F6Error as exc:
        _json_response(handler, exc.status, {"ok": False, "error": exc.message, "code": exc.code})
    except PermissionError as exc:
        _forbidden_response(handler, str(exc))
    except sqlite3.Error:
        _json_db_unavailable(handler)


def _handle_photo_download_path(self: BaseHTTPRequestHandler, op: str) -> None:
    db_path = _get_db_path(self)
    token = _get_session_token(self)
    if not token:
        self._send_error(401, "Sesi tidak berlaku")
        return
    try:
        ctx = validate_session(db_path, token)
    except sqlite3.Error:
        _json_db_unavailable(self)
        return
    if not ctx:
        self._send_error(401, "Sesi tidak berlaku")
        return
    reference = op[len("photo/"):]
    if not reference.startswith("photo/"):
        reference = f"photo/{reference}"
    try:
        content_type, data, headers = f6.photo_download(db_path, ctx, reference)
    except f6.F6Error as exc:
        self._send_error(exc.status, exc.message, code=exc.code)
        return
    except sqlite3.Error:
        _json_db_unavailable(self)
        return
    self.send_response(200)
    for key, value in headers.items():
        self.send_header(key, value)
    self.end_headers()
    self.wfile.write(data)


def _handle_product_photo_upload(handler: BaseHTTPRequestHandler) -> None:
    db_path, ctx = _f6_context(handler)
    if db_path is None:
        return
    try:
        result = f8.product_photo_upload(db_path, ctx, handler)
        _json_response(handler, 200, result)
    except f8.F8Error as exc:
        _json_response(handler, exc.status, {"ok": False, "error": exc.message, "code": exc.code})
    except PermissionError as exc:
        _forbidden_response(handler, str(exc))
    except sqlite3.Error:
        _json_db_unavailable(handler)


def _handle_product_photo_delete(handler: BaseHTTPRequestHandler) -> None:
    db_path, ctx = _f6_context(handler)
    if db_path is None:
        return
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    try:
        result = f8.product_photo_delete(db_path, ctx, body)
        _json_response(handler, 200, result)
    except f8.F8Error as exc:
        _json_response(handler, exc.status, {"ok": False, "error": exc.message, "code": exc.code})
    except PermissionError as exc:
        _forbidden_response(handler, str(exc))
    except sqlite3.Error:
        _json_db_unavailable(handler)


def _handle_product_photo_download_path(self: BaseHTTPRequestHandler, op: str) -> None:
    db_path = _get_db_path(self)
    token = _get_session_token(self)
    if not token:
        self._send_error(401, "Sesi tidak berlaku")
        return
    try:
        ctx = validate_session(db_path, token)
    except sqlite3.Error:
        _json_db_unavailable(self)
        return
    if not ctx:
        self._send_error(401, "Sesi tidak berlaku")
        return
    reference = op[len("catalog-photo/"):]
    try:
        content_type, data, headers = f8.product_photo_download(db_path, ctx, reference)
    except f8.F8Error as exc:
        self._send_error(exc.status, exc.message, code=exc.code)
        return
    except sqlite3.Error:
        _json_db_unavailable(self)
        return
    self.send_response(200)
    for key, value in headers.items():
        self.send_header(key, value)
    self.end_headers()
    self.wfile.write(data)


def _handle_report_export_pdf(handler: BaseHTTPRequestHandler) -> None:
    origin = _get_origin(handler)
    if not _validate_origin(origin):
            _error_response(handler, 403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
            return
    db_path, ctx = _f6_context(handler)
    if db_path is None:
        return
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    try:
        data = f8.export_report_pdf(db_path, ctx, body)
    except f8.F8Error as exc:
        _json_response(handler, exc.status, {"ok": False, "error": exc.message, "code": exc.code})
        return
    except f6.F6Error as exc:
        _json_response(handler, exc.status, {"ok": False, "error": exc.message, "code": exc.code})
        return
    except PermissionError as exc:
        _forbidden_response(handler, str(exc))
        return
    except sqlite3.Error:
        _json_db_unavailable(handler)
        return
    handler.send_response(200)
    handler.send_header("Content-Type", "application/pdf")
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Content-Disposition", 'attachment; filename="laporan-keuangan-plaju.pdf"')
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    handler.wfile.write(data)


# ---------------------------------------------------------------------------
# F3-A: Pembukaan shift (POST /api/open)
# ---------------------------------------------------------------------------
def _canonical_text(value):
    if value is None or value == "":
        return None
    return unicodedata.normalize("NFC", value)


def _delivery_fingerprint(branch_id, duty_id, receiver, ref, source, note, items):
    """Fingerprint kanonis KRM (API_CONTRACT §13.2): SHA-256 atas JSON
    terkunci (kunci terurut leksikografis, tanpa whitespace, items terurut
    catalog_id, string NFC, kosong->null, v=f3ext-krm-v1)."""
    payload = {
        "branch_id": branch_id,
        "duty_id": duty_id,
        "items": [
            {"catalog_id": item["catalog_id"], "quantity": item["quantity"]}
            for item in sorted(items, key=lambda x: x["catalog_id"])
        ],
        "note": _canonical_text(note),
        "receiver": receiver,
        "ref": ref,
        "source": _canonical_text(source),
        "v": "f3ext-krm-v1",
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _catalog_balance(d, catalog_id):
    row = d.execute(
        "select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity "
        "else -quantity end),0) from stock_movement where branch_id=? and catalog_id=?",
        (APPROVED_BRANCH, catalog_id),
    ).fetchone()
    return row[0]


def _active_discrepancy(d, catalog_id):
    return d.execute(
        "select id,anchor_physical,anchor_book_stock,case_version from stock_discrepancy "
        "where catalog_id=? and check_status in ('pending','recount_required')",
        (catalog_id,),
    ).fetchone()


def _projected_quantity(d, catalog_id, book_quantity):
    case = _active_discrepancy(d, catalog_id)
    if case is None:
        return book_quantity
    return case[1] + (book_quantity - case[2])


def _handle_open(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/open — buka shift operasional.

    Contract: {slot: 'Pagi'|'Sore', incoming: int>=0,
    inventory_counts: [{catalog_id, physical_quantity}] untuk SETIAP holder
    independent aktif PLAJU (termasuk ID 5), float_cash: int>=0}.
    Field physical lama hanya alias kompatibilitas hitungan ID 5 dan harus
    sama dengan inventory_counts ID 5 bila keduanya dikirim.
    Ledger dibaca, penerimaan @open dicatat, audit per holder dan discrepancy
    ditulis dalam satu transaksi BEGIN IMMEDIATE di bawah _SHIFT_MUTATION_LOCK;
    respons sukses hanya setelah commit. sys_open ID 5 = saldo ledger ID 5 +
    incoming (bila > 0 dicatat sebagai delivery @open + movement tertaut).
    """
    db_path = _get_db_path(handler)
    token = _get_session_token(handler)
    if not token:
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
        return
    ctx = validate_session(db_path, token)
    if not ctx:
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
        return
    if not _check_csrf(handler, token):
        return
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return

    slot = body.get("slot")
    if slot not in ("Pagi", "Sore"):
        _json_response(handler, 400, {"ok": False, "error": "Shift tidak dikenal"})
        return

    incoming = body.get("incoming", 0)
    if type(incoming) is not int or isinstance(incoming, bool) or incoming < 0 or incoming > 1000000:
        _json_response(handler, 400, {"ok": False, "error": "Incoming harus bilangan bulat 0–1000000"})
        return

    # Alias legacy hanya untuk ID 5; bila dikirim harus bilangan bulat >= 0
    # dan (di dalam transaksi) sama dengan hitungan ID 5 pada inventory_counts.
    physical = body.get("physical")
    if physical is not None and not _is_safe_int(physical, 0):
        _json_response(handler, 400, {"ok": False, "error": "Stok fisik pembuka harus bilangan bulat non-negatif"})
        return

    float_cash = body.get("float_cash")
    if not _is_safe_int(float_cash, 0):
        _json_response(handler, 400, {"ok": False, "error": "Kas pembuka harus bilangan bulat non-negatif"})
        return

    raw_counts = body.get("inventory_counts")
    if not isinstance(raw_counts, list) or not raw_counts:
        _json_response(handler, 400, {"ok": False, "error": "Hitungan fisik setiap stock holder wajib diisi (inventory_counts)"})
        return
    counts = {}
    for entry in raw_counts:
        if not isinstance(entry, dict):
            _json_response(handler, 400, {"ok": False, "error": "inventory_counts harus berisi objek catalog_id dan physical_quantity"})
            return
        cid = entry.get("catalog_id")
        qty = entry.get("physical_quantity")
        if type(cid) is not int or isinstance(cid, bool) or cid < 0 or not _is_safe_int(cid, 0):
            _json_response(handler, 400, {"ok": False, "error": "catalog_id pada inventory_counts harus bilangan bulat"})
            return
        if not _is_safe_int(qty, 0):
            _json_response(handler, 400, {"ok": False, "error": "physical_quantity harus bilangan bulat non-negatif"})
            return
        if cid in counts:
            _json_response(handler, 400, {"ok": False, "error": "catalog_id duplikat pada inventory_counts"})
            return
        counts[cid] = qty

    pending = None  # respons dikirim hanya SETELAH commit berhasil
    try:
        with _SHIFT_MUTATION_LOCK, closing(connect_validated(db_path)) as d:
            d.execute("BEGIN IMMEDIATE")
            holders = [
                r[0] for r in d.execute(
                    "select id from catalog where branch_id=? and is_active=1 "
                    "and stock_mode='independent' order by id",
                    (APPROVED_BRANCH,),
                ).fetchall()
            ]
            if set(counts) != set(holders):
                d.rollback()
                pending = (400, {"ok": False, "error": "Hitungan fisik wajib lengkap tepat satu per stock holder independent aktif"})
            elif SHARED_STOCK_ID not in counts:
                d.rollback()
                pending = (400, {"ok": False, "error": "Hitungan fisik stok gabungan ID 5 wajib diisi"})
            elif physical is not None and physical != counts.get(SHARED_STOCK_ID):
                d.rollback()
                pending = (400, {"ok": False, "error": "physical harus sama dengan hitungan fisik ID 5 pada inventory_counts"})
            else:
                # Snapshot ledger dibaca SEBELUM penulisan apa pun, di dalam
                # kunci tulis yang sama dengan delivery/close.
                books = {}
                projected_by_holder = {}
                for cid in holders:
                    book = _catalog_balance(d, cid) + (incoming if cid == SHARED_STOCK_ID else 0)
                    books[cid] = book
                    projected_by_holder[cid] = _projected_quantity(d, cid, book)
                sys_open = books[SHARED_STOCK_ID]
                cur = d.execute(
                    "INSERT INTO duty(user,slot,branch_id,sys_open,phys_open,float_cash) VALUES(?,?,?,?,?,?)",
                    (ctx["user"], slot, APPROVED_BRANCH, sys_open, counts[SHARED_STOCK_ID], float_cash),
                )
                duty_id = cur.lastrowid
                if incoming:
                    d.execute(
                        "INSERT INTO delivery(duty_id,ref,receiver,source,received_at) VALUES(?,?,?,'Kiriman owner',CURRENT_TIMESTAMP)",
                        (duty_id, "@open", ctx["user"]),
                    )
                    cur_mov = d.execute(
                        "INSERT INTO stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) VALUES('PLAJU',5,'masuk',?,?,?,?)",
                        (incoming, ctx["user"], "@open", "Stok masuk saat buka shift"),
                    )
                    cat5 = d.execute("select name,unit from catalog where id=5").fetchone()
                    d.execute(
                        "INSERT INTO delivery_item(duty_id,ref,catalog_id,quantity,historical_name,unit_snapshot,stock_movement_id) VALUES(?,?,?,?,?,?,?)",
                        (duty_id, "@open", 5, incoming, cat5[0], cat5[1], cur_mov.lastrowid),
                    )
                for cid in holders:
                    book = books[cid]
                    projected = projected_by_holder[cid]
                    phys = counts[cid]
                    count_cur = d.execute(
                        "INSERT INTO duty_inventory_count(duty_id,catalog_id,stage,system_quantity,physical_quantity,difference,counted_by) VALUES(?,?,'open',?,?,?,?)",
                        (duty_id, cid, projected, phys, phys - projected, ctx["user"]),
                    )
                    active_case = _active_discrepancy(d, cid)
                    if active_case is not None and phys == book:
                        d.execute(
                            "UPDATE stock_discrepancy SET check_status='reconciled_without_adjustment', "
                            "anchor_physical=?, anchor_book_stock=?, case_version=case_version+1, "
                            "resolved_by=?, resolved_at=strftime('%Y-%m-%dT%H:%M:%SZ','now'), "
                            "resolution_reason='Stok fisik sesuai buku saat pemeriksaan pembukaan' WHERE id=?",
                            (phys, book, ctx["user"], active_case[0]),
                        )
                    elif active_case is not None:
                        d.execute(
                            "UPDATE stock_discrepancy SET duty_id=?, sys_stock_at_audit=?, phys_stock_at_audit=?, diff=?, "
                            "anchor_physical=?, anchor_book_stock=?, case_version=case_version+1, inventory_count_id=? WHERE id=?",
                            (duty_id, projected, phys, phys - projected, phys, book, count_cur.lastrowid, active_case[0]),
                        )
                    elif phys != book:
                        d.execute(
                            "INSERT INTO stock_discrepancy"
                            "(duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,reporter,reported_at,check_status,idempotency_key,catalog_id,inventory_count_id,anchor_physical,anchor_book_stock,case_version) "
                            "VALUES(?,?,?,?,?,?,strftime('%Y-%m-%dT%H:%M:%SZ','now'),'pending',?,?, ?,?, ?,1)",
                            (duty_id, book, phys, phys - book, "Selisih stok pembuka", ctx["user"], f"open-{duty_id}-{cid}", cid, count_cur.lastrowid, phys, book),
                        )
                d.commit()
                pending = (200, {"ok": True, "stock": stock(d)})
    except sqlite3.IntegrityError as exc:
        msg = str(exc)
        if "one_open" in msg or "Masih ada shift aktif" in msg:
            pending = (409, {"ok": False, "error": "Masih ada shift aktif pada cabang ini"})
        else:
            pending = (400, {"ok": False, "error": msg})
    except sqlite3.Error:
        pending = (503, {"ok": False, "error": "Tidak dapat membuka shift"})
    if pending is not None:
        _json_response(handler, pending[0], pending[1])


# ---------------------------------------------------------------------------
# F3-B: Terima kiriman, pratinjau tutup, tutup shift, rekam selisih (pending)
# ---------------------------------------------------------------------------

def _auth_ctx(handler, need_csrf=True):
    """Return (ctx, error_response) for an authenticated+CSRF-protected POST."""
    db_path = _get_db_path(handler)
    token = _get_session_token(handler)
    if not token:
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
        return None, True
    ctx = validate_session(db_path, token)
    if not ctx:
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
        return None, True
    if need_csrf and not _check_csrf(handler, token):
        return None, True
    return (db_path, ctx), False



def _allocate_next_delivery_seq(d, business_date: date) -> tuple[int, str]:
    """Ambil seq berikutnya secara atomik dari counter (pemanggil memegang BEGIN IMMEDIATE)."""
    today_str = business_date.isoformat()
    while True:
        row = d.execute(
            "INSERT INTO delivery_reference_counter(branch_id, business_date, next_seq) VALUES(?, ?, 1) "
            "ON CONFLICT(branch_id, business_date) DO UPDATE SET next_seq = next_seq + 1 RETURNING next_seq",
            (APPROVED_BRANCH, today_str),
        ).fetchone()
        seq = int(row[0])
        reference = _delivery_reference_for(business_date, seq)
        taken = d.execute(
            "SELECT "
            "(SELECT COUNT(*) FROM delivery WHERE ref = ?) + "
            "(SELECT COUNT(*) FROM delivery_reference_allocation WHERE reference = ?)",
            (reference, reference),
        ).fetchone()[0]
        if not taken:
            return seq, reference


def _handle_delivery_reference(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/delivery-reference — alokasikan nomor kiriman otomatis (F3-ENH-01).

    Request: { operation_id: string (identitas operasi stabil dari klien), shift?: int }
    Response: { ok, ref, business_date, seq, operation_id, reused?, refreshed?, consumed? }
    Alokasi terikat operator + shift aktif asli. Mengulang operation_id yang sama
    mengembalikan referensi yang sama. Alokasi yang belum dikonsumsi dan melewati
    pergantian tanggal bisnis diperbarui ke tanggal bisnis baru; alokasi yang sudah
    dikonsumsi tidak pernah berubah. Alokasi tidak mengubah stok dan bukan kiriman selesai.
    """
    parsed, err = _auth_ctx(handler)
    if err:
        return
    db_path, ctx = parsed
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    operation_id = body.get("operation_id")
    if not isinstance(operation_id, str) or not _DELIVERY_OPERATION_ID_RE.fullmatch(operation_id):
        _json_response(handler, 400, {"ok": False, "error": "operation_id kiriman tidak valid"})
        return
    shift_req = body.get("shift")
    if shift_req is not None and not _is_safe_int(shift_req, 0):
        _json_response(handler, 400, {"ok": False, "error": "shift harus bilangan bulat"})
        return
    today = _jakarta_today()
    today_str = today.isoformat()
    try:
        with _SHIFT_MUTATION_LOCK, closing(connect_validated(db_path)) as d:
            d.execute("BEGIN IMMEDIATE")
            active = d.execute(
                "select id from duty where user=? and closed is null", (ctx["user"],)
            ).fetchone()
            if not active:
                d.rollback()
                _json_response(handler, 409, {"ok": False, "error": "Tidak ada shift aktif milik Anda"})
                return
            shift_id = int(active[0])
            if shift_req is not None and shift_req != shift_id:
                d.rollback()
                _json_response(handler, 409, {"ok": False, "error": "Shift tidak cocok dengan shift aktif Anda"})
                return
            existing = d.execute(
                "select branch_id, business_date, seq, reference, operator, shift_id, consumed_at "
                "from delivery_reference_allocation where operation_id=?",
                (operation_id,),
            ).fetchone()
            if existing:
                if existing[4] != ctx["user"] or int(existing[5]) != shift_id:
                    d.rollback()
                    _json_response(handler, 409, {"ok": False, "error": "Alokasi kiriman milik operasi lain"})
                    return
                if existing[6] is not None:
                    d.rollback()
                    _json_response(handler, 200, {
                        "ok": True, "ref": existing[3], "business_date": existing[1],
                        "seq": int(existing[2]), "operation_id": operation_id,
                        "reused": True, "consumed": True,
                    })
                    return
                if existing[1] == today_str:
                    d.rollback()
                    _json_response(handler, 200, {
                        "ok": True, "ref": existing[3], "business_date": existing[1],
                        "seq": int(existing[2]), "operation_id": operation_id, "reused": True,
                    })
                    return
                # Draf belum diserahkan melewati pergantian tanggal: perbarui alokasi.
                seq, reference = _allocate_next_delivery_seq(d, today)
                d.execute(
                    "update delivery_reference_allocation set business_date=?, seq=?, reference=? where operation_id=?",
                    (today_str, seq, reference, operation_id),
                )
                d.commit()
                _json_response(handler, 200, {
                    "ok": True, "ref": reference, "business_date": today_str,
                    "seq": seq, "operation_id": operation_id, "refreshed": True,
                })
                return
            seq, reference = _allocate_next_delivery_seq(d, today)
            d.execute(
                "INSERT INTO delivery_reference_allocation"
                "(operation_id, branch_id, business_date, seq, reference, operator, shift_id) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (operation_id, APPROVED_BRANCH, today_str, seq, reference, ctx["user"], shift_id),
            )
            d.commit()
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Nomor kiriman gagal dibuat"})
        return
    _json_response(handler, 200, {
        "ok": True, "ref": reference, "business_date": today_str,
        "seq": seq, "operation_id": operation_id,
    })


def _handle_delivery(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/delivery — terima kiriman stok multi-item (EP-005, F3-EXT).

    Receive: {shift, ref, operation_id, items:[{catalog_id, quantity}],
    source?, note?} — qty ditolak (400). Satu header + detail per item +
    satu stock_movement 'masuk' per detail + konsumsi alokasi, atomik.
    Idempoten per operation_id+fingerprint; beda payload 409 tanpa mutasi
    kedua. Status: legacy {shift,ref,qty} tetap didukung; status baru
    {shift,ref,operation_id} empat outcome (recorded/not_recorded/
    unverifiable 200, conflict 409) — lihat API_CONTRACT §13.2.
    """
    parsed, err = _auth_ctx(handler)
    if err:
        return
    db_path, ctx = parsed
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return

    action = body.get("action", "receive")
    if action in ("list", "detail"):
        _handle_delivery_history(handler, body)
        return

    shift = body.get("shift")
    ref = body.get("ref")
    if not _is_safe_int(shift, 0):
        _json_response(handler, 400, {"ok": False, "error": "shift harus bilangan bulat"})
        return
    if not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,47}", ref):
        _json_response(handler, 400, {"ok": False, "error": "ref 1–48 karakter (huruf, angka, titik, garis)"})
        return

    if action == "status":
        if "qty" in body:
            # Status legacy {shift, ref, qty}: dipertahankan selama masa
            # kompatibilitas; qty adalah agregat SUM(detail) (API_CONTRACT §13.2).
            qty = body.get("qty")
            if type(qty) is not int or isinstance(qty, bool) or not (1 <= qty <= 1000000):
                _json_response(handler, 400, {"ok": False, "error": "qty harus bilangan bulat 1–1000000"})
                return
            try:
                with closing(connect_validated(db_path)) as d:
                    row = d.execute(
                        "select receiver,(select coalesce(sum(quantity),0) from delivery_item i "
                        "where i.duty_id=delivery.duty_id and i.ref=delivery.ref) "
                        "from delivery where duty_id=? and ref=?",
                        (shift, ref),
                    ).fetchone()
                    if not row:
                        state = "not_recorded"
                    elif row[0] == ctx["user"] and row[1] == qty:
                        state = "recorded"
                    else:
                        state = "conflict"
            except sqlite3.Error:
                _json_response(handler, 503, {"ok": False, "error": "Status kiriman tidak tersedia"})
                return
            _json_response(handler, 200, {
                "ok": True, "action": "status", "shift": shift, "ref": ref,
                "qty": qty, "state": state,
            })
            return
        # Status baru {shift, ref, operation_id}: empat outcome (§13.2).
        # Backend tidak menghitung fingerprint dari request; fingerprint
        # tersimpan dikembalikan apa adanya (historis boleh null).
        operation_id = body.get("operation_id")
        if not isinstance(operation_id, str) or not _DELIVERY_OPERATION_ID_RE.fullmatch(operation_id):
            _json_response(handler, 400, {"ok": False, "error": "operation_id kiriman wajib untuk memeriksa status kiriman"})
            return
        try:
            with closing(connect_validated(db_path)) as d:
                head = d.execute(
                    "select receiver,operation_id,payload_fingerprint from delivery where duty_id=? and ref=?",
                    (shift, ref),
                ).fetchone()
                if head is None:
                    _json_response(handler, 200, {"ok": True, "action": "status", "state": "not_recorded", "ref": ref, "fingerprint": None, "items": []})
                    return
                if head[0] != ctx["user"]:
                    _json_response(handler, 409, {"ok": False, "action": "status", "state": "conflict", "ref": ref})
                    return
                alloc_op = d.execute(
                    "select operation_id,reference,operator,shift_id,consumed_at from delivery_reference_allocation where operation_id=?",
                    (operation_id,),
                ).fetchone()
                alloc_ref = d.execute(
                    "select operation_id,reference,operator,shift_id,consumed_at from delivery_reference_allocation where reference=?",
                    (ref,),
                ).fetchone()

                def _conflict():
                    _json_response(handler, 409, {"ok": False, "action": "status", "state": "conflict", "ref": ref})

                def _unverifiable():
                    _json_response(handler, 200, {"ok": True, "action": "status", "state": "unverifiable", "ref": ref, "fingerprint": None, "items": []})

                if head[1] is not None:
                    if head[1] != operation_id:
                        _conflict()
                        return
                    gate_ok = (
                        alloc_op is not None
                        and alloc_op[1] == ref
                        and alloc_op[2] == ctx["user"]
                        and alloc_op[2] == head[0]
                        and int(alloc_op[3]) == shift
                        and alloc_op[4] is not None
                    )
                    if not gate_ok:
                        if alloc_ref is not None and alloc_ref[4] is not None and alloc_ref[0] != operation_id:
                            _conflict()
                        else:
                            _unverifiable()
                        return
                    recorded_items = [
                        {"catalog_id": r[0], "quantity": r[1]}
                        for r in d.execute(
                            "select catalog_id,quantity from delivery_item where duty_id=? and ref=? order by catalog_id",
                            (shift, ref),
                        ).fetchall()
                    ]
                    _json_response(handler, 200, {"ok": True, "action": "status", "state": "recorded", "ref": ref, "fingerprint": head[2], "items": recorded_items})
                    return
                # Header historis ber-operation_id NULL: NULL bukan wildcard.
                if alloc_op is not None and alloc_op[4] is None:
                    _conflict()
                    return
                if alloc_ref is not None and alloc_ref[4] is not None and alloc_ref[0] != operation_id:
                    _conflict()
                    return
                _unverifiable()
                return
        except sqlite3.Error:
            _json_response(handler, 503, {"ok": False, "error": "Status kiriman tidak tersedia"})
            return
    if action != "receive":
        _json_response(handler, 400, {"ok": False, "error": "action kiriman tidak dikenal"})
        return
    if "qty" in body:
        _json_response(handler, 400, {"ok": False, "error": "Penerimaan baru wajib memakai items; qty tidak lagi diterima"})
        return
    operation_id = body.get("operation_id")
    if not isinstance(operation_id, str) or not _DELIVERY_OPERATION_ID_RE.fullmatch(operation_id):
        _json_response(handler, 400, {"ok": False, "error": "operation_id kiriman wajib untuk menerima kiriman"})
        return
    source = body.get("source")
    note = body.get("note")
    if source is not None and not isinstance(source, str):
        _json_response(handler, 400, {"ok": False, "error": "source harus teks"})
        return
    if note is not None and not isinstance(note, str):
        _json_response(handler, 400, {"ok": False, "error": "note harus teks"})
        return
    for _text_value in (source, note):
        if isinstance(_text_value, str):
            try:
                _text_value.encode("utf-8")
            except UnicodeEncodeError:
                _json_response(handler, 400, {"ok": False, "error": "source/note harus teks UTF-8 valid"})
                return
    raw_items = body.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        _json_response(handler, 400, {"ok": False, "error": "items wajib array non-kosong"})
        return
    items = []
    seen_catalog = set()
    for entry in raw_items:
        if not isinstance(entry, dict):
            _json_response(handler, 400, {"ok": False, "error": "item harus objek catalog_id dan quantity"})
            return
        cid = entry.get("catalog_id")
        quantity = entry.get("quantity")
        if type(cid) is not int or isinstance(cid, bool) or not _is_safe_int(cid, 0):
            _json_response(handler, 400, {"ok": False, "error": "catalog_id harus bilangan bulat"})
            return
        if type(quantity) is not int or isinstance(quantity, bool) or not (1 <= quantity <= 1000000):
            _json_response(handler, 400, {"ok": False, "error": "quantity harus bilangan bulat 1–1000000"})
            return
        if cid in seen_catalog:
            _json_response(handler, 400, {"ok": False, "error": "catalog_id duplikat dalam satu kiriman"})
            return
        seen_catalog.add(cid)
        items.append({"catalog_id": cid, "quantity": quantity})
    fingerprint = _delivery_fingerprint(APPROVED_BRANCH, shift, ctx["user"], ref, source, note, items)
    sorted_items = sorted(items, key=lambda x: x["catalog_id"])
    resp_items = []

    try:
        with _SHIFT_MUTATION_LOCK, closing(connect_validated(db_path)) as d:
            d.execute("BEGIN IMMEDIATE")
            prev = d.execute(
                "select receiver, operation_id, payload_fingerprint from delivery where duty_id=? and ref=?",
                (shift, ref),
            ).fetchone()
            if prev:
                if prev[0] != ctx["user"] or prev[1] is None or prev[1] != operation_id:
                    d.rollback()
                    _json_response(
                        handler, 409,
                        {"ok": False, "error": "Nomor kiriman sudah digunakan; periksa data."},
                    )
                    return
                prev_items = [
                    {"catalog_id": r[0], "quantity": r[1]}
                    for r in d.execute(
                        "select catalog_id,quantity from delivery_item where duty_id=? and ref=? order by catalog_id",
                        (shift, ref),
                    ).fetchall()
                ]
                if prev[2] is not None:
                    is_duplicate = prev[2] == fingerprint
                else:
                    # Fingerprint historis NULL tidak pernah dikarang dan
                    # kesamaan items bukan bukti kesamaan payload penuh.
                    is_duplicate = False
                if not is_duplicate:
                    d.rollback()
                    _json_response(
                        handler, 409,
                        {"ok": False, "error": "Nomor kiriman sudah digunakan; periksa data."},
                    )
                    return
                # Idempoten: operation_id + payload sama → tidak ada mutasi baru.
                dup_stock = stock(d)
                dup_items = [
                    {"catalog_id": i["catalog_id"], "quantity": i["quantity"], "system_quantity": _catalog_balance(d, i["catalog_id"])}
                    for i in prev_items
                ]
                d.rollback()
                _json_response(handler, 200, {"ok": True, "ref": ref, "duplicate": True, "stock": dup_stock, "items": dup_items})
                return
            if not d.execute(
                "select 1 from duty where id=? and user=? and closed is null",
                (shift, ctx["user"]),
            ).fetchone():
                d.rollback()
                _json_response(handler, 409, {"ok": False, "error": "Shift kasir tidak aktif"})
                return
            alloc = d.execute(
                "select operation_id, operator, shift_id, consumed_at from delivery_reference_allocation where reference=?",
                (ref,),
            ).fetchone()
            if (
                alloc is None
                or alloc[0] != operation_id
                or alloc[1] != ctx["user"]
                or int(alloc[2]) != shift
                or alloc[3] is not None
            ):
                d.rollback()
                _json_response(handler, 409, {"ok": False, "error": "Nomor kiriman tidak terdaftar untuk operasi ini"})
                return
            catalog_rows = {}
            for item in sorted_items:
                crow = d.execute(
                    "select name,unit,branch_id,is_active,stock_mode from catalog where id=?",
                    (item["catalog_id"],),
                ).fetchone()
                if crow is None or crow[2] != APPROVED_BRANCH or crow[3] != 1 or crow[4] != "independent":
                    d.rollback()
                    _json_response(handler, 400, {"ok": False, "error": "Produk kiriman tidak memenuhi syarat penerimaan"})
                    return
                catalog_rows[item["catalog_id"]] = crow
            d.execute(
                "INSERT INTO delivery(duty_id,ref,receiver,source,received_at,operation_id,payload_fingerprint,note) "
                "VALUES(?,?,?,?,CURRENT_TIMESTAMP,?,?,?)",
                (shift, ref, ctx["user"], source, operation_id, fingerprint, note),
            )
            for item in sorted_items:
                mov = d.execute(
                    "INSERT INTO stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                    "VALUES('PLAJU',?,'masuk',?,?,?,?)",
                    (item["catalog_id"], item["quantity"], ctx["user"], ref, "Stok masuk kiriman"),
                )
                crow = catalog_rows[item["catalog_id"]]
                d.execute(
                    "INSERT INTO delivery_item(duty_id,ref,catalog_id,quantity,historical_name,unit_snapshot,stock_movement_id) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (shift, ref, item["catalog_id"], item["quantity"], crow[0], crow[1], mov.lastrowid),
                )
            consumed = d.execute(
                "UPDATE delivery_reference_allocation SET consumed_at=current_timestamp "
                "WHERE operation_id=? AND reference=? AND consumed_at IS NULL",
                (operation_id, ref),
            )
            if consumed.rowcount != 1:
                d.rollback()
                _json_response(handler, 409, {"ok": False, "error": "Nomor kiriman tidak terdaftar untuk operasi ini"})
                return
            final_stock = stock(d)
            resp_items = [
                {"catalog_id": i["catalog_id"], "quantity": i["quantity"], "system_quantity": _catalog_balance(d, i["catalog_id"])}
                for i in sorted_items
            ]
            d.commit()
    except sqlite3.IntegrityError as exc:
        msg = str(exc)
        if "delivery_guard" in msg or "Shift kasir tidak aktif" in msg:
            _json_response(handler, 409, {"ok": False, "error": "Shift kasir tidak aktif"})
            return
        # Concurrent same-ref delivery: the winning transaction committed the
        # delivery; resolve as an idempotent duplicate without double stock.
        if "delivery" in msg.lower() or "unique" in msg.lower():
            try:
                with closing(connect_validated(db_path)) as d2:
                    prev = d2.execute(
                        "select receiver, operation_id, payload_fingerprint from delivery where duty_id=? and ref=?",
                        (shift, ref),
                    ).fetchone()
                    if prev and prev[0] == ctx["user"] and prev[1] == operation_id:
                        race_dup = prev[2] is not None and prev[2] == fingerprint
                        if race_dup:
                            race_resp = [
                                {"catalog_id": i["catalog_id"], "quantity": i["quantity"], "system_quantity": _catalog_balance(d2, i["catalog_id"])}
                                for i in sorted_items
                            ]
                            _json_response(handler, 200, {"ok": True, "ref": ref, "duplicate": True, "stock": stock(d2), "items": race_resp})
                            return
            except sqlite3.Error:
                pass
            _json_response(handler, 409, {"ok": False, "error": "Nomor kiriman sudah digunakan; periksa data."})
            return
        _json_response(handler, 400, {"ok": False, "error": msg})
        return
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Gagal menerima kiriman"})
        return
    _json_response(handler, 200, {"ok": True, "ref": ref, "duplicate": False, "stock": final_stock, "items": resp_items})


def _handle_preview_close(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/preview-close — pratinjau tutup tanpa mengubah data (EP-008).

    Request: { shift: int, expenses?: int }
    Response: { ok, expected, cash_sales, qr_sales, float_cash, expenses, stock }
    expected = float_cash + cash_sales - expenses. QRIS tidak masuk kas fisik.
    Hanya shift aktif milik operator; tidak ada mutasi.
    """
    parsed, err = _auth_ctx(handler)
    if err:
        return
    db_path, ctx = parsed
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    shift = body.get("shift")
    if not _is_safe_int(shift, 0):
        _json_response(handler, 400, {"ok": False, "error": "shift harus bilangan bulat"})
        return
    body_expenses = body.get("expenses")
    if "expenses" in body and not _is_safe_int(body_expenses, 0):
        _json_response(handler, 400, {"ok": False, "error": "expenses harus bilangan bulat >= 0"})
        return
    try:
        with closing(connect_validated(db_path)) as d:
            duty = d.execute(
                "select float_cash, expenses from duty where id=? and user=? and closed is null",
                (shift, ctx["user"]),
            ).fetchone()
            if not duty:
                _json_response(
                    handler, 409,
                    {"ok": False, "error": "Shift bukan milik kasir atau sudah ditutup"},
                )
                return
            cash_sales = d.execute(
                'select coalesce(sum(coalesce((select sum(i.subtotal) from sale_item i where i.sale_id=s.id), '
                's.cash_amount + s.qr_amount) - s.qr_amount),0) '
                'from sale s where s.duty_id=? and s.status="aktif"',
                (shift,),
            ).fetchone()[0]
            qr_sales = d.execute(
                'select coalesce(sum(qr_amount),0) from sale where duty_id=? and status="aktif" '
                'and payment_method in ("QRIS","Kombinasi")',
                (shift,),
            ).fetchone()[0]
            exp_val = body_expenses if "expenses" in body else (duty[1] if duty[1] is not None else 0)
            expected = duty[0] + cash_sales - exp_val
            holders = d.execute(
                "select id,name,unit from catalog where branch_id=? and is_active=1 "
                "and stock_mode='independent' order by id",
                (APPROVED_BRANCH,),
            ).fetchall()
            inventory_rows = []
            for holder in holders:
                cid = int(holder["id"])
                snap = inventory.independent_snapshot(d, cid)
                inventory_rows.append(
                    {
                        "catalog_id": cid,
                        "name": holder["name"],
                        "unit": holder["unit"],
                        "system_quantity": int(snap["projected_physical"]),
                        "book_stock": int(snap["book_stock"]),
                        "pending_delta": int(snap["pending_delta"]),
                        "projected_physical": int(snap["projected_physical"]),
                        "safe_available": int(snap["safe_available"]),
                    }
                )
            _json_response(
                handler, 200,
                {
                    "ok": True,
                    "expected": expected,
                    "cash_sales": cash_sales,
                    "qr_sales": qr_sales,
                    "float_cash": duty[0],
                    "expenses": exp_val,
                    "shift": shift,
                    "stock": stock(d),
                    "inventory": inventory_rows,
                },
            )
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Metrik tidak tersedia"})


def _handle_close(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/close — tutup shift (EP-007).

    Request: { shift, physical? (alias ID 5), inventory_counts?: [{catalog_id,
              physical_quantity}], preview_expected, preview_stock,
              preview_inventory?: [{catalog_id, system_quantity}],
              expenses, deposit, idempotency_key?, reason? }
    Response: { ok, expected, cash_diff, phys_diff }

    Audit penutupan mencatat seluruh stock holder independent (PRD
    AC-EXT-09 / API_CONTRACT §13.6). physical/preview_stock lama tetap
    diterima sebagai alias kompatibilitas untuk catalog ID 5; klien baru
    mengirim inventory_counts dan preview_inventory lengkap.
    """
    parsed, err = _auth_ctx(handler)
    if err:
        return
    db_path, ctx = parsed
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return

    shift = body.get("shift")
    physical = body.get("physical")
    expenses = body.get("expenses")
    deposit = body.get("deposit")
    if not _is_safe_int(shift, 0):
        _json_response(handler, 400, {"ok": False, "error": "shift harus bilangan bulat >= 0"})
        return
    for name, val in (("expenses", expenses), ("deposit", deposit)):
        if not _is_safe_int(val, 0):
            _json_response(handler, 400, {"ok": False, "error": f"{name} harus bilangan bulat >= 0"})
            return
    if physical is not None and not _is_safe_int(physical, 0):
        _json_response(handler, 400, {"ok": False, "error": "physical harus bilangan bulat >= 0"})
        return

    raw_counts = body.get("inventory_counts")
    counts: dict[int, int] | None = None
    if raw_counts is not None:
        if not isinstance(raw_counts, list) or not raw_counts:
            _json_response(handler, 400, {"ok": False, "error": "inventory_counts harus array tidak kosong"})
            return
        counts = {}
        for entry in raw_counts:
            if not isinstance(entry, dict):
                _json_response(handler, 400, {"ok": False, "error": "inventory_counts harus berisi objek catalog_id dan physical_quantity"})
                return
            cid = entry.get("catalog_id")
            qty = entry.get("physical_quantity")
            if type(cid) is not int or isinstance(cid, bool) or cid < 0 or not _is_safe_int(cid, 0):
                _json_response(handler, 400, {"ok": False, "error": "catalog_id pada inventory_counts harus bilangan bulat"})
                return
            if not _is_safe_int(qty, 0):
                _json_response(handler, 400, {"ok": False, "error": "physical_quantity harus bilangan bulat non-negatif"})
                return
            if cid in counts:
                _json_response(handler, 400, {"ok": False, "error": "catalog_id duplikat pada inventory_counts"})
                return
            counts[cid] = qty
    elif physical is None:
        _json_response(handler, 400, {"ok": False, "error": "Hitungan fisik stock holder wajib diisi"})
        return

    preview_expected = body.get("preview_expected")
    preview_stock = body.get("preview_stock")
    if "preview_expected" not in body or "preview_stock" not in body:
        _json_response(handler, 400, {"ok": False, "error": "Pratinjau tutup wajib dikonfirmasi sebelum menutup shift"})
        return
    if not _is_safe_int(preview_expected):
        _json_response(handler, 400, {"ok": False, "error": "preview_expected harus bilangan bulat"})
        return
    if not _is_safe_int(preview_stock, 0):
        _json_response(handler, 400, {"ok": False, "error": "preview_stock harus bilangan bulat >= 0"})
        return
    raw_preview_inventory = body.get("preview_inventory")
    preview_inventory: dict[int, int] | None = None
    if raw_preview_inventory is not None:
        if not isinstance(raw_preview_inventory, list) or not raw_preview_inventory:
            _json_response(handler, 400, {"ok": False, "error": "preview_inventory harus array tidak kosong"})
            return
        preview_inventory = {}
        for entry in raw_preview_inventory:
            if not isinstance(entry, dict):
                _json_response(handler, 400, {"ok": False, "error": "preview_inventory harus berisi objek catalog_id dan system_quantity"})
                return
            cid = entry.get("catalog_id")
            qty = entry.get("system_quantity")
            if type(cid) is not int or isinstance(cid, bool) or cid < 0 or not _is_safe_int(cid, 0):
                _json_response(handler, 400, {"ok": False, "error": "catalog_id pada preview_inventory harus bilangan bulat"})
                return
            if not _is_safe_int(qty, 0):
                _json_response(handler, 400, {"ok": False, "error": "system_quantity harus bilangan bulat non-negatif"})
                return
            if cid in preview_inventory:
                _json_response(handler, 400, {"ok": False, "error": "catalog_id duplikat pada preview_inventory"})
                return
            preview_inventory[cid] = qty

    reason_raw = body.get("reason")
    if reason_raw is not None and not isinstance(reason_raw, str):
        _json_response(handler, 400, {"ok": False, "error": "reason harus teks"})
        return
    reason = reason_raw.strip() if isinstance(reason_raw, str) else ""

    idem = body.get("idempotency_key")
    if idem is None:
        idem = f"close-{shift}-{physical if physical is not None else ''}-{deposit}-{ctx['user']}"
    elif not isinstance(idem, str) or not idem.strip() or len(idem) > 128:
        _json_response(handler, 400, {"ok": False, "error": "idempotency_key harus string non-kosong"})
        return
    idem = idem.strip()

    pending = None  # (status, payload) — dikirim SETELAH commit (AUD-06)
    try:
        with _SHIFT_MUTATION_LOCK, closing(connect_validated(db_path)) as d:
            d.execute("BEGIN IMMEDIATE")
            system = stock(d)
            duty = d.execute(
                "select float_cash from duty where id=? and user=? and closed is null",
                (shift, ctx["user"]),
            ).fetchone()
            if not duty:
                pending = (409, {"ok": False, "error": "Shift bukan milik kasir atau sudah ditutup"})
            else:
                holders = [
                    int(r[0])
                    for r in d.execute(
                        "select id from catalog where branch_id=? and is_active=1 "
                        "and stock_mode='independent' order by id",
                        (APPROVED_BRANCH,),
                    ).fetchall()
                ]
                books = {cid: _catalog_balance(d, cid) for cid in holders}
                projected_by_holder = {
                    cid: _projected_quantity(d, cid, books[cid]) for cid in holders
                }
                if counts is None:
                    # Legacy caller: scalar physical is alias for catalog ID 5;
                    # other holders are recorded at projected balance.
                    counts = {cid: projected_by_holder[cid] for cid in holders}
                    counts[SHARED_STOCK_ID] = int(physical)
                if set(counts) != set(holders) or SHARED_STOCK_ID not in counts:
                    pending = (400, {"ok": False, "error": "Hitungan fisik wajib lengkap tepat satu per stock holder independent aktif"})
                elif physical is not None and int(physical) != counts[SHARED_STOCK_ID]:
                    pending = (400, {"ok": False, "error": "physical harus sama dengan hitungan fisik ID 5 pada inventory_counts"})
                else:
                    cash_sales = d.execute(
                        'select coalesce(sum(coalesce((select sum(i.subtotal) from sale_item i where i.sale_id=s.id), '
                        's.cash_amount + s.qr_amount) - s.qr_amount),0) '
                        'from sale s where s.duty_id=? and s.status="aktif"',
                        (shift,),
                    ).fetchone()[0]
                    expected = duty[0] + cash_sales - expenses
                    cash_diff = deposit - expected
                    phys_diff = counts[SHARED_STOCK_ID] - system
                    any_phys_diff = any(
                        counts[cid] != projected_by_holder[cid] for cid in holders
                    )
                    preview_inventory_mismatch = False
                    if preview_inventory is not None:
                        preview_inventory_mismatch = (
                            set(preview_inventory) != set(holders)
                            or any(
                                preview_inventory.get(cid) != projected_by_holder[cid]
                                for cid in holders
                            )
                        )
                    if preview_expected != expected:
                        pending = (409, {"ok": False, "error": "Pratinjau kedaluwarsa; perbarui pratinjau sebelum menutup"})
                    elif preview_stock != system:
                        pending = (409, {"ok": False, "error": "Stok sistem berubah sejak pratinjau; perbarui pratinjau sebelum menutup"})
                    elif preview_inventory_mismatch:
                        pending = (409, {"ok": False, "error": "Pratinjau stok berubah; perbarui pratinjau sebelum menutup"})
                    elif (any_phys_diff or cash_diff != 0) and not reason:
                        pending = (400, {"ok": False, "error": "Alasan wajib diisi bila ada selisih stok atau kas"})
                    else:
                        projected5 = projected_by_holder[SHARED_STOCK_ID]
                        diff5 = counts[SHARED_STOCK_ID] - projected5
                        existing = d.execute(
                            "select duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,reporter "
                            "from stock_discrepancy where idempotency_key=?",
                            (idem,),
                        ).fetchone()
                        conflict = bool(existing) and (
                            existing[0] != shift
                            or existing[5] != ctx["user"]
                            or existing[1] != projected5
                            or existing[2] != counts[SHARED_STOCK_ID]
                            or existing[3] != diff5
                            or (existing[4] or "") != reason
                        )
                        if conflict:
                            pending = (409, {"ok": False, "error": "Kunci idempotensi sudah digunakan untuk operasi lain"})
                        elif existing:
                            pending = (409, {"ok": False, "error": "Penutupan duplikat untuk kunci idempotensi ini"})
                        else:
                            cur = d.execute(
                                "UPDATE duty SET closed=CURRENT_TIMESTAMP, sys_close=?, phys_close=?, "
                                "expenses=?, deposit=?, cash_diff_reason=? WHERE id=? AND user=? AND closed IS NULL",
                                (
                                    system,
                                    counts[SHARED_STOCK_ID],
                                    expenses,
                                    deposit,
                                    (reason or None) if cash_diff != 0 else None,
                                    shift,
                                    ctx["user"],
                                ),
                            )
                            if cur.rowcount != 1:
                                pending = (409, {"ok": False, "error": "Shift bukan milik kasir atau sudah ditutup"})
                            else:
                                holder_meta = {
                                    int(r[0]): (str(r[1]), str(r[2]))
                                    for r in d.execute(
                                        "select id,name,unit from catalog where branch_id=? "
                                        "and is_active=1 and stock_mode='independent'",
                                        (APPROVED_BRANCH,),
                                    ).fetchall()
                                }
                                inventory_diffs = []
                                for cid in holders:
                                    book = books[cid]
                                    projected = projected_by_holder[cid]
                                    phys = counts[cid]
                                    difference = phys - projected
                                    name, unit = holder_meta.get(cid, (f"Produk #{cid}", "pcs"))
                                    inventory_diffs.append({
                                        "catalog_id": cid,
                                        "name": name,
                                        "unit": unit,
                                        "system_quantity": projected,
                                        "physical_quantity": phys,
                                        "difference": difference,
                                    })
                                    count_reason = reason if difference != 0 else None
                                    count_cur = d.execute(
                                        "INSERT INTO duty_inventory_count(duty_id,catalog_id,stage,system_quantity,physical_quantity,difference,reason,counted_by) "
                                        "VALUES(?,?,'close',?,?,?,?,?)",
                                        (shift, cid, projected, phys, difference, count_reason, ctx["user"]),
                                    )
                                    count_id = count_cur.lastrowid
                                    active_case = _active_discrepancy(d, cid)
                                    if active_case is not None and phys == book:
                                        resolution_reason = (
                                            f"Stok fisik sesuai buku saat pemeriksaan penutupan; alasan: {reason}"
                                            if reason else "Stok fisik sesuai buku saat pemeriksaan penutupan"
                                        )
                                        d.execute(
                                            "UPDATE stock_discrepancy SET check_status='reconciled_without_adjustment', "
                                            "anchor_physical=?, anchor_book_stock=?, case_version=case_version+1, "
                                            "inventory_count_id=?, resolved_by=?, resolved_at=strftime('%Y-%m-%dT%H:%M:%SZ','now'), "
                                            "resolution_reason=? WHERE id=?",
                                            (phys, book, count_id, ctx["user"], resolution_reason[:500], active_case[0]),
                                        )
                                    elif active_case is not None:
                                        d.execute(
                                            "UPDATE stock_discrepancy SET duty_id=?, sys_stock_at_audit=?, phys_stock_at_audit=?, diff=?, "
                                            "reason=COALESCE(?, reason), anchor_physical=?, anchor_book_stock=?, case_version=case_version+1, inventory_count_id=? WHERE id=?",
                                            (shift, projected, phys, difference, reason or None, phys, book, count_id, active_case[0]),
                                        )
                                    elif phys != book:
                                        disc_key = idem if cid == SHARED_STOCK_ID else f"{idem}:{cid}"
                                        d.execute(
                                            "INSERT INTO stock_discrepancy"
                                            "(duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,reporter,reported_at,check_status,idempotency_key,catalog_id,inventory_count_id,anchor_physical,anchor_book_stock,case_version) "
                                            "VALUES(?,?,?,?,?,?,strftime('%Y-%m-%dT%H:%M:%SZ','now'),'pending',?,?,?,?,?,1)",
                                            (
                                                shift,
                                                book,
                                                phys,
                                                phys - book,
                                                reason,
                                                ctx["user"],
                                                disc_key,
                                                cid,
                                                count_id,
                                                phys,
                                                book,
                                            ),
                                        )
                                d.commit()
                                pending = {
                                    "ok": True,
                                    "expected": expected,
                                    "cash_diff": cash_diff,
                                    "phys_diff": phys_diff,
                                    "inventory_diffs": inventory_diffs,
                                }
                                pending = (200, pending)
    except sqlite3.IntegrityError as exc:
        _json_response(handler, 409, {"ok": False, "error": "Konflik data penutupan"})
        return
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Gagal menutup shift"})
        return
    if pending is not None:
        _json_response(handler, pending[0], pending[1])



# F3-C: Katalog (owner add/update, both list), komposisi paket, inventori
# (stock-movement), daftar selisih stok (owner).
# ---------------------------------------------------------------------------

def _normalize_catalog_name(value: Any) -> str:
    """Normalize a product name for duplicate comparison.

    Display names keep their original casing; uniqueness compares trimmed,
    lowercase, whitespace-collapsed names across every catalog row (including
    inactive rows), matching the audit rule for BUG-UAT-002.
    """
    if not isinstance(value, str):
        return ""
    return " ".join(value.strip().lower().split())


def _clean_catalog_name(value: str) -> str:
    return " ".join(value.strip().split())


def _catalog_name_exists(
    d: sqlite3.Connection,
    normalized: str,
    exclude_id: int | None = None,
) -> bool:
    for row in d.execute("select id, name from catalog").fetchall():
        if exclude_id is not None and int(row[0]) == int(exclude_id):
            continue
        if _normalize_catalog_name(row[1]) == normalized:
            return True
    return False


def _handle_catalog(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/catalog — manajemen katalog (EP-009).

    action=list: kasir lihat aktif & harga>0; owner lihat semua harga>0
    ditambah stok internal id 5 untuk pemilihan komponen (AUD-05).
    action=add/update: HANYA owner. Stok internal id 5 dilindungi dari
    mutasi katalog penjual. Paket baru selalu draft nonaktif; aktivasi
    eksplisit lewat update hanya bila komposisi kanoniknya tepat 5 x 8.
    Daftar kasir juga menyembunyikan paket legacy tak lengkap tanpa
    mengubah atau menghapus baris/histori lama. Sukses setelah commit.
    """
    parsed, err = _auth_ctx(handler)
    if err:
        return
    db_path, ctx = parsed
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    action = body.get("action")
    pending = None
    try:
        with closing(connect_validated(db_path)) as d, d:
            if action == "list":
                if ctx["role"] == ROLE_OWNER:
                    rows = d.execute(
                        "select c.id,c.name,c.price,c.type,c.unit,c.branch_id,c.is_active,c.photo_ref,"
                        "c.category_id,pc.name as category_name,c.stock_mode,c.is_internal "
                        "from catalog c left join product_category pc on pc.id=c.category_id "
                        "where c.price>0 or c.id=? order by c.id",
                        (SHARED_STOCK_ID,),
                    ).fetchall()
                else:
                    rows = d.execute(
                        "select c.id,c.name,c.price,c.type,c.unit,c.branch_id,c.is_active,c.photo_ref,"
                        "c.category_id,pc.name as category_name,c.stock_mode,c.is_internal "
                        "from catalog c left join product_category pc on pc.id=c.category_id "
                        "where c.is_active=1 and c.price>0 and ("
                        "  (c.type<>'paket' and c.stock_mode<>'shared_pool') or exists ("
                        "    select 1 from package_composition pc2 "
                        "    join catalog comp on comp.id=pc2.component_id "
                        "    where pc2.package_id=c.id and pc2.component_id=? and pc2.quantity=? "
                        "      and comp.is_active=1 and comp.stock_mode='independent'"
                        "  )"
                        ") order by c.id",
                        (SHARED_STOCK_ID, SHARED_STOCK_QTY),
                    ).fetchall()
                # Expose the inventory sellability flag so POS can also hide
                # shared_pool products without a valid composition (fail-closed).
                inventory_by_id = {
                    int(row["catalog_id"]): row for row in inventory.inventory_rows(d)
                }
                catalog_items = []
                for row in rows:
                    item = dict(row)
                    inventory_row = inventory_by_id.get(int(item["id"]))
                    if inventory_row is not None:
                        item["can_sell"] = bool(inventory_row["can_sell"])
                    catalog_items.append(item)
                pending = (200, {"ok": True, "catalog": catalog_items})
            elif action == "delivery-items":
                rows = d.execute(
                    "select id,name,unit,stock_mode,is_internal from catalog "
                    "where branch_id=? and is_active=1 and stock_mode='independent' order by id",
                    (APPROVED_BRANCH,),
                ).fetchall()
                pending = (200, {"ok": True, "catalog": [dict(r) for r in rows]})
            elif action == "add":
                if ctx["role"] != ROLE_OWNER:
                    pending = (403, {"ok": False, "error": "Akses ditolak; hanya owner"})
                else:
                    name = body.get("name")
                    clean_name = _clean_catalog_name(name) if isinstance(name, str) else ""
                    normalized_name = _normalize_catalog_name(name)
                    price = body.get("price")
                    cat_type = body.get("type", "paket")
                    unit = body.get("unit", "pcs")
                    branch = body.get("branch_id", APPROVED_BRANCH)
                    if branch != APPROVED_BRANCH:
                        pending = (400, {"ok": False, "error": "branch_id harus PLAJU"})
                    elif not clean_name:
                        pending = (400, {"ok": False, "error": "Nama produk wajib diisi"})
                    elif normalized_name == _normalize_catalog_name("Stok Gabungan Dimsum"):
                        pending = (400, {"ok": False, "error": "Nama stok internal tidak dapat digunakan"})
                    elif _catalog_name_exists(d, normalized_name):
                        pending = (409, {
                            "ok": False,
                            "error": "Nama produk sudah digunakan",
                            "code": "DUPLICATE_PRODUCT_NAME",
                        })
                    elif not _is_safe_int(price, 1):
                        pending = (400, {"ok": False, "error": "Harga harus bilangan bulat > 0"})
                    elif cat_type not in ("eceran", "paket"):
                        pending = (400, {"ok": False, "error": "Tipe produk tidak dikenal"})
                    elif not isinstance(unit, str) or not unit.strip():
                        pending = (400, {"ok": False, "error": "Unit wajib diisi"})
                    else:
                        # R01: create packages as inactive drafts. The request
                        # body cannot publish one by setting is_active.
                        initial_active = 0 if cat_type == "paket" else 1
                        stock_mode = body.get("stock_mode")
                        category_id = body.get("category_id")
                        if stock_mode is not None and stock_mode not in ("independent", "shared_pool", "untracked"):
                            pending = (400, {"ok": False, "error": "stock_mode tidak dikenal"})
                        elif cat_type == "eceran" and stock_mode == "shared_pool":
                            pending = (400, {
                                "ok": False,
                                "error": "Kombinasi tipe eceran dan stock_mode shared_pool tidak valid",
                                "code": "INVALID_STOCK_MODE",
                            })
                        elif initial_active == 1 and stock_mode is None:
                            pending = (400, {"ok": False, "error": "stock_mode wajib untuk produk aktif"})
                        elif (
                            category_id is None
                            or type(category_id) is not int
                            or isinstance(category_id, bool)
                            or not d.execute(
                                "select 1 from product_category where id=? and is_active=1", (category_id,)
                            ).fetchone()
                        ):
                            pending = (400, {"ok": False, "error": "Kategori wajib dipilih dan harus aktif untuk produk baru"})
                        else:
                            cur = d.execute(
                                "INSERT INTO catalog(name,price,type,unit,branch_id,is_active,stock_mode,category_id) VALUES(?,?,?,?,?,?,?,?)",
                                (clean_name, price, cat_type, unit.strip(), branch, initial_active, stock_mode, category_id),
                            )
                            pending = (200, {"ok": True, "id": cur.lastrowid})
            elif action == "update":
                if ctx["role"] != ROLE_OWNER:
                    pending = (403, {"ok": False, "error": "Akses ditolak; hanya owner"})
                else:
                    cid = body.get("id")
                    name = body.get("name")
                    clean_name = _clean_catalog_name(name) if isinstance(name, str) else ""
                    normalized_name = _normalize_catalog_name(name)
                    price = body.get("price")
                    is_active = body.get("is_active")
                    if not _is_safe_int(cid, 0):
                        pending = (400, {"ok": False, "error": "id harus bilangan bulat"})
                    elif cid == SHARED_STOCK_ID:
                        pending = (400, {"ok": False, "error": "Stok internal gabungan tidak dapat diubah sebagai produk"})
                    elif not clean_name:
                        pending = (400, {"ok": False, "error": "Nama produk wajib diisi"})
                    elif normalized_name == _normalize_catalog_name("Stok Gabungan Dimsum"):
                        pending = (400, {"ok": False, "error": "Nama stok internal tidak dapat digunakan"})
                    elif not _is_safe_int(price, 1):
                        pending = (400, {"ok": False, "error": "Harga harus bilangan bulat > 0"})
                    elif type(is_active) is not int or isinstance(is_active, bool) or is_active not in (0, 1):
                        pending = (400, {"ok": False, "error": "is_active harus 0 atau 1"})
                    else:
                        existing = d.execute(
                            "SELECT type,stock_mode,category_id,name,unit FROM catalog WHERE id=?", (cid,)
                        ).fetchone()
                        if existing is None:
                            pending = (404, {"ok": False, "error": "Produk tidak ditemukan"})
                        else:
                            existing_type = existing[0]
                            existing_mode = existing[1]
                            existing_category = existing[2]
                            existing_name = existing[3]
                            existing_unit = existing[4]
                            # Existing legacy duplicates must remain editable
                            # without renaming; only a changed name is checked.
                            if (
                                normalized_name != _normalize_catalog_name(existing_name)
                                and _catalog_name_exists(d, normalized_name, exclude_id=int(cid) if isinstance(cid, int) else None)
                            ):
                                pending = (409, {
                                    "ok": False,
                                    "error": "Nama produk sudah digunakan",
                                    "code": "DUPLICATE_PRODUCT_NAME",
                                })
                            else:
                                final_mode = body.get("stock_mode", existing_mode)
                                final_category = body.get("category_id", existing_category)
                                final_type = body.get("type", existing_type)
                                final_unit = body.get("unit", existing_unit)
                                clean_unit = final_unit.strip() if isinstance(final_unit, str) else ""
                                has_history = bool(
                                    d.execute("select 1 from sale_item where catalog_id=? limit 1", (cid,)).fetchone()
                                    or d.execute("select 1 from stock_movement where catalog_id=? limit 1", (cid,)).fetchone()
                                )
                                if final_type not in ("eceran", "paket"):
                                    pending = (400, {"ok": False, "error": "Tipe produk tidak dikenal"})
                                elif not clean_unit:
                                    pending = (400, {"ok": False, "error": "Unit wajib diisi"})
                                elif final_mode is not None and final_mode not in ("independent", "shared_pool", "untracked"):
                                    pending = (400, {"ok": False, "error": "stock_mode tidak dikenal"})
                                elif (
                                    final_type == "eceran"
                                    and final_mode == "shared_pool"
                                    and (existing_type != "eceran" or existing_mode != "shared_pool" or is_active == 1)
                                ):
                                    pending = (400, {
                                        "ok": False,
                                        "error": "Kombinasi tipe eceran dan stock_mode shared_pool tidak valid",
                                        "code": "INVALID_STOCK_MODE",
                                    })
                                elif is_active == 1 and final_mode not in ("independent", "shared_pool", "untracked"):
                                    pending = (400, {"ok": False, "error": "stock_mode valid wajib sebelum produk diaktifkan"})
                                elif has_history and (
                                    final_type != existing_type
                                    or clean_unit != existing_unit
                                    or final_mode != existing_mode
                                ):
                                    pending = (400, {"ok": False, "error": "Tipe, unit, atau stock_mode tidak dapat diubah setelah histori penjualan atau mutasi"})
                                elif "category_id" in body and (
                                    final_category is None
                                    or type(final_category) is not int
                                    or isinstance(final_category, bool)
                                    or not d.execute(
                                        "select 1 from product_category where id=? and is_active=1", (final_category,)
                                    ).fetchone()
                                ):
                                    pending = (400, {"ok": False, "error": "Kategori tidak dikenal atau tidak aktif"})
                                elif is_active == 1 and final_type == "paket" and not d.execute(
                                    "SELECT 1 FROM package_composition WHERE package_id=? AND component_id=? AND quantity=?",
                                    (cid, SHARED_STOCK_ID, SHARED_STOCK_QTY),
                                ).fetchone():
                                    pending = (400, {"ok": False, "error": "Paket aktif membutuhkan komposisi kanonik stok gabungan 5 x 8"})
                                else:
                                    cur = d.execute(
                                        "UPDATE catalog SET name=?, price=?, type=?, unit=?, is_active=?, stock_mode=?, category_id=? WHERE id=?",
                                        (clean_name, price, final_type, clean_unit, is_active, final_mode, final_category, cid),
                                    )
                                    if cur.rowcount != 1:
                                        pending = (404, {"ok": False, "error": "Produk tidak ditemukan"})
                                    else:
                                        pending = (200, {"ok": True})
            else:
                pending = (400, {"ok": False, "error": "action tidak dikenal"})
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Katalog tidak tersedia"})
        return
    if pending is not None:
        _json_response(handler, pending[0], pending[1])




def _handle_product_category(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/product-category — master kategori produk (EP-NEW-008, §13.6).

    list: semua peran terautentikasi. add/update: owner only. Nama wajib
    non-kosong dan unik setelah trim/normalisasi case-insensitive. Kategori
    tidak dihapus; nonaktifkan lewat update is_active=0.
    """
    parsed, err = _auth_ctx(handler)
    if err:
        return
    db_path, ctx = parsed
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    action = body.get("action")
    pending = None
    try:
        with closing(connect_validated(db_path)) as d, d:
            if action == "list":
                rows = d.execute(
                    "select id,name,is_active from product_category order by id"
                ).fetchall()
                pending = (200, {"ok": True, "categories": [dict(r) for r in rows]})
            elif action in ("add", "update"):
                if ctx["role"] != ROLE_OWNER:
                    pending = (403, {"ok": False, "error": "Akses ditolak; hanya owner"})
                else:
                    name = body.get("name")
                    cid = body.get("id")
                    if action == "update" and not _is_safe_int(cid, 0):
                        pending = (400, {"ok": False, "error": "id harus bilangan bulat"})
                    elif action == "update" and not d.execute(
                        "select 1 from product_category where id=?", (cid,)
                    ).fetchone():
                        pending = (404, {"ok": False, "error": "Kategori tidak ditemukan"})
                    elif name is not None and (not isinstance(name, str) or not name.strip()):
                        pending = (400, {"ok": False, "error": "Nama kategori wajib diisi"})
                    elif name is None and action == "add":
                        pending = (400, {"ok": False, "error": "Nama kategori wajib diisi"})
                    elif "is_active" in body and (type(body.get("is_active")) is not int or body.get("is_active") not in (0, 1)):
                        pending = (400, {"ok": False, "error": "is_active harus 0 atau 1"})
                    else:
                        clean = name.strip() if isinstance(name, str) else None
                        clash = None
                        if clean is not None:
                            if action == "add":
                                clash = d.execute(
                                    "select 1 from product_category where lower(name)=lower(?)", (clean,)
                                ).fetchone()
                            else:
                                clash = d.execute(
                                    "select 1 from product_category where lower(name)=lower(?) and id<>?",
                                    (clean, cid),
                                ).fetchone()
                        if clash:
                            pending = (400, {"ok": False, "error": "Nama kategori sudah digunakan"})
                        elif action == "add":
                            cur = d.execute(
                                "insert into product_category(name,is_active) values(?,?)",
                                (clean, body.get("is_active", 1)),
                            )
                            pending = (200, {"ok": True, "id": cur.lastrowid})
                        else:
                            if clean is not None:
                                d.execute("update product_category set name=? where id=?", (clean, cid))
                            if "is_active" in body:
                                d.execute(
                                    "update product_category set is_active=? where id=?",
                                    (body.get("is_active"), cid),
                                )
                            pending = (200, {"ok": True})
            else:
                pending = (400, {"ok": False, "error": "action tidak dikenal"})
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Kategori tidak tersedia"})
        return
    if pending is not None:
        _json_response(handler, pending[0], pending[1])


def _handle_package_composition(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/package-composition — komposisi paket (EP-010).

    Model bisnis yang disetujui: setiap paket mengonsumsi stok internal
    gabungan (catalog id 5) sebanyak 8 unit. Komposisi paket->paket,
    referensi diri, komponen tak dikenal, dan kuantitas selain 8 ditolak
    (AUD-05). Komposisi boleh dibuat pada paket draft nonaktif agar dapat
    divalidasi sebelum aktivasi eksplisit (R01); compose tidak menerbitkan
    paket. ID 0 diterima bila produknya ada. Sukses setelah commit.
    """
    parsed, err = _auth_ctx(handler)
    if err:
        return
    db_path, ctx = parsed
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    action = body.get("action")
    pending = None
    try:
        with closing(connect_validated(db_path)) as d, d:
            if action == "list":
                rows = d.execute(
                    "select pc.package_id, pc.component_id, c.name as component_name, pc.quantity "
                    "from package_composition pc join catalog c on c.id=pc.component_id "
                    "order by pc.package_id, pc.component_id"
                ).fetchall()
                pending = (200, {"ok": True, "package_composition": [dict(r) for r in rows]})
            elif action == "add":
                if ctx["role"] != ROLE_OWNER:
                    pending = (403, {"ok": False, "error": "Akses ditolak; hanya owner"})
                else:
                    pkg = body.get("package_id")
                    comp = body.get("component_id")
                    qty = body.get("quantity", 1)
                    if not _is_safe_int(pkg, 0) or not _is_safe_int(comp, 0) or not _is_safe_int(qty, 0):
                        pending = (400, {"ok": False, "error": "package_id, component_id, quantity harus bilangan bulat"})
                    elif pkg == comp:
                        pending = (400, {"ok": False, "error": "Paket tidak dapat menjadi komponen dirinya sendiri"})
                    elif comp != SHARED_STOCK_ID:
                        pending = (400, {"ok": False, "error": "Komponen paket hanya stok internal gabungan"})
                    elif qty != SHARED_STOCK_QTY:
                        pending = (400, {"ok": False, "error": "Jumlah komponen stok gabungan harus 8"})
                    else:
                        pkg_row = d.execute("select type,branch_id,is_active from catalog where id=?", (pkg,)).fetchone()
                        comp_row = d.execute("select type,branch_id,is_active from catalog where id=?", (comp,)).fetchone()
                        if not pkg_row or not comp_row:
                            pending = (400, {"ok": False, "error": "Paket atau komponen tidak ditemukan"})
                        elif pkg_row[0] != "paket" or pkg_row[1] != APPROVED_BRANCH:
                            pending = (400, {"ok": False, "error": "Paket harus produk paket PLAJU"})
                        elif comp_row[1] != APPROVED_BRANCH:
                            pending = (400, {"ok": False, "error": "Komponen harus cabang PLAJU"})
                        else:
                            try:
                                d.execute(
                                    "INSERT INTO package_composition(package_id, component_id, quantity) VALUES(?,?,?)",
                                    (pkg, comp, qty),
                                )
                                pending = (200, {"ok": True})
                            except sqlite3.IntegrityError:
                                pending = (409, {"ok": False, "error": "Komposisi sudah ada"})
            else:
                pending = (400, {"ok": False, "error": "action tidak dikenal"})
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Komposisi tidak tersedia"})
        return
    if pending is not None:
        _json_response(handler, pending[0], pending[1])




def _handle_stock_movement(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/stock-movement — riwayat mutasi stok (EP-015), semua peran baca.

    Request: { limit?: int, offset?: int }
    Response: { ok, stock_movement: [...] }
    """
    parsed, err = _auth_ctx(handler)
    if err:
        return
    db_path, ctx = parsed
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    limit = body.get("limit", 50)
    offset = body.get("offset", 0)
    if type(limit) is not int or isinstance(limit, bool) or not (1 <= limit <= 500):
        _json_response(handler, 400, {"ok": False, "error": "limit harus 1–500"})
        return
    if type(offset) is not int or isinstance(offset, bool) or offset < 0:
        _json_response(handler, 400, {"ok": False, "error": "offset harus bilangan bulat >= 0"})
        return
    try:
        with closing(connect_validated(db_path)) as d:
            rows = d.execute(
                "select id, branch_id, catalog_id, type, quantity, time, actor, reference_id, reason "
                "from stock_movement where branch_id='PLAJU' order by id desc limit ? offset ?",
                (limit, offset),
            ).fetchall()
            _json_response(handler, 200, {"ok": True, "stock_movement": [dict(r) for r in rows]})
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Riwayat stok tidak tersedia"})


def _handle_delivery_history(handler: BaseHTTPRequestHandler, body: dict | None = None) -> None:
    """POST /api/delivery action=list/detail — read-only KRM history (F-01)."""
    parsed, err = _auth_ctx(handler)
    if err:
        return
    db_path, ctx = parsed
    if body is None:
        try:
            body = _parse_json(handler)
        except ValueError as exc:
            _json_response(handler, 400, {"ok": False, "error": str(exc)})
            return
    action = body.get("action")
    if action not in ("list", "detail"):
        _json_response(handler, 400, {"ok": False, "error": "action list atau detail diperlukan"})
        return
    owner = ctx["role"] == ROLE_OWNER
    try:
        with closing(connect_validated(db_path)) as d:
            if action == "list":
                limit = body.get("limit", 50)
                offset = body.get("offset", 0)
                if type(limit) is not int or isinstance(limit, bool) or not (1 <= limit <= 200):
                    _json_response(handler, 400, {"ok": False, "error": "limit harus 1–200"})
                    return
                if type(offset) is not int or isinstance(offset, bool) or offset < 0:
                    _json_response(handler, 400, {"ok": False, "error": "offset harus bilangan bulat >= 0"})
                    return
                scope = "1=1" if owner else "u.user=?"
                args = () if owner else (ctx["user"],)
                new_rows = d.execute(
                    "select d.duty_id as shift_id,d.ref,d.receiver,d.received_at,d.source,d.note,"
                    "d.operation_id,count(i.catalog_id) as item_count,"
                    "coalesce(sum(i.quantity),0) as total_quantity "
                    "from delivery d join duty u on u.id=d.duty_id "
                    "left join delivery_item i on i.duty_id=d.duty_id and i.ref=d.ref "
                    f"where {scope} group by d.duty_id,d.ref "
                    "order by d.received_at desc, d.duty_id desc",
                    args,
                ).fetchall()
                legacy_rows = d.execute(
                    "select l.duty_id as shift_id,l.ref,l.receiver,l.received_at,l.source,"
                    "null as note,null as operation_id,1 as item_count,l.qty as total_quantity "
                    "from delivery_legacy l join duty u on u.id=l.duty_id "
                    f"where {scope} order by l.received_at desc, l.duty_id desc",
                    args,
                ).fetchall()
                rows = [dict(r) for r in new_rows] + [dict(r) for r in legacy_rows]
                rows.sort(key=lambda r: (str(r["received_at"] or ""), int(r["shift_id"])), reverse=True)
                page = rows[offset:offset + limit]
                _json_response(
                    handler,
                    200,
                    {
                        "ok": True,
                        "items": page,
                        "total": len(rows),
                        "limit": limit,
                        "offset": offset,
                    },
                )
                return

            shift = body.get("shift")
            ref = body.get("ref")
            if not _is_safe_int(shift, 0):
                _json_response(handler, 400, {"ok": False, "error": "shift harus bilangan bulat"})
                return
            if not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,47}", ref):
                _json_response(handler, 400, {"ok": False, "error": "ref 1–48 karakter (huruf, angka, titik, garis)"})
                return
            scope = "1=1" if owner else "u.user=?"
            args = () if owner else (ctx["user"],)
            head = d.execute(
                "select d.duty_id as shift_id,d.ref,d.receiver,d.received_at,d.source,d.note,"
                "d.operation_id,d.payload_fingerprint "
                "from delivery d join duty u on u.id=d.duty_id "
                f"where d.duty_id=? and d.ref=? and {scope}",
                (shift, ref, *args),
            ).fetchone()
            if head is not None:
                items = d.execute(
                    "select catalog_id,quantity,historical_name,unit_snapshot,stock_movement_id "
                    "from delivery_item where duty_id=? and ref=? order by catalog_id",
                    (shift, ref),
                ).fetchall()
                _json_response(
                    handler,
                    200,
                    {
                        "ok": True,
                        "header": dict(head),
                        "items": [dict(r) for r in items],
                        "legacy": False,
                    },
                )
                return
            legacy = d.execute(
                "select l.duty_id as shift_id,l.ref,l.receiver,l.qty,l.source,l.received_at "
                "from delivery_legacy l join duty u on u.id=l.duty_id "
                f"where l.duty_id=? and l.ref=? and {scope}",
                (shift, ref, *args),
            ).fetchone()
            if legacy is None:
                _json_response(handler, 404, {"ok": False, "error": "Penerimaan tidak ditemukan"})
                return
            _json_response(
                handler,
                200,
                {
                    "ok": True,
                    "header": dict(legacy),
                    "items": [
                        {
                            "catalog_id": 5,
                            "quantity": int(legacy["qty"]),
                            "historical_name": "Stok Gabungan Dimsum",
                            "unit_snapshot": "buah",
                            "stock_movement_id": None,
                        }
                    ],
                    "legacy": True,
                },
            )
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Riwayat kiriman tidak tersedia"})


def _handle_inventory(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/inventory action=list — read-only balance/availability (F-02)."""
    parsed, err = _auth_ctx(handler)
    if err:
        return
    db_path, ctx = parsed
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    if body.get("action", "list") != "list":
        _json_response(handler, 400, {"ok": False, "error": "action list diperlukan"})
        return
    try:
        with closing(connect_validated(db_path)) as d:
            rows = inventory.inventory_rows(d)
            payload: dict[str, Any] = {"ok": True, "inventory": rows}
            if ctx["role"] == ROLE_OWNER:
                payload["initial_balance"] = initial_inventory.status(d)
            _json_response(handler, 200, payload)
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Inventori tidak tersedia"})


def _handle_initial_inventory(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/initial-inventory — one-time production opening balance (owner)."""
    parsed, err = _auth_ctx(handler)
    if err:
        return
    db_path, ctx = parsed
    if ctx["role"] != ROLE_OWNER:
        _json_response(handler, 403, {"ok": False, "error": "Akses ditolak; hanya owner"})
        return
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    if not isinstance(body, dict):
        _json_response(handler, 400, {"ok": False, "error": "Data saldo awal tidak valid"})
        return
    action = body.get("action", "record" if "items" in body else "status")
    try:
        if action == "status":
            with closing(connect_validated(db_path)) as d:
                _json_response(handler, 200, {"ok": True, "initial_balance": initial_inventory.status(d)})
            return
        if action != "record":
            _json_response(handler, 400, {"ok": False, "error": "action status atau record diperlukan"})
            return
        status, payload = initial_inventory.record(db_path, ctx, body)
        _json_response(handler, status, payload)
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Saldo awal tidak tersedia"})


def _handle_stock_discrepancy(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/stock-discrepancy — discrepancy workflow (F5-01..03), owner only.

    Actions: list, get, approve, reject, recount.
    Request: { action, case_id?, case_version?, check_status?, reason?,
               physical_quantity?, note? }
    Response: { ok, discrepancies | discrepancy | discrepancy ... }
    """
    parsed, err = _auth_ctx(handler)
    if err:
        return
    db_path, ctx = parsed
    if ctx["role"] != ROLE_OWNER:
        _json_response(handler, 403, {"ok": False, "error": "Akses ditolak; hanya owner"})
        return
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    action = body.get("action", "list")
    try:
        if action == "list":
            status = body.get("check_status")
            if status is not None and status not in (
                "pending", "recount_required", "approved", "rejected",
                "reconciled_without_adjustment", "superseded",
            ):
                _json_response(handler, 400, {"ok": False, "error": "check_status tidak dikenal"})
                return
            with closing(connect_validated(db_path)) as d:
                payload = f5.list_discrepancies(d, status)
            _json_response(handler, 200, payload)
            return
        if action == "get":
            case_id = body.get("case_id")
            if isinstance(case_id, bool) or not isinstance(case_id, int):
                _json_response(handler, 400, {"ok": False, "error": "case_id harus bilangan bulat"})
                return
            with closing(connect_validated(db_path)) as d:
                payload = f5.get_discrepancy(d, case_id)
            _json_response(handler, 200, payload)
            return
        if action == "approve":
            case_id = body.get("case_id")
            case_version = body.get("case_version")
            anchor_physical = body.get("anchor_physical")
            anchor_book_stock = body.get("anchor_book_stock")
            if isinstance(case_id, bool) or not isinstance(case_id, int):
                _json_response(handler, 400, {"ok": False, "error": "case_id harus bilangan bulat"})
                return
            if isinstance(case_version, bool) or not isinstance(case_version, int):
                _json_response(handler, 400, {"ok": False, "error": "case_version harus bilangan bulat"})
                return
            for label, value in (("anchor_physical", anchor_physical), ("anchor_book_stock", anchor_book_stock)):
                if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
                    _json_response(handler, 400, {"ok": False, "error": f"{label} harus bilangan bulat"})
                    return
            status, payload = f5.approve_discrepancy(
                db_path, ctx, case_id, case_version, body.get("reason"),
                anchor_physical, anchor_book_stock,
                )
            _json_response(handler, status, payload)
            return
        if action == "reject":
            case_id = body.get("case_id")
            case_version = body.get("case_version")
            if isinstance(case_id, bool) or not isinstance(case_id, int):
                _json_response(handler, 400, {"ok": False, "error": "case_id harus bilangan bulat"})
                return
            if case_version is not None and (
                isinstance(case_version, bool) or not isinstance(case_version, int)
            ):
                _json_response(handler, 400, {"ok": False, "error": "case_version harus bilangan bulat"})
                return
            status, payload = f5.reject_discrepancy(
                db_path, ctx, case_id, case_version, body.get("reason") or ""
            )
            _json_response(handler, status, payload)
            return
        if action == "recount":
            case_id = body.get("case_id")
            physical_quantity = body.get("physical_quantity")
            if isinstance(case_id, bool) or not isinstance(case_id, int):
                _json_response(handler, 400, {"ok": False, "error": "case_id harus bilangan bulat"})
                return
            if isinstance(physical_quantity, bool) or not isinstance(physical_quantity, int) or physical_quantity < 0:
                _json_response(handler, 400, {"ok": False, "error": "physical_quantity harus bilangan bulat >= 0"})
                return
            status, payload = f5.recount_discrepancy(
                db_path, ctx, case_id, physical_quantity, body.get("note")
            )
            _json_response(handler, status, payload)
            return
        _json_response(handler, 400, {"ok": False, "error": "action tidak dikenali"})
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Data selisih tidak tersedia"})


# ---------------------------------------------------------------------------
# F4 POS: POST /api/sale with idempotent, atomic sale + inventory ledger
# ---------------------------------------------------------------------------
class DefinitiveRejection(Exception):
    def __init__(self, status: int, code: str, message: str, detail: dict | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.detail = detail or {}


SALE_FINGERPRINT_V = "f4sale-v1"


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def _sale_fingerprint(
    shift: int,
    items: list[dict[str, int]],
    method: str | None,
    cash: int | None,
    qr: int | None,
    received: int | None,
    confirmed: bool | None,
    actor: str,
    qr_photo_ref: str | None,
) -> str:
    """Server-side canonical fingerprint for a POS sale.

    The key is deliberately excluded: it is the sale id/replay key. The
    fingerprint covers shift, operator, aggregated items, payment method and
    amounts, confirmation, and optional QRIS proof reference.
    """
    payload = {
        "v": SALE_FINGERPRINT_V,
        "branch_id": APPROVED_BRANCH,
        "shift": shift,
        "seller": actor,
        "items": [
            {"catalog_id": int(item["catalog_id"]), "qty": int(item["qty"])}
            for item in sorted(items, key=lambda x: int(x["catalog_id"]))
        ],
        "payment_method": method,
        "cash_amount": cash,
        "qr_amount": qr,
        "received": received,
        "confirmed": confirmed,
        "qr_photo_ref": qr_photo_ref or None,
    }
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _normalize_sale_items(raw: Any) -> list[dict[str, int]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("items harus berupa array tidak kosong")
    aggregated: dict[int, int] = {}
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("setiap item harus berupa objek")
        catalog_id = item.get("catalog_id")
        qty = item.get("qty")
        if not _is_safe_int(catalog_id, 0):
            raise ValueError("catalog_id harus bilangan bulat >= 0")
        if not _is_safe_int(qty, 1, 1000):
            raise ValueError("qty harus bilangan bulat 1..1000")
        aggregated[int(catalog_id)] = aggregated.get(int(catalog_id), 0) + int(qty)
    return [
        {"catalog_id": catalog_id, "qty": aggregated[catalog_id]}
        for catalog_id in sorted(aggregated)
    ]


def _sale_payment_fields(body: dict) -> tuple[str | None, int | None, int | None, int | None, bool | None, str | None]:
    method = body.get("payment_method", body.get("method"))
    if method is not None and not isinstance(method, str):
        raise ValueError("metode pembayaran tidak valid")
    cash = body.get("cash_amount")
    qr = body.get("qr_amount")
    received = body.get("received")
    confirmed = body.get("confirmed")
    qr_photo_ref = body.get("qr_photo_ref")
    if qr_photo_ref is not None and not isinstance(qr_photo_ref, str):
        raise ValueError("qr_photo_ref harus string atau null")
    return method, cash, qr, received, confirmed, (qr_photo_ref or None)


def _canonical_sale_payment(body: dict, total: int) -> dict[str, Any]:
    """Validate and canonicalize OD-EXT-1 payment for a known total."""
    method, cash, qr, received, confirmed, qr_photo_ref = _sale_payment_fields(body)
    if method not in ("Tunai", "QRIS", "Kombinasi"):
        raise ValueError("metode pembayaran harus Tunai, QRIS, atau Kombinasi")
    if not _is_safe_int(cash, 0) or not _is_safe_int(qr, 0) or not _is_safe_int(received, 0):
        raise ValueError("cash_amount, qr_amount, dan received harus bilangan bulat")
    if confirmed is not True:
        raise ValueError("confirmed harus true")
    if method == "Tunai":
        if qr != 0:
            raise ValueError("pembayaran tunai tidak boleh memiliki QRIS")
        if cash != received:
            raise ValueError("cash_amount harus sama dengan received untuk tunai")
        if cash < total:
            raise ValueError("uang diterima kurang dari total")
        canonical_cash, canonical_qr, canonical_received = cash, 0, cash
    elif method == "QRIS":
        if cash != 0 or qr != total or received != total:
            raise ValueError("QRIS penuh harus qr_amount=total, cash_amount=0, received=total")
        canonical_cash, canonical_qr, canonical_received = 0, total, total
    else:
        if cash <= 0 or qr <= 0 or qr >= total:
            raise ValueError("kombinasi harus cash>0, 0<qr<total, dan cash+qr>=total")
        if received < total:
            raise ValueError("total pembayaran kurang dari total tagihan")
        if cash + qr != received:
            raise ValueError("cash_amount + qr_amount harus sama dengan received")
        canonical_cash, canonical_qr, canonical_received = cash, qr, received
    change = canonical_received - total
    if change < 0:
        raise ValueError("kembalian tidak boleh negatif")
    return {
        "payment_method": method,
        "cash_amount": int(canonical_cash),
        "qr_amount": int(canonical_qr),
        "received": int(canonical_received),
        "change_due": int(change),
        "confirmed": True,
        "qr_photo_ref": qr_photo_ref,
    }


def _record_sale_rejection(
    db_path: str,
    key: str,
    fingerprint: str,
    owner: str,
    rejection: DefinitiveRejection,
) -> dict[str, Any] | None:
    """Persist a definitive rejection tombstone after the sale rollback.

    Returns the tombstone, or None when the key already has a replay or a
    different fingerprint (caller must return idempotency conflict). Transient
    SQLite failures are re-raised so the caller can return 503 without creating
    a tombstone for a request that was never definitively rejected.
    """
    try:
        with closing(connect_validated(db_path)) as d, d:
            d.execute("BEGIN IMMEDIATE")
            existing_replay = d.execute(
                "select fingerprint from replay where id=?", (key,)
            ).fetchone()
            if existing_replay is not None:
                # A sale won the race: never write a tombstone for the same key.
                return None
            existing = d.execute(
                "select idempotency_key,fingerprint,owner,rejection_status,error_code,rejected_at "
                "from rejected_uuid where idempotency_key=?",
                (key,),
            ).fetchone()
            if existing is not None:
                if existing["fingerprint"] == fingerprint:
                    return dict(existing)
                return None
            d.execute(
                "insert into rejected_uuid(idempotency_key,fingerprint,owner,rejection_status,error_code,rejected_at) "
                "values(?,?,?,?,?,?)",
                (
                    key,
                    fingerprint,
                    owner,
                    "definitive_rejection",
                    rejection.code,
                    datetime.now(_JAKARTA_TZ).isoformat(timespec="seconds"),
                ),
            )
            row = d.execute(
                "select idempotency_key,fingerprint,owner,rejection_status,error_code,rejected_at "
                "from rejected_uuid where idempotency_key=?",
                (key,),
            ).fetchone()
            return dict(row) if row is not None else None
    except sqlite3.IntegrityError as exc:
        if "UNIQUE" in str(exc).upper() or "constraint failed" in str(exc).lower():
            return None
        raise
    except sqlite3.Error:
        raise


def _handle_sale_status(
    handler: BaseHTTPRequestHandler,
    db_path: str,
    ctx: dict[str, str],
    body: dict,
) -> None:
    key = body.get("key")
    fingerprint = body.get("fingerprint")
    if not isinstance(key, str):
        _json_response(handler, 400, {"ok": False, "error": "key wajib string"})
        return
    try:
        uuid.UUID(key)
    except (ValueError, AttributeError, TypeError):
        _json_response(handler, 400, {"ok": False, "error": "key harus UUID"})
        return
    if not isinstance(fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        _json_response(handler, 400, {"ok": False, "error": "fingerprint harus SHA-256 hex"})
        return
    try:
        with closing(connect_validated(db_path)) as d:
            # BEGIN IMMEDIATE serializes with any in-flight sale so not_recorded
            # is only returned after the writer has committed or rolled back.
            d.execute("BEGIN IMMEDIATE")
            sale = d.execute(
                "select fingerprint,result from replay where id=?", (key,)
            ).fetchone()
            if sale is not None:
                if sale["fingerprint"] == fingerprint:
                    try:
                        result = json.loads(sale["result"])
                    except (TypeError, ValueError):
                        _json_response(handler, 503, {"ok": False, "error": "Hasil transaksi tidak terbaca"})
                        return
                    seller = result.get("sale", {}).get("seller") or result.get("seller")
                    if ctx["role"] == ROLE_KASIR and seller != ctx["user"]:
                        _json_response(handler, 403, {"ok": False, "error": "Akses ditolak"})
                        d.commit()
                        return
                    _json_response(
                        handler,
                        200,
                        {"ok": True, "state": "recorded", "duplicate": True, **result},
                    )
                else:
                    _json_response(
                        handler,
                        200,
                        {
                            "ok": True,
                            "state": "conflict",
                            "stored_fingerprint": sale["fingerprint"],
                            "fingerprint": fingerprint,
                        },
                    )
                d.commit()
                return
            rejection = d.execute(
                "select idempotency_key,fingerprint,owner,rejection_status,error_code,rejected_at "
                "from rejected_uuid where idempotency_key=?",
                (key,),
            ).fetchone()
            if rejection is not None:
                if rejection["fingerprint"] != fingerprint:
                    _json_response(
                        handler,
                        200,
                        {
                            "ok": True,
                            "state": "conflict",
                            "stored_fingerprint": rejection["fingerprint"],
                            "fingerprint": fingerprint,
                        },
                    )
                    d.commit()
                    return
                if ctx["role"] == ROLE_KASIR and rejection["owner"] != ctx["user"]:
                    _json_response(handler, 403, {"ok": False, "error": "Akses ditolak"})
                    d.commit()
                    return
                _json_response(handler, 200, {"ok": True, "state": "definitive_rejection", "rejection": dict(rejection)})
                d.commit()
                return
            _json_response(handler, 200, {"ok": True, "state": "not_recorded"})
            d.commit()
    except sqlite3.Error:
        _json_db_unavailable(handler)


def _handle_sale(
    handler: BaseHTTPRequestHandler,
    db_path: str,
    ctx: dict[str, str],
) -> None:
    """POST /api/sale — atomic POS sale with idempotency and recovery status.

    Request: { action?: 'sale'|'status', key: UUID, shift: int,
              items: [{catalog_id,qty}], payment_method, cash_amount,
              qr_amount, received, confirmed, qr_photo_ref? }
    Response: recorded sale, replay, or definitive rejection metadata.
    """
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    action = body.get("action", "sale")
    if action == "status":
        _handle_sale_status(handler, db_path, ctx, body)
        return
    if action != "sale":
        _json_response(handler, 400, {"ok": False, "error": "action sale atau status"})
        return

    key = body.get("key")
    if not isinstance(key, str):
        _json_response(handler, 400, {"ok": False, "error": "key wajib string"})
        return
    try:
        uuid.UUID(key)
    except (ValueError, AttributeError, TypeError):
        _json_response(handler, 400, {"ok": False, "error": "key harus UUID"})
        return
    shift = body.get("shift")
    if not _is_safe_int(shift, 1):
        _json_response(handler, 400, {"ok": False, "error": "shift harus bilangan bulat positif"})
        return
    try:
        items = _normalize_sale_items(body.get("items"))
    except ValueError as exc:
        _json_response(handler, 422, {"ok": False, "error": str(exc), "code": "INVALID_ITEM"})
        return
    method, cash, qr, received, confirmed, qr_photo_ref = _sale_payment_fields(body)
    expected_total = body.get("expected_total")
    if not _is_safe_int(expected_total, 0):
        _json_response(
            handler,
            422,
            {
                "ok": False,
                "error": "expected_total wajib bilangan bulat tidak negatif",
                "code": "INVALID_PAYMENT",
            },
        )
        return
    fingerprint = _sale_fingerprint(
        int(shift), items, method, cash, qr, received, confirmed, ctx["user"], qr_photo_ref
    )

    try:
        with closing(connect_validated(db_path)) as d:
            d.execute("BEGIN IMMEDIATE")
            try:
                prior = d.execute(
                    "select fingerprint,result from replay where id=?", (key,)
                ).fetchone()
                if prior is not None:
                    if prior["fingerprint"] != fingerprint:
                        d.rollback()
                        _json_response(
                            handler,
                            409,
                            {
                                "ok": False,
                                "error": "Idempotency key sudah dipakai dengan payload berbeda",
                                "code": "IDEMPOTENCY_CONFLICT",
                                "retryable": False,
                            },
                        )
                        return
                    try:
                        result = json.loads(prior["result"])
                    except (TypeError, ValueError):
                        d.rollback()
                        _json_response(handler, 503, {"ok": False, "error": "Hasil transaksi tidak terbaca"})
                        return
                    seller = result.get("sale", {}).get("seller") or result.get("seller")
                    if ctx["role"] == ROLE_KASIR and seller != ctx["user"]:
                        d.rollback()
                        _json_response(handler, 403, {"ok": False, "error": "Akses ditolak"})
                        return
                    d.commit()
                    _json_response(handler, 200, {"ok": True, "duplicate": True, **result})
                    return

                rejected = d.execute(
                    "select idempotency_key,fingerprint,owner,rejection_status,error_code,rejected_at "
                    "from rejected_uuid where idempotency_key=?",
                    (key,),
                ).fetchone()
                if rejected is not None:
                    if rejected["fingerprint"] != fingerprint:
                        d.rollback()
                        _json_response(
                            handler,
                            409,
                            {
                                "ok": False,
                                "error": "Idempotency key sudah dipakai dengan payload berbeda",
                                "code": "IDEMPOTENCY_CONFLICT",
                                "retryable": False,
                            },
                        )
                        return
                    if ctx["role"] == ROLE_KASIR and rejected["owner"] != ctx["user"]:
                        d.rollback()
                        _json_response(handler, 403, {"ok": False, "error": "Akses ditolak"})
                        return
                    d.rollback()
                    _json_response(
                        handler,
                        409,
                        {
                            "ok": False,
                            "error": "Transaksi ini sudah ditolak definitif",
                            "code": "DEFINITIVE_REJECTION",
                            "retryable": False,
                            "rejection": dict(rejected),
                        },
                    )
                    return

                duty = d.execute(
                    "select id,user,closed from duty where id=? and branch_id='PLAJU'",
                    (int(shift),),
                ).fetchone()
                if duty is None or duty["closed"] is not None:
                    raise DefinitiveRejection(409, "INVALID_SHIFT", "Shift tidak aktif atau tidak ditemukan")
                if ctx["role"] == ROLE_KASIR and duty["user"] != ctx["user"]:
                    raise DefinitiveRejection(403, "FORBIDDEN", "Shift bukan milik kasir yang login")

                catalog_rows: dict[int, sqlite3.Row] = {}
                for item in items:
                    row = d.execute(
                        "select id,name,price,stock_mode,is_internal,is_active,type,unit "
                        "from catalog where id=?",
                        (int(item["catalog_id"]),),
                    ).fetchone()
                    if row is None:
                        raise DefinitiveRejection(422, "INVALID_PRODUCT", "Produk tidak ditemukan")
                    if not bool(row["is_active"]) or bool(row["is_internal"]):
                        raise DefinitiveRejection(422, "INVALID_PRODUCT", "Produk tidak aktif atau internal")
                    catalog_rows[int(item["catalog_id"])] = row

                requirements, invalid, component_ids = inventory.expand_sale_requirements(d, items)
                if invalid:
                    catalog_id, reason = invalid[0]
                    raise DefinitiveRejection(422, "INVALID_PRODUCT", reason, {"catalog_id": catalog_id})
                for holder, needed in requirements.items():
                    available = inventory.safe_available(d, holder)
                    if available is None:
                        continue
                    if needed > int(available):
                        raise DefinitiveRejection(
                            409,
                            "INSUFFICIENT_STOCK",
                            "Stok tidak mencukupi",
                            {
                                "catalog_id": int(holder),
                                "required": int(needed),
                                "safe_available": int(available),
                            },
                        )

                total = sum(
                    int(catalog_rows[int(item["catalog_id"])]["price"]) * int(item["qty"])
                    for item in items
                )
                if int(expected_total) != total:
                    raise DefinitiveRejection(
                        409,
                        "PRICE_CHANGED",
                        "Harga katalog berubah sejak konfirmasi. Perbarui keranjang dan konfirmasi ulang.",
                    )
                try:
                    payment = _canonical_sale_payment(body, total)
                except ValueError as exc:
                    raise DefinitiveRejection(422, "INVALID_PAYMENT", str(exc)) from None

                created_rows: list[dict[str, Any]] = []
                for item in items:
                    catalog_id = int(item["catalog_id"])
                    row = catalog_rows[catalog_id]
                    price = int(row["price"])
                    qty = int(item["qty"])
                    created_rows.append(
                        {
                            "catalog_id": catalog_id,
                            "name": row["name"],
                            "unit": row["unit"],
                            "stock_mode": row["stock_mode"],
                            "quantity": qty,
                            "unit_price": price,
                            "subtotal": price * qty,
                        }
                    )
                subtotal = sum(row["subtotal"] for row in created_rows)
                if subtotal != total:
                    raise DefinitiveRejection(503, "SERVER_ERROR", "Total kalkulasi tidak konsisten")

                legacy_method = "QRIS" if payment["payment_method"] == "QRIS" else "Tunai"
                d.execute(
                    """insert into sale(
                        id,duty_id,seller,branch_id,menu,qty,method,received,
                        payment_method,cash_amount,qr_amount,qr_photo_ref,status,confirmed,
                        idempotency_key,fingerprint
                    ) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        key,
                        int(shift),
                        ctx["user"],
                        "PLAJU",
                        0,
                        sum(int(item["qty"]) for item in items),
                        legacy_method,
                        payment["received"],
                        payment["payment_method"],
                        payment["cash_amount"],
                        payment["qr_amount"],
                        payment["qr_photo_ref"],
                        "aktif",
                        1,
                        key,
                        fingerprint,
                    ),
                )
                for row in created_rows:
                    d.execute(
                        "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal,historical_name) "
                        "values(?,?,?,?,?,?)",
                        (
                            key,
                            row["catalog_id"],
                            row["quantity"],
                            row["unit_price"],
                            row["subtotal"],
                            row["name"],
                        ),
                    )
                for holder, needed in sorted(requirements.items()):
                    d.execute(
                        "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                        "values('PLAJU',?,'keluar',?,?,?,?)",
                                                (
                                                    int(holder),
                                                    int(needed),
                            ctx["user"],
                            key,
                            "Penjualan paket" if int(holder) in component_ids else "Penjualan eceran",
                        ),
                    )
                result = {
                    "sale": {
                        "id": key,
                        "shift_id": int(shift),
                        "seller": ctx["user"],
                        "created": d.execute("select created from sale where id=?", (key,)).fetchone()[0],
                        "payment_method": payment["payment_method"],
                        "cash_amount": payment["cash_amount"],
                        "qr_amount": payment["qr_amount"],
                        "received": payment["received"],
                        "change_due": payment["change_due"],
                        "subtotal": subtotal,
                        "total": subtotal,
                        "status": "aktif",
                        "items": created_rows,
                    }
                }
                d.execute(
                    "insert into replay(id,fingerprint,result) values(?,?,?)",
                    (key, fingerprint, json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":"))),
                )
                d.commit()
                _json_response(handler, 200, {"ok": True, "duplicate": False, **result})
            except DefinitiveRejection as rejection:
                d.rollback()
                tombstone = _record_sale_rejection(
                    db_path, key, fingerprint, ctx["user"], rejection
                )
                if tombstone is None:
                    _json_response(
                        handler,
                        409,
                        {
                            "ok": False,
                            "error": "Idempotency key sudah dipakai dengan payload berbeda",
                            "code": "IDEMPOTENCY_CONFLICT",
                            "retryable": False,
                        },
                    )
                    return
                _json_response(
                    handler,
                    rejection.status,
                    {
                        "ok": False,
                        "error": rejection.message,
                        "code": rejection.code,
                        "retryable": False,
                        "rejection": tombstone,
                        "detail": rejection.detail,
                        **rejection.detail,
                    },
                )
            except sqlite3.IntegrityError:
                d.rollback()
            # Concurrent duplicate: replay or conflict, never a second sale.
            with closing(connect_validated(db_path)) as check:
                prior = check.execute(
                    "select fingerprint,result from replay where id=?", (key,)
                ).fetchone()
                if prior is not None and prior["fingerprint"] == fingerprint:
                    try:
                        result = json.loads(prior["result"])
                    except (TypeError, ValueError):
                        _json_response(handler, 503, {"ok": False, "error": "Hasil transaksi tidak terbaca"})
                        return
                    _json_response(handler, 200, {"ok": True, "duplicate": True, **result})
                    return
            _json_response(
                handler,
                409,
                {
                    "ok": False,
                    "error": "Idempotency key sudah dipakai dengan payload berbeda",
                    "code": "IDEMPOTENCY_CONFLICT",
                    "retryable": False,
                },
            )
    except sqlite3.Error:
        # The with-block has closed the connection; do not call rollback on it.
        # Return a structured 503 so the pending journal can retry with the
        # original key after the lock is released.
        _json_db_unavailable(handler)


def _handle_correction(handler: BaseHTTPRequestHandler, db_path: str, ctx: dict[str, str]) -> None:
    """POST /api/correction — owner correction/return/refund workflow (F5-04)."""
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    if ctx["role"] != ROLE_OWNER:
        _json_response(handler, 403, {"ok": False, "error": "Akses ditolak; hanya owner"})
        return
    action = body.get("action", "list")
    if action == "list":
        status, payload = f5.list_corrections(
            db_path,
            body.get("limit", 500),
            body.get("offset", 0),
            body.get("q"),
            body.get("act"),
        )
    elif action == "add":
        status, payload = f5.create_correction(db_path, ctx, body)
    else:
        _json_response(handler, 400, {"ok": False, "error": "action list atau add diperlukan"})
        return
    _json_response(handler, status, payload)


def _handle_cashier(handler: BaseHTTPRequestHandler, db_path: str, ctx: dict[str, str]) -> None:
    """POST /api/cashier — owner cashier account management (F5-05)."""
    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    if ctx["role"] != ROLE_OWNER:
        _json_response(handler, 403, {"ok": False, "error": "Akses ditolak; hanya owner"})
        return
    action = body.get("action", "list")
    if action == "list":
        status, payload = f5.list_cashiers(db_path)
    elif action == "add":
        status, payload = f5.add_cashier(db_path, ctx, body)
    elif action == "update":
        status, payload = f5.update_cashier(db_path, ctx, body)
    else:
        _json_response(handler, 400, {"ok": False, "error": "action list, add, atau update diperlukan"})
        return
    _json_response(handler, status, payload)


# ---------------------------------------------------------------------------
# Protected domain boundaries — NOT authorized in F1
# ---------------------------------------------------------------------------
_UNAUTHORIZED_OPERATIONS = frozenset()


def _handle_unauthorized_operation(handler: BaseHTTPRequestHandler, op: str) -> None:
    """Return a structured 'not implemented' error — never a fake success."""
    _json_response(
        handler,
        501,
        {
            "ok": False,
            "error": f"Operasi {op} belum diimplementasikan dalam fase F1",
            "not_implemented": True,
        },
    )


# ---------------------------------------------------------------------------
# Request handler
# ---------------------------------------------------------------------------
class API(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silence default stderr logging
        pass

    def _send_error(
        self,
        status: int,
        message: str,
        code: Optional[str] = None,
        retryable: Optional[bool] = None,
    ) -> None:
        _error_response(self, status, message, code=code, retryable=retryable)

    def do_GET(self) -> None:
        if not self.path.startswith("/api/"):
            self._send_error(404, "Alamat tidak tersedia")
            return
        op = self.path[len("/api/"):]

        if op == "session":
            _handle_session(self)
        elif op == "csrf-token":
            _handle_csrf_token(self)
        elif op.startswith("photo/"):
            _handle_photo_download_path(self, op)
        elif op.startswith("catalog-photo/"):
            _handle_product_photo_download_path(self, op)
        elif op in _UNAUTHORIZED_OPERATIONS:
            _handle_unauthorized_operation(self, op)
        else:
            self._send_error(404, "Alamat tidak tersedia")

    def do_POST(self) -> None:
        self._body_started = False
        try:
            self._dispatch_post()
        except sqlite3.Error:
            # Unexpected SQLite contention: structured 503, no traceback/path.
            _json_db_unavailable(self)
        # Sebagian respons (termasuk 401/403) tidak perlu mem-parsing JSON.
        # Respons sudah dikirim dan transaksi selesai. Jangan tutup soket
        # dengan body kecil yang masih di perjalanan: Winsock dapat me-reset
        # koneksi sebelum klien sempat membaca status dan isi respons.
        if not self._body_started:
            self._drain_small_post()

    def _drain_small_post(self) -> None:
        lengths = self.headers.get_all("Content-Length") or []
        if (self.headers.get("Transfer-Encoding") or len(lengths) != 1
                or not re.fullmatch(r"[0-9]{1,5}", lengths[0])):
            return
        remaining = int(lengths[0])
        if not 0 < remaining <= MAX_REQUEST_BODY:
            return
        prior_timeout = self.connection.gettimeout()
        deadline = time.monotonic() + 0.5
        try:
            while remaining:
                timeout = deadline - time.monotonic()
                if timeout <= 0:
                    break
                self.connection.settimeout(timeout)
                chunk = self.rfile.read1(remaining)
                if not chunk:
                    break
                remaining -= len(chunk)
        except (TimeoutError, ConnectionResetError, ConnectionAbortedError):
            # Hanya saat membuang sisa input SETELAH respons terkirim.
            # Error saat dispatch atau menulis respons tidak ditelan.
            pass
        finally:
            self.connection.settimeout(prior_timeout)

    def _dispatch_post(self) -> None:
        if not self.path.startswith("/api/"):
            self._send_error(404, "Alamat tidak tersedia")
            return
        op = self.path[len("/api/"):]
        db_path = _get_db_path(self)

        # F8: PDF export is an owner-only F6 report render.
        if op == "report-export-pdf":
            _handle_report_export_pdf(self)
            return

        # --- F1 authorized endpoints ---

        if op == "login":
            # Login: Origin validation (state-changing), pre-auth CSRF.
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_login(self)
            return

        if op in ("password-change", "password-reset"):
            if not _validate_origin(_get_origin(self)):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_password(self, op)
            return

        if op == "logout":
            # Logout: Origin validation, cookie + CSRF.
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_logout(self)
            return

        # --- F2 authorized read-only dashboard operations (POST per contract) ---
        if op == "state":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_state(self)
            return

        if op == "report":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_report(self)
            return

        if op == "open":
            # Pembukaan shift: Origin, autentikasi, CSRF, lalu _handle_open.
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_open(self)
            return

        if op == "delivery":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_delivery(self)
            return

        if op == "delivery-reference":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_delivery_reference(self)
            return

        if op == "preview-close":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_preview_close(self)
            return

        if op == "close":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_close(self)
            return

        if op == "catalog":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_catalog(self)
            return

        if op == "product-category":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_product_category(self)
            return

        if op == "package-composition":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_package_composition(self)
            return

        if op == "inventory":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_inventory(self)
            return

        if op in ("initial-inventory", "initial-inventory-balance"):
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_initial_inventory(self)
            return

        if op == "stock-movement":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_stock_movement(self)
            return

        if op == "stock-discrepancy":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
                return
            _handle_stock_discrepancy(self)
            return

        # --- All other mutations require authentication + CSRF + Origin ---

        # Origin validation for state-changing operations.
        origin = _get_origin(self)
        if not _validate_origin(origin):
            self._send_error(403, "Origin tidak diizinkan", code="invalid_origin", retryable=False)
            return

        # Authentication required.
        token = _get_session_token(self)
        try:
            ctx = validate_session(db_path, token) if token else None
        except sqlite3.Error:
            _json_db_unavailable(self)
            return
        if not ctx:
            self._send_error(401, "Sesi tidak berlaku; silakan masuk kembali")
            return

        # CSRF validation for state-changing requests — session-bound token.
        if require_csrf_for("POST"):
            try:
                csrf_ok = _check_csrf(self, token)
            except sqlite3.Error:
                _json_db_unavailable(self)
                return
            if not csrf_ok:
                return

        # F6 domain operations are implemented server-side, including their
        # own RBAC scope checks (history/detail/shift for both roles; QRIS
        # reconciliation/backup for owner only).
        if op in {"history", "transaction-detail", "shift-history"}:
            _handle_f6_json(self, op)
            return
        if op == "qr-reconciliation":
            _handle_f6_json(self, op)
            return
        if op == "backup":
            _handle_f6_json(self, op)
            return
        if op == "photo-upload":
            _handle_photo_upload(self)
            return
        if op in {"catalog-photo-upload", "catalog-photo-delete"}:
            if op == "catalog-photo-upload":
                _handle_product_photo_upload(self)
            else:
                _handle_product_photo_delete(self)
            return

        # Check not-implemented domain operations BEFORE RBAC deny-by-default.
        # Operations in _UNAUTHORIZED_OPERATIONS are known domain operations
        # that are not yet implemented in F1. Owner-only ones return 403 for
        # kasir, 501 for owner. Others return 501 for any authenticated user.
        if op in _UNAUTHORIZED_OPERATIONS:
            if op in OWNER_ONLY_OPERATIONS and ctx["role"] != ROLE_OWNER:
                self._send_error(
                    403,
                    "Akses ditolak; hanya owner yang berwenang",
                    code="forbidden",
                    retryable=False,
                )
                return
            _handle_unauthorized_operation(self, op)
            return

        # RBAC: authorize by operation (deny-by-default for unknown operations).
        try:
            require_role(AuthContext(user=ctx["user"], role=ctx["role"]), op)
        except PermissionError as e:
            self._send_error(403, str(e), code="forbidden", retryable=False)
            return

        if op == "sale":
            _handle_sale(self, db_path, ctx)
            return

        if op == "correction":
            _handle_correction(self, db_path, ctx)
            return

        if op == "cashier":
            _handle_cashier(self, db_path, ctx)
            return

        # If we reach here, something is misconfigured.
        self._send_error(501, "Operasi belum diimplementasikan dalam fase F1")

    def do_OPTIONS(self) -> None:
        # Same-origin only — no CORS preflight. Return 204 with no headers.
        self.send_response(204)
        self.end_headers()


def server(
    port: int = BACKEND_PORT,
    db_path: str | Path | None = None,
) -> ThreadingHTTPServer:
    """Create and return the HTTP server bound to loopback.

    The database path must be explicitly provided or configured via
    CIHUY_DB_PATH. No implicit fallback (FIX 06).

    The database is initialized (schema + fixtures) before the server starts.
    Each server instance stores its own db_path so handlers use the correct
    database (FIX 05).
    """
    # Resolve and validate the database path (fail-closed).
    resolved = resolve_database_path(db_path)

    # Always upgrade/validate an existing database before binding; a malformed
    # v5 schema must fail closed instead of silently serving requests (R06).
    initialize_database(resolved, schema_version=7)

    http = ThreadingHTTPServer(("127.0.0.1", port), API)
    http.db_path = str(resolved)
    return http


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Dimsum Mentai Cihuy web backend")
    parser.add_argument("--port", type=int, default=BACKEND_PORT)
    parser.add_argument("--db", type=str, required=True, help="Database path (required)")
    args = parser.parse_args()
    http = server(args.port, args.db)
    print(
        f"Backend web di 127.0.0.1:{args.port}, database {args.db}, Ctrl+C untuk berhenti.",
        flush=True,
    )
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        pass
