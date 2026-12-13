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
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional
from contextlib import closing

from .auth import authenticate, revoke_session, validate_session
from .csrf import (
    PREAUTH_COOKIE_NAME,
    clear_csrf_for_session,
    consume_csrf_token,
    generate_csrf_token,
    generate_preauth_token,
    require_csrf_for,
    validate_csrf_token,
    validate_preauth_token,
)
from .dashboard import sales_report, dashboard_state
from .database import connect_validated, resolve_database_path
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
    handler.wfile.write(data)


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
        _json_response(
            handler,
            403,
            {
                "ok": False,
                "error": "CSRF token pre-otentikasi diperlukan untuk masuk",
            },
        )
        return
    # The X-CSRF-Token header must match the pre-auth token from the cookie.
    if csrf_token != preauth_token:
        _json_response(
            handler,
            403,
            {
                "ok": False,
                "error": "CSRF token tidak cocok dengan konteks pre-otentikasi",
            },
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
        _json_response(handler, result.status, {"ok": False, "error": result.error})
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


def _handle_logout(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/logout — cookie + CSRF, revokes session, clears cookie."""
    db_path = _get_db_path(handler)
    token = _get_session_token(handler)
    csrf_token = _get_csrf_token(handler)

    # Validate session first (must be authenticated to logout).
    if token:
        ctx = validate_session(db_path, token)
        if ctx:
            # CSRF protection on logout — session-bound token.
            if not validate_csrf_token(token, csrf_token):
                _json_response(
                    handler, 403, {"ok": False, "error": "CSRF token tidak valid"}
                )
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
        _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
        return
    _json_response(
        handler, 200, {"ok": True, "user": ctx["user"], "role": ctx["role"]}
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
            _json_response(handler, 401, {"ok": False, "error": "Sesi tidak berlaku"})
            return
        csrf = generate_csrf_token(session_token)
        _json_response(
            handler, 200, {"ok": True, "csrf_token": csrf, "expires_in": 600}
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
    csrf_token = _get_csrf_token(handler)
    if not validate_csrf_token(token, csrf_token):
        _json_response(handler, 403, {"ok": False, "error": "CSRF token tidak valid"})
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
        _json_response(handler, 403, {"ok": False, "error": str(exc)})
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
        _json_response(
            handler,
            403,
            {"ok": False, "error": "Akses ditolak; hanya owner yang berwenang"},
        )
        return

    csrf_token = _get_csrf_token(handler)
    if not validate_csrf_token(token, csrf_token):
        _json_response(handler, 403, {"ok": False, "error": "CSRF token tidak valid"})
        return

    try:
        body = _parse_json(handler)
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
        return
    unknown = body.keys() - {"date", "period", "shift_id", "branch_id"}
    if unknown:
        _json_response(handler, 400, {"ok": False, "error": "Parameter laporan tidak dikenal"})
        return

    filters = {k: v for k, v in body.items() if k in ("date", "period", "shift_id", "branch_id")}
    try:
        _json_response(
            handler,
            200,
            {"ok": True, "report": sales_report(connect_validated(db_path), filters)},
        )
    except PermissionError as exc:
        _json_response(handler, 403, {"ok": False, "error": str(exc)})
    except sqlite3.Error as exc:
        _json_response(handler, 503, {"ok": False, "error": "Metrik tidak tersedia"})
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})


# ---------------------------------------------------------------------------
# F3-A: Pembukaan shift (POST /api/open)
# ---------------------------------------------------------------------------
def _handle_open(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/open — buka shift operasional.

    Contract: {slot: 'Pagi'|'Sore', incoming: int>=0, physical: int>=0, float_cash: int>=0}
    sys_open = stock() + incoming. Jika incoming > 0, catat delivery dan stock_movement
    typu 'masuk'. one_open trigger mencegah lebih dari satu shift aktif.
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
    csrf_token = _get_csrf_token(handler)
    if not validate_csrf_token(token, csrf_token):
        _json_response(handler, 403, {"ok": False, "error": "CSRF token tidak valid"})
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

    physical = body.get("physical")
    if type(physical) is not int or isinstance(physical, bool) or physical < 0:
        _json_response(handler, 400, {"ok": False, "error": "Stok fisik pembuka harus bilangan bulat non-negatif"})
        return

    float_cash = body.get("float_cash")
    if type(float_cash) is not int or isinstance(float_cash, bool) or float_cash < 0:
        _json_response(handler, 400, {"ok": False, "error": "Kas pembuka harus bilangan bulat non-negatif"})
        return

    try:
        with closing(connect_validated(db_path)) as d:
            current_stock = stock(d)
            sys_open = current_stock + incoming
            cur = d.execute(
                "INSERT INTO duty(user,slot,branch_id,sys_open,phys_open,float_cash) VALUES(?,?,?,?,?,?)",
                (ctx["user"], slot, "PLAJU", sys_open, physical, float_cash),
            )
            duty_id = cur.lastrowid
            if incoming:
                d.execute(
                    "INSERT INTO delivery(duty_id,receiver,ref,qty) VALUES(?,?,?,?)",
                    (duty_id, ctx["user"], "@open", incoming),
                )
                d.execute(
                    "INSERT INTO stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) VALUES('PLAJU',5,'masuk',?,?,?,?)",
                    (incoming, ctx["user"], "@open", "Stok masuk saat buka shift"),
                )
            d.commit()
            final_stock = stock(d)
    except sqlite3.IntegrityError as exc:
        msg = str(exc)
        if "one_open" in msg or "Masih ada shift aktif" in msg:
            _json_response(handler, 409, {"ok": False, "error": "Masih ada shift aktif pada cabang ini"})
            return
        _json_response(handler, 400, {"ok": False, "error": msg})
        return
    except sqlite3.Error as exc:
        _json_response(handler, 503, {"ok": False, "error": "Tidak dapat membuka shift"})
        return

    _json_response(handler, 200, {"ok": True, "stock": final_stock})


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
    if need_csrf and not validate_csrf_token(token, _get_csrf_token(handler)):
        _json_response(handler, 403, {"ok": False, "error": "CSRF token tidak valid"})
        return None, True
    return (db_path, ctx), False


def _handle_delivery(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/delivery — terima kiriman stok (EP-005).

    Request: { shift: int (aktif, milik operator), qty: int 1–1000000,
              ref: string 1–48 [A-Za-z0-9._-] }
    Response: { ok: true, stock: int, duplicate?: bool }
    Ref unik per (duty_id, ref): ulangan dengan qty sama idempoten (tidak menambah
    stok kedua kali); qty berbeda 409. Stok hanya berubah sekali.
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

    shift, qty, ref = body.get("shift"), body.get("qty"), body.get("ref")
    if type(shift) is not int or isinstance(shift, bool):
        _json_response(handler, 400, {"ok": False, "error": "shift harus bilangan bulat"})
        return
    if type(qty) is not int or isinstance(qty, bool) or not (1 <= qty <= 1000000):
        _json_response(handler, 400, {"ok": False, "error": "qty harus bilangan bulat 1–1000000"})
        return
    if not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,47}", ref):
        _json_response(handler, 400, {"ok": False, "error": "ref 1–48 karakter (huruf, angka, titik, garis)"})
        return

    try:
        with closing(connect_validated(db_path)) as d, d:
            prev = d.execute(
                "select receiver, qty from delivery where duty_id=? and ref=?",
                (shift, ref),
            ).fetchone()
            if prev:
                if prev[0] != ctx["user"] or prev[1] != qty:
                    _json_response(
                        handler, 409,
                        {"ok": False, "error": "Nomor kiriman sudah digunakan; periksa data."},
                    )
                    return
                # Idempoten: referensi sama + qty sama → tidak ada gerakan stok baru.
                _json_response(handler, 200, {"ok": True, "stock": stock(d), "duplicate": True})
                return
            if not d.execute(
                "select 1 from duty where id=? and user=? and closed is null",
                (shift, ctx["user"]),
            ).fetchone():
                _json_response(handler, 409, {"ok": False, "error": "Shift kasir tidak aktif"})
                return
            d.execute(
                "INSERT INTO delivery(duty_id,receiver,ref,qty) VALUES(?,?,?,?)",
                (shift, ctx["user"], ref, qty),
            )
            d.execute(
                "INSERT INTO stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "VALUES('PLAJU',5,'masuk',?,?,?,?)",
                (qty, ctx["user"], ref, "Stok masuk kiriman"),
            )
            final_stock = stock(d)
    except sqlite3.IntegrityError as exc:
        msg = str(exc)
        if "delivery_guard" in msg or "Shift kasir tidak aktif" in msg:
            _json_response(handler, 409, {"ok": False, "error": "Shift kasir tidak aktif"})
            return
        _json_response(handler, 400, {"ok": False, "error": msg})
        return
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Gagal menerima kiriman"})
        return
    _json_response(handler, 200, {"ok": True, "stock": final_stock})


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
    if type(shift) is not int or isinstance(shift, bool):
        _json_response(handler, 400, {"ok": False, "error": "shift harus bilangan bulat"})
        return
    body_expenses = body.get("expenses")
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
                'select coalesce(sum(cash_amount),0) from sale where duty_id=? and status="aktif" '
                'and payment_method in ("Tunai","Kombinasi")',
                (shift,),
            ).fetchone()[0]
            qr_sales = d.execute(
                'select coalesce(sum(qr_amount),0) from sale where duty_id=? and status="aktif" '
                'and payment_method in ("QRIS","Kombinasi")',
                (shift,),
            ).fetchone()[0]
            if type(body_expenses) is int and not isinstance(body_expenses, bool) and body_expenses >= 0:
                exp_val = body_expenses
            else:
                exp_val = duty[1] if duty[1] is not None else 0
            expected = duty[0] + cash_sales - exp_val
            _json_response(
                handler, 200,
                {
                    "ok": True,
                    "expected": expected,
                    "cash_sales": cash_sales,
                    "qr_sales": qr_sales,
                    "float_cash": duty[0],
                    "expenses": exp_val,
                    "stock": stock(d),
                },
            )
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Metrik tidak tersedia"})


def _handle_close(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/close — tutup shift (EP-007).

    Request: { shift: int, physical: int>=0, expenses: int>=0, deposit: int>=0,
              idempotency_key?: string, reason?: string }
    Response: { ok, expected, cash_diff, phys_diff }
    Revalidasi snapshot di server; tolak duplikat/sudah ditutup (closed IS NULL).
    Jika selisih stok (phys != sys), rekam ke stock_discrepancy dengan
    check_status='pending' — TIDAK menimpa stok sistem. Approval/Adjustment tetap F5.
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
    for name, val in (("shift", shift), ("physical", physical), ("expenses", expenses), ("deposit", deposit)):
        if type(val) is not int or isinstance(val, bool) or val < 0:
            _json_response(handler, 400, {"ok": False, "error": f"{name} harus bilangan bulat >= 0"})
            return

    idem = body.get("idempotency_key")
    if idem is None:
        idem = f"close-{shift}-{physical}-{deposit}-{ctx['user']}"
    elif not isinstance(idem, str) or not idem:
        _json_response(handler, 400, {"ok": False, "error": "idempotency_key harus string non-kosong"})
        return

    try:
        with closing(connect_validated(db_path)) as d, d:
            system = stock(d)
            cur = d.execute(
                "UPDATE duty SET closed=CURRENT_TIMESTAMP, sys_close=?, phys_close=?, "
                "expenses=?, deposit=? WHERE id=? AND user=? AND closed IS NULL",
                (system, physical, expenses, deposit, shift, ctx["user"]),
            )
            if cur.rowcount != 1:
                _json_response(
                    handler, 409,
                    {"ok": False, "error": "Shift bukan milik kasir atau sudah ditutup"},
                )
                return
            cash_sales = d.execute(
                'select coalesce(sum(cash_amount),0) from sale where duty_id=? and status="aktif" '
                'and payment_method in ("Tunai","Kombinasi")',
                (shift,),
            ).fetchone()[0]
            duty = d.execute("select float_cash, expenses from duty where id=?", (shift,)).fetchone()
            expected = duty[0] + cash_sales - duty[1]
            cash_diff = deposit - expected
            phys_diff = physical - system
            # Rekam selisih stok sebagai pending (bukan approval/penyesuaian).
            if phys_diff != 0:
                existing = d.execute(
                    "select id from stock_discrepancy where idempotency_key=?",
                    (idem,),
                ).fetchone()
                if not existing:
                    d.execute(
                        "INSERT INTO stock_discrepancy"
                        "(duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,reporter,reported_at,check_status,idempotency_key) "
                        "VALUES(?,?,?,?,?,?,?,'pending',?)",
                        (
                            shift, system, physical, phys_diff,
                            body.get("reason") or "Selisih stok saat tutup shift",
                            ctx["user"], "CURRENT_TIMESTAMP", idem,
                        ),
                    )
    except sqlite3.IntegrityError as exc:
        _json_response(handler, 409, {"ok": False, "error": str(exc)})
        return
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Gagal menutup shift"})
        return
    _json_response(
        handler, 200,
        {"ok": True, "expected": expected, "cash_diff": cash_diff, "phys_diff": phys_diff},
    )


# ---------------------------------------------------------------------------
# F3-C: Katalog (owner add/update, both list), komposisi paket, inventori
# (stock-movement), daftar selisih stok (owner).
# ---------------------------------------------------------------------------

def _handle_catalog(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/catalog — manajemen katalog (EP-009).

    action=list: kasir lihat aktif & harga>0; owner lihat semua harga>0.
    action=add/update: HANYA owner (divalidasi di server, bukan hanya RBAC).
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
    try:
        with closing(connect_validated(db_path)) as d, d:
            if action == "list":
                if ctx["role"] == ROLE_OWNER:
                    rows = d.execute(
                        "select id,name,price,type,unit,branch_id,is_active,photo_ref "
                        "from catalog where price>0 order by id"
                    ).fetchall()
                else:
                    rows = d.execute(
                        "select id,name,price,type,unit,branch_id,is_active,photo_ref "
                        "from catalog where is_active=1 and price>0 order by id"
                    ).fetchall()
                _json_response(handler, 200, {"ok": True, "catalog": [dict(r) for r in rows]})
                return
            if action == "add":
                if ctx["role"] != ROLE_OWNER:
                    _json_response(handler, 403, {"ok": False, "error": "Akses ditolak; hanya owner"})
                    return
                name = body.get("name")
                price = body.get("price")
                cat_type = body.get("type", "paket")
                unit = body.get("unit", "pcs")
                branch = body.get("branch_id", "PLAJU")
                if not isinstance(name, str) or not name.strip():
                    _json_response(handler, 400, {"ok": False, "error": "Nama produk wajib diisi"})
                    return
                if type(price) is not int or isinstance(price, bool) or price <= 0:
                    _json_response(handler, 400, {"ok": False, "error": "Harga harus bilangan bulat > 0"})
                    return
                if cat_type not in ("eceran", "paket"):
                    _json_response(handler, 400, {"ok": False, "error": "Tipe produk tidak dikenal"})
                    return
                if not isinstance(unit, str) or not unit.strip():
                    _json_response(handler, 400, {"ok": False, "error": "Unit wajib diisi"})
                    return
                cur = d.execute(
                    "INSERT INTO catalog(name,price,type,unit,branch_id,is_active) VALUES(?,?,?,?,?,1)",
                    (name.strip(), price, cat_type, unit.strip(), branch),
                )
                _json_response(handler, 200, {"ok": True, "id": cur.lastrowid})
                return
            if action == "update":
                if ctx["role"] != ROLE_OWNER:
                    _json_response(handler, 403, {"ok": False, "error": "Akses ditolak; hanya owner"})
                    return
                cid = body.get("id")
                name = body.get("name")
                price = body.get("price")
                is_active = body.get("is_active")
                if type(cid) is not int or isinstance(cid, bool):
                    _json_response(handler, 400, {"ok": False, "error": "id harus bilangan bulat"})
                    return
                if not isinstance(name, str) or not name.strip():
                    _json_response(handler, 400, {"ok": False, "error": "Nama produk wajib diisi"})
                    return
                if type(price) is not int or isinstance(price, bool) or price <= 0:
                    _json_response(handler, 400, {"ok": False, "error": "Harga harus bilangan bulat > 0"})
                    return
                if type(is_active) is not int or isinstance(is_active, bool) or is_active not in (0, 1):
                    _json_response(handler, 400, {"ok": False, "error": "is_active harus 0 atau 1"})
                    return
                cur = d.execute(
                    "UPDATE catalog SET name=?, price=?, is_active=? WHERE id=?",
                    (name.strip(), price, is_active, cid),
                )
                if cur.rowcount != 1:
                    _json_response(handler, 404, {"ok": False, "error": "Produk tidak ditemukan"})
                    return
                _json_response(handler, 200, {"ok": True})
                return
            _json_response(handler, 400, {"ok": False, "error": "action tidak dikenal"})
            return
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Katalog tidak tersedia"})


def _handle_package_composition(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/package-composition — komposisi paket (EP-010).

    action=add: HANYA owner. action=list: semua (baca).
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
    try:
        with closing(connect_validated(db_path)) as d, d:
            if action == "list":
                rows = d.execute(
                    "select pc.package_id, pc.component_id, c.name as component_name, pc.quantity "
                    "from package_composition pc join catalog c on c.id=pc.component_id "
                    "order by pc.package_id, pc.component_id"
                ).fetchall()
                _json_response(handler, 200, {"ok": True, "package_composition": [dict(r) for r in rows]})
                return
            if action == "add":
                if ctx["role"] != ROLE_OWNER:
                    _json_response(handler, 403, {"ok": False, "error": "Akses ditolak; hanya owner"})
                    return
                pkg = body.get("package_id")
                comp = body.get("component_id")
                qty = body.get("quantity", 1)
                if type(pkg) is not int or isinstance(pkg, bool) or pkg <= 0:
                    _json_response(handler, 400, {"ok": False, "error": "package_id harus bilangan bulat > 0"})
                    return
                if type(comp) is not int or isinstance(comp, bool) or comp <= 0:
                    _json_response(handler, 400, {"ok": False, "error": "component_id harus bilangan bulat > 0"})
                    return
                if type(qty) is not int or isinstance(qty, bool) or qty <= 0:
                    _json_response(handler, 400, {"ok": False, "error": "quantity harus bilangan bulat > 0"})
                    return
                try:
                    d.execute(
                        "INSERT INTO package_composition(package_id, component_id, quantity) VALUES(?,?,?)",
                        (pkg, comp, qty),
                    )
                except sqlite3.IntegrityError:
                    _json_response(handler, 409, {"ok": False, "error": "Komposisi sudah ada"})
                    return
                _json_response(handler, 200, {"ok": True})
                return
            _json_response(handler, 400, {"ok": False, "error": "action tidak dikenal"})
            return
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Komposisi tidak tersedia"})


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


def _handle_stock_discrepancy(handler: BaseHTTPRequestHandler) -> None:
    """POST /api/stock-discrepancy — daftar temuan selisih stok (EP-NEW-003), owner only.

    Request: { action: "list", check_status?: 'pending'|'approved'|'rejected' }
    Response: { ok, discrepancies: [...] }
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
    if body.get("action") != "list":
        _json_response(handler, 400, {"ok": False, "error": "action list diperlukan"})
        return
    status = body.get("check_status")
    try:
        with closing(connect_validated(db_path)) as d:
            if status in ("pending", "approved", "rejected"):
                rows = d.execute(
                    "select id, duty_id, sys_stock_at_audit, phys_stock_at_audit, diff, reason, "
                    "reporter, reported_at, check_status, idempotency_key from stock_discrepancy "
                    "where check_status=? order by id desc limit 100",
                    (status,),
                ).fetchall()
            else:
                rows = d.execute(
                    "select id, duty_id, sys_stock_at_audit, phys_stock_at_audit, diff, reason, "
                    "reporter, reported_at, check_status, idempotency_key from stock_discrepancy "
                    "order by id desc limit 100"
                ).fetchall()
            _json_response(handler, 200, {"ok": True, "discrepancies": [dict(r) for r in rows]})
    except sqlite3.Error:
        _json_response(handler, 503, {"ok": False, "error": "Data selisih tidak tersedia"})


# ---------------------------------------------------------------------------
# Protected domain boundaries — NOT authorized in F1
# ---------------------------------------------------------------------------
_UNAUTHORIZED_OPERATIONS = frozenset(
    {
        "sale",
        "correction",
        "qr-reconciliation",
        "cashier",
        "photo-upload",
        "catalog-photo-upload",
        "catalog-photo-delete",
        "catalog-photo-download",
        "photo-download",
    }
)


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

    def _send_error(self, status: int, message: str) -> None:
        _json_response(self, status, {"ok": False, "error": message})

    def do_GET(self) -> None:
        if not self.path.startswith("/api/"):
            self._send_error(404, "Alamat tidak tersedia")
            return
        op = self.path[len("/api/"):]

        if op == "session":
            _handle_session(self)
        elif op == "csrf-token":
            _handle_csrf_token(self)
        elif op in _UNAUTHORIZED_OPERATIONS:
            _handle_unauthorized_operation(self, op)
        else:
            self._send_error(404, "Alamat tidak tersedia")

    def do_POST(self) -> None:
        self._body_started = False
        self._dispatch_post()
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

        # --- F1 authorized endpoints ---

        if op == "login":
            # Login: Origin validation (state-changing), pre-auth CSRF.
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan")
                return
            _handle_login(self)
            return

        if op == "logout":
            # Logout: Origin validation, cookie + CSRF.
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan")
                return
            _handle_logout(self)
            return

        # --- F2 authorized read-only dashboard operations (POST per contract) ---
        if op == "state":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan")
                return
            _handle_state(self)
            return

        if op == "report":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan")
                return
            _handle_report(self)
            return

        if op == "open":
            # Pembukaan shift: Origin, autentikasi, CSRF, lalu _handle_open.
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan")
                return
            _handle_open(self)
            return

        if op == "delivery":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan")
                return
            _handle_delivery(self)
            return

        if op == "preview-close":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan")
                return
            _handle_preview_close(self)
            return

        if op == "close":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan")
                return
            _handle_close(self)
            return

        if op == "catalog":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan")
                return
            _handle_catalog(self)
            return

        if op == "package-composition":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan")
                return
            _handle_package_composition(self)
            return

        if op == "stock-movement":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan")
                return
            _handle_stock_movement(self)
            return

        if op == "stock-discrepancy":
            origin = _get_origin(self)
            if not _validate_origin(origin):
                self._send_error(403, "Origin tidak diizinkan")
                return
            _handle_stock_discrepancy(self)
            return

        # --- All other mutations require authentication + CSRF + Origin ---

        # Origin validation for state-changing operations.
        origin = _get_origin(self)
        if not _validate_origin(origin):
            self._send_error(403, "Origin tidak diizinkan")
            return

        # Authentication required.
        token = _get_session_token(self)
        ctx = validate_session(db_path, token) if token else None
        if not ctx:
            self._send_error(401, "Sesi tidak berlaku; silakan masuk kembali")
            return

        # CSRF validation for state-changing requests — session-bound token.
        if require_csrf_for("POST"):
            csrf_token = _get_csrf_token(self)
            if not validate_csrf_token(token, csrf_token):
                self._send_error(403, "CSRF token tidak valid")
                return

        # Check not-implemented domain operations BEFORE RBAC deny-by-default.
        # Operations in _UNAUTHORIZED_OPERATIONS are known domain operations
        # that are not yet implemented in F1. Owner-only ones return 403 for
        # kasir, 501 for owner. Others return 501 for any authenticated user.
        if op in _UNAUTHORIZED_OPERATIONS:
            if op in OWNER_ONLY_OPERATIONS and ctx["role"] != ROLE_OWNER:
                self._send_error(403, "Akses ditolak; hanya owner yang berwenang")
                return
            _handle_unauthorized_operation(self, op)
            return

        # RBAC: authorize by operation (deny-by-default for unknown operations).
        try:
            require_role(AuthContext(user=ctx["user"], role=ctx["role"]), op)
        except PermissionError as e:
            self._send_error(403, str(e))
            return

        # All registered non-domain operations should be implemented by now.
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

    # Ensure the database exists and is initialized.
    if not resolved.exists():
        initialize_database(resolved)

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
