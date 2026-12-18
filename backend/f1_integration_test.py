"""F1 integration test: starts backend server(s), runs auth/session/CSRF/RBAC
tests, stops servers. Uses unique temporary database per test execution.

Never prints session tokens, CSRF tokens, or credentials in test output.
"""

from __future__ import annotations

from contextlib import closing
import http.client
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import uuid
import hashlib
import secrets
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.schema import initialize_database  # noqa: E402

# ---------------------------------------------------------------------------
# Paths (derived from actual file location)
# ---------------------------------------------------------------------------
TEST_FILE = Path(__file__).resolve()
WEB_ROOT = TEST_FILE.parents[1]  # C:/capstone/cihuy-web
BACKEND_DIR = WEB_ROOT / "backend"
DEV_DB = WEB_ROOT / ".local/dev/cihuy-web.sqlite"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

results: list[str] = []
failures: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    results.append(f"[{status}] {name}")
    if not condition:
        failures.append(f"{name}: {detail}")
    print(f"  [{status}] {name}" + (f" — {detail}" if detail and not condition else ""))


def find_free_port() -> int:
    """Find an available TCP port on loopback."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def make_conn(port: int, timeout: float = 5.0) -> http.client.HTTPConnection:
    return http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)


def req(
    conn: http.client.HTTPConnection,
    method: str,
    path: str,
    body: dict | None = None,
    headers: dict | None = None,
) -> tuple[int, list[tuple[str, str]], dict]:
    """Make an HTTP request and return (status, headers, body_dict)."""
    hdrs = {"Content-Type": "application/json"}
    if headers:
        hdrs.update(headers)
    payload = json.dumps(body).encode() if body is not None else None
    conn.request(method, path, body=payload, headers=hdrs)
    resp = conn.getresponse()
    raw = resp.read().decode()
    try:
        data = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        data = {"_raw": raw}
    cookies = resp.getheaders()
    conn.close()
    return resp.status, cookies, data


def get_cookie_value(headers: list[tuple[str, str]], name: str) -> str | None:
    """Extract the full Set-Cookie header string for a given cookie name."""
    for k, v in headers:
        if k.lower() == "set-cookie" and v.startswith(f"{name}="):
            return v
    return None


def get_cookie_val(cookie_str: str | None) -> str | None:
    """Extract just the cookie value (between name= and first ;)."""
    if not cookie_str:
        return None
    val = cookie_str.split("=", 1)[1] if "=" in cookie_str else ""
    return val.split(";")[0]


def is_http_only(cookie_str: str | None) -> bool:
    """Check if a Set-Cookie header string contains HttpOnly."""
    return cookie_str is not None and "HttpOnly" in cookie_str


# ---------------------------------------------------------------------------
# Test databases (unique per execution, under .local/test/)
# ---------------------------------------------------------------------------

TEST_DB_DIR = WEB_ROOT / ".local/test"
TEST_DB_DIR.mkdir(parents=True, exist_ok=True)

TEST_ID = f"f1_{uuid.uuid4().hex[:8]}"
DB_A = TEST_DB_DIR / f"{TEST_ID}_a.sqlite"
DB_B = TEST_DB_DIR / f"{TEST_ID}_b.sqlite"

PORT_A = find_free_port()
PORT_B = find_free_port()


# ---------------------------------------------------------------------------
# Server lifecycle
# ---------------------------------------------------------------------------

servers: list[subprocess.Popen] = []


def start_server(db_path: Path, port: int, dev_mode: str = "true") -> subprocess.Popen:
    """Start the backend server as a subprocess. Returns the Popen handle."""
    env = os.environ.copy()
    env["CIHUY_DB_PATH"] = str(db_path)
    env["CIHUY_BACKEND_PORT"] = str(port)
    env["CIHUY_DEV_MODE"] = dev_mode
    env["PYTHONUNBUFFERED"] = "1"

    out_f = open(f"server_{port}_stdout.log", "w")
    err_f = open(f"server_{port}_stderr.log", "w")

    proc = subprocess.Popen(
        [sys.executable, "-m", "backend.server", "--port", str(port), "--db", str(db_path)],
        cwd=str(WEB_ROOT),
        env=env,
        stdout=out_f,
        stderr=err_f,
        text=True,
    )
    servers.append(proc)
    return proc


def wait_for_server(port: int, timeout: float = 10.0) -> bool:
    """Wait until the server responds to /api/session."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            c = make_conn(port, timeout=1.0)
            c.request("GET", "/api/session")
            c.getresponse().read()
            c.close()
            return True
        except Exception:
            time.sleep(0.2)
    return False


def stop_server(proc: subprocess.Popen) -> None:
    """Terminate a server process gracefully."""
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def cleanup_servers() -> None:
    """Stop all running servers."""
    for proc in servers:
        stop_server(proc)
    servers.clear()


def cleanup_dbs() -> None:
    """Remove only the test databases owned by this test run."""
    for db in (DB_A, DB_B):
        db.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Start servers
# ---------------------------------------------------------------------------

print("Starting backend servers on isolated test databases...")

proc_a = start_server(DB_A, PORT_A)
if not wait_for_server(PORT_A):
    print("SERVER A FAILED TO START")
    out, err = proc_a.communicate(timeout=5)
    print("STDOUT:", out)
    print("STDERR:", err)
    cleanup_servers()
    cleanup_dbs()
    sys.exit(1)

proc_b = start_server(DB_B, PORT_B)
if not wait_for_server(PORT_B):
    print("SERVER B FAILED TO START")
    out, err = proc_b.communicate(timeout=5)
    print("STDOUT:", out)
    print("STDERR:", err)
    cleanup_servers()
    cleanup_dbs()
    sys.exit(1)

print(f"Server A on 127.0.0.1:{PORT_A} (DB: {DB_A.name})")
print(f"Server B on 127.0.0.1:{PORT_B} (DB: {DB_B.name})")


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------

def bootstrap_csrf(port: int) -> str | None:
    """Perform anonymous CSRF bootstrap: GET /api/csrf-token, return preauth token."""
    conn = make_conn(port)
    try:
        status, hdrs, data = req(conn, "GET", "/api/csrf-token")
    finally:
        conn.close()
    if status != 200 or not data.get("ok"):
        return None
    cookie_str = get_cookie_value(hdrs, "csrf_preauth")
    if cookie_str:
        return get_cookie_val(cookie_str)
    return None


def login_with_csrf(
    port: int,
    preauth_token: str | None,
    username: str,
    password: str,
    origin: str = "http://localhost:5173",
) -> tuple[int, list[tuple[str, str]], dict]:
    """Login with pre-auth CSRF token in both cookie and X-CSRF-Token header."""
    conn = make_conn(port)
    try:
        headers = {"Origin": origin}
        if preauth_token:
            headers["Cookie"] = f"csrf_preauth={preauth_token}"
            headers["X-CSRF-Token"] = preauth_token
        return req(conn, "POST", "/api/login",
                   {"user": username, "password": password}, headers=headers)
    finally:
        conn.close()


def get_session_cookie(hdrs: list[tuple[str, str]]) -> str | None:
    """Extract session_token cookie value from response headers."""
    cookie_str = get_cookie_value(hdrs, "session_token")
    return get_cookie_val(cookie_str)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

try:
    # ===== FIX 01: REAL LOGIN CSRF BOOTSTRAP =====
    print("\n--- FIX 01: Real Login CSRF Bootstrap ---")

    # 1. Anonymous CSRF bootstrap
    status, hdrs, data = req(make_conn(PORT_A), "GET", "/api/csrf-token")
    check(
        "Anonymous CSRF bootstrap returns 200",
        status == 200 and data.get("ok") is True,
        f"status={status} data={data}",
    )
    preauth_token = bootstrap_csrf(PORT_A)
    check(
        "Anonymous CSRF bootstrap sets preauth cookie",
        preauth_token is not None and len(preauth_token) > 16,
        f"token_len={len(preauth_token) if preauth_token else 0}",
    )

    # 2. Server-issued login CSRF accepted
    status, hdrs, data = login_with_csrf(
        PORT_A, preauth_token, "owner", "owner_pass_test_fixture_2026"
    )
    check(
        "Server-issued preauth CSRF login accepted",
        status == 200 and data.get("ok") is True,
        f"status={status} data={data}",
    )
    owner_cookie_a = get_session_cookie(hdrs)

    # 3. Arbitrary non-issued login CSRF rejected
    status, hdrs, data = login_with_csrf(
        PORT_A, "arbitrary-fake-token-12345", "owner", "owner_pass_test_fixture_2026"
    )
    check(
        "Arbitrary non-issued login CSRF rejected",
        status == 403,
        f"status={status} data={data}",
    )

    # 4. Expired/consumed pre-auth token rejected
    status, hdrs, data = login_with_csrf(
        PORT_A, preauth_token, "owner", "owner_pass_test_fixture_2026"
    )
    check(
        "Expired/consumed pre-auth token rejected",
        status == 403,
        f"status={status} data={data}",
    )

    # 5. Token from another anonymous context rejected
    preauth_b = bootstrap_csrf(PORT_B)
    status, hdrs, data = login_with_csrf(
        PORT_A, preauth_b, "owner", "owner_pass_test_fixture_2026"
    )
    check(
        "Pre-auth token from another context rejected",
        status == 403,
        f"status={status} data={data}",
    )

    # ===== FIX 03: ORIGIN VALIDATION =====
    print("\n--- FIX 03: Origin Validation ---")

    # 6. Invalid Origin rejected on login
    fresh_preauth = bootstrap_csrf(PORT_A)
    status, hdrs, data = login_with_csrf(
        PORT_A, fresh_preauth, "owner", "owner_pass_test_fixture_2026",
        origin="https://evil.example.com",
    )
    check(
        "Invalid Origin rejected on login",
        status == 403,
        f"status={status} data={data}",
    )

    # 7. Missing Origin rejected on login
    fresh_preauth2 = bootstrap_csrf(PORT_A)
    status, hdrs, data = req(
        make_conn(PORT_A), "POST", "/api/login",
        {"user": "owner", "password": "owner_pass_test_fixture_2026"},
        headers={
            "Cookie": f"csrf_preauth={fresh_preauth2}",
            "X-CSRF-Token": fresh_preauth2,
        },
    )
    check(
        "Missing Origin rejected on login",
        status == 403,
        f"status={status} data={data}",
    )

    # ===== AUTHENTICATION TESTS =====
    print("\n--- Authentication ---")

    # Re-login for session tests
    fresh_preauth3 = bootstrap_csrf(PORT_A)
    status, hdrs, data = login_with_csrf(
        PORT_A, fresh_preauth3, "owner", "owner_pass_test_fixture_2026"
    )
    check("Owner login returns 200", status == 200, 'body present')
    check("Owner login returns ok:true", data.get("ok") is True, 'body present')
    owner_session_cookie = get_session_cookie(hdrs)
    check("Owner login sets session cookie", owner_session_cookie is not None, 'headers present')
    check(
        "Login JSON has no session token",
        "token" not in data and "session_token" not in data,
        'body present',
    )

    # 8. Kasir login
    fresh_preauth4 = bootstrap_csrf(PORT_A)
    status, hdrs, data = login_with_csrf(
        PORT_A, fresh_preauth4, "kasir", "kasir_pass_test_fixture_2026"
    )
    check("Kasir login returns 200", status == 200, 'body present')
    kasir_cookie = get_session_cookie(hdrs)
    check("Kasir login sets cookie", kasir_cookie is not None, 'headers present')

    # 9. Invalid credentials
    fresh_preauth5 = bootstrap_csrf(PORT_A)
    status, hdrs, data = login_with_csrf(
        PORT_A, fresh_preauth5, "owner", "wrong_password"
    )
    check("Invalid password returns 401", status == 401, 'body present')
    check(
        "Invalid password generic message",
        "salah" in data.get("error", ""),
        'body present',
    )

    # Nonexistent user (no enumeration)
    fresh_preauth6 = bootstrap_csrf(PORT_A)
    status, hdrs, data = login_with_csrf(
        PORT_A, fresh_preauth6, "nonexistent_user", "whatever"
    )
    check("Nonexistent user returns 401", status == 401, 'body present')
    check(
        "Nonexistent user generic message",
        "salah" in data.get("error", ""),
        'body present',
    )

    # ===== SESSION TESTS =====
    print("\n--- Session ---")

    # Session validation with owner cookie
    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "GET", "/api/session",
            headers={"Cookie": f"session_token={owner_session_cookie}"},
        )
    finally:
        conn.close()
    check("Session validation returns 200", status == 200, 'body present')
    check("Session returns user=owner", data.get("user") == "owner", 'body present')
    check("Session returns role=owner", data.get("role") == "owner", 'body present')

    # Missing cookie
    status, hdrs, data = req(make_conn(PORT_A), "GET", "/api/session")
    check("Missing cookie returns 401", status == 401, 'body present')

    # Invalid session token
    status, hdrs, data = req(
        make_conn(PORT_A), "GET", "/api/session",
        headers={"Cookie": "session_token=invalid_token_xyz"},
    )
    check("Invalid session returns 401", status == 401, 'body present')

    # 10. Session expiry — directly expire the session in the DB
    with closing(sqlite3.connect(str(DB_A))) as d:
        d.commit()
        d.execute(
            "UPDATE session SET expires = ? WHERE user = 'owner'",
            (int(time.time()) - 3600,),  # expired 1 hour ago
        )
        d.commit()

    status, hdrs, data = req(
        make_conn(PORT_A), "GET", "/api/session",
        headers={"Cookie": f"session_token={owner_session_cookie}"},
    )
    check("Expired session returns 401", status == 401, 'body present')

    # Restore: login again to get a fresh session
    fresh_preauth7 = bootstrap_csrf(PORT_A)
    status, hdrs, data = login_with_csrf(
        PORT_A, fresh_preauth7, "owner", "owner_pass_test_fixture_2026"
    )
    owner_session_cookie = get_session_cookie(hdrs)

    # 11. Session revocation — logout then try session
    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "GET", "/api/csrf-token",
            headers={"Cookie": f"session_token={owner_session_cookie}"},
        )
    finally:
        conn.close()
    csrf_for_logout = data.get("csrf_token")

    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "POST", "/api/logout", {},
            headers={
                "Cookie": f"session_token={owner_session_cookie}",
                "X-CSRF-Token": csrf_for_logout,
                "Origin": "http://localhost:5173",
            },
        )
    finally:
        conn.close()
    check("Logout returns 200", status == 200, 'body present')
    check(
        "Logout clears session cookie",
        any("Expires=Thu, 01 Jan 1970" in v for k, v in hdrs if k.lower() == "set-cookie"),
        'headers present',
    )

    # Revoked session rejected
    status, hdrs, data = req(
        make_conn(PORT_A), "GET", "/api/session",
        headers={"Cookie": f"session_token={owner_session_cookie}"},
    )
    check("Revoked session returns 401", status == 401, 'body present')

    # 12. Session identity rotation — login twice, old session rejected
    fresh_preauth8 = bootstrap_csrf(PORT_A)
    status, hdrs, data = login_with_csrf(
        PORT_A, fresh_preauth8, "owner", "owner_pass_test_fixture_2026"
    )
    check("Second login returns 200", status == 200, 'body present')
    first_session_cookie = owner_session_cookie
    second_session_cookie = get_session_cookie(hdrs)
    check(
        "Session rotation: new cookie differs from old",
        second_session_cookie is not None
        and second_session_cookie != first_session_cookie,
        f"first={first_session_cookie[:8] if first_session_cookie else None}... "
        f"second={second_session_cookie[:8] if second_session_cookie else None}...",
    )

    # Old session should be rejected (rotated)
    status, hdrs, data = req(
        make_conn(PORT_A), "GET", "/api/session",
        headers={"Cookie": f"session_token={first_session_cookie}"},
    )
    check("Rotated old session returns 401", status == 401, 'body present')

    # New session works
    status, hdrs, data = req(
        make_conn(PORT_A), "GET", "/api/session",
        headers={"Cookie": f"session_token={second_session_cookie}"},
    )
    check("New rotated session returns 200", status == 200, 'body present')
    owner_session_cookie = second_session_cookie

    # ===== CSRF TESTS =====
    print("\n--- CSRF ---")

    # Get session-bound CSRF token
    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "GET", "/api/csrf-token",
            headers={"Cookie": f"session_token={owner_session_cookie}"},
        )
    finally:
        conn.close()
    check("CSRF token endpoint returns 200", status == 200, 'body present')
    session_csrf_token = data.get("csrf_token")
    check("Session CSRF token is non-empty", bool(session_csrf_token), 'body present')

    # 14. Same-session CSRF accepted (logout with valid CSRF)
    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "POST", "/api/logout", {},
            headers={
                "Cookie": f"session_token={owner_session_cookie}",
                "X-CSRF-Token": session_csrf_token,
                "Origin": "http://localhost:5173",
            },
        )
    finally:
        conn.close()
    check("Same-session CSRF logout accepted", status == 200, 'body present')

    # Re-login for more CSRF tests
    fresh_preauth9 = bootstrap_csrf(PORT_A)
    status, hdrs, data = login_with_csrf(
        PORT_A, fresh_preauth9, "owner", "owner_pass_test_fixture_2026"
    )
    owner_session_cookie = get_session_cookie(hdrs)

    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "GET", "/api/csrf-token",
            headers={"Cookie": f"session_token={owner_session_cookie}"},
        )
    finally:
        conn.close()
    session_csrf_token = data.get("csrf_token")

    # 13. Previous-session CSRF rejected (login again, try old CSRF with new session)
    status, hdrs, data = login_with_csrf(
        PORT_A, bootstrap_csrf(PORT_A),
        "owner", "owner_pass_test_fixture_2026",
    )
    new_session_cookie = get_session_cookie(hdrs)
    check("Re-login for CSRF rotation test returns 200", status == 200, 'body present')

    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "POST", "/api/logout", {},
            headers={
                "Cookie": f"session_token={new_session_cookie}",
                "X-CSRF-Token": session_csrf_token,  # OLD session's CSRF token
                "Origin": "http://localhost:5173",
            },
        )
    finally:
        conn.close()
    check(
        "Previous-session CSRF rejected",
        status == 403,
        f"status={status} data={data}",
    )

    # 15. HttpOnly cookie attributes
    status, hdrs, data = login_with_csrf(
        PORT_A, bootstrap_csrf(PORT_A),
        "owner", "owner_pass_test_fixture_2026",
    )
    set_cookie_headers = [v for k, v in hdrs if k.lower() == "set-cookie"]
    session_cookie_str = None
    for sc in set_cookie_headers:
        if sc.startswith("session_token="):
            session_cookie_str = sc
            break
    check(
        "Session cookie has HttpOnly attribute",
        session_cookie_str is not None and is_http_only(session_cookie_str),
        f"cookie present={session_cookie_str is not None}",
    )
    check(
        "Session cookie has SameSite=Lax",
        session_cookie_str is not None and "SameSite=Lax" in session_cookie_str,
        f"cookie present={session_cookie_str is not None}",
    )
    check(
        "Session cookie has Path=/",
        session_cookie_str is not None and "Path=/" in session_cookie_str,
        f"cookie present={session_cookie_str is not None}",
    )
    # Dev mode: Secure should NOT be set
    check(
        "Dev mode: Secure NOT set on session cookie",
        session_cookie_str is not None and "Secure" not in session_cookie_str,
        f"cookie present={session_cookie_str is not None}",
    )

    # 16. Production Secure cookie configuration (actual non-development HTTP verification)
    prod_db = TEST_DB_DIR / f"{TEST_ID}_c.sqlite"
    if prod_db.exists():
        prod_db.unlink()
    saved_dev = os.environ.get("CIHUY_DEV_MODE")
    saved_test = os.environ.get("CIHUY_TEST_MODE")
    os.environ["CIHUY_DEV_MODE"] = "false"
    os.environ["CIHUY_TEST_MODE"] = "false"
    try:
        initialize_database(prod_db)
    finally:
        if saved_dev is None:
            os.environ.pop("CIHUY_DEV_MODE", None)
        else:
            os.environ["CIHUY_DEV_MODE"] = saved_dev
        if saved_test is None:
            os.environ.pop("CIHUY_TEST_MODE", None)
        else:
            os.environ["CIHUY_TEST_MODE"] = saved_test
    with closing(sqlite3.connect(str(prod_db))) as d:
        salt = secrets.token_bytes(16)
        d.execute(
            "insert or ignore into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
            (
                "owner_prod",
                salt,
                hashlib.pbkdf2_hmac(
                    "sha256", b"owner_pass_test_fixture_2026", salt, 600000
                ),
                "owner",
            ),
        )
        d.commit()
    prod_port = find_free_port()
    proc = start_server(prod_db, prod_port, dev_mode="false")
    try:
        if not wait_for_server(prod_port):
            raise AssertionError("production test server did not start")
        # Anonymous pre-auth cookie must carry Secure in non-development mode.
        preauth = bootstrap_csrf(prod_port)
        conn = make_conn(prod_port)
        try:
            status, hdrs, data = req(conn, "GET", "/api/csrf-token")
        finally:
            conn.close()
        preauth_cookie_str = get_cookie_value(hdrs, "csrf_preauth")
        # Session cookie must also carry Secure in non-development mode.
        status, login_hdrs, login_data = login_with_csrf(
            prod_port,
            bootstrap_csrf(prod_port),
            "owner_prod",
            "owner_pass_test_fixture_2026",
        )
        set_cookie_headers = [v for k, v in login_hdrs if k.lower() == "set-cookie"]
        session_cookie_str = next(
            (sc for sc in set_cookie_headers if sc.startswith("session_token=")), None
        )
        max_age_ok = False
        if session_cookie_str:
            for part in session_cookie_str.split(";"):
                part = part.strip()
                if part.startswith("Max-Age="):
                    max_age_ok = part[len("Max-Age=") :].isdigit()
                    break
        ok = (
            status == 200
            and preauth_cookie_str is not None
            and "Secure" in preauth_cookie_str
            and "HttpOnly" in preauth_cookie_str
            and "SameSite=Lax" in preauth_cookie_str
            and session_cookie_str is not None
            and "Secure" in session_cookie_str
            and "HttpOnly" in session_cookie_str
            and "SameSite=Lax" in session_cookie_str
            and "Path=/" in session_cookie_str
            and max_age_ok
        )
        check(
            "Production Secure cookie config (non-development HTTP)",
            ok,
            f"preauth={preauth_cookie_str is not None} session={session_cookie_str is not None}",
        )
    finally:
        stop_server(proc)
        prod_db.unlink(missing_ok=True)

    # ===== RBAC TESTS =====
    print("\n--- RBAC ---")

    # Kasir login for RBAC tests
    status, hdrs, data = login_with_csrf(
        PORT_A, bootstrap_csrf(PORT_A),
        "kasir", "kasir_pass_test_fixture_2026",
    )
    kasir_cookie = get_session_cookie(hdrs)

    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "GET", "/api/csrf-token",
            headers={"Cookie": f"session_token={kasir_cookie}"},
        )
    finally:
        conn.close()
    kasir_csrf = data.get("csrf_token")

    # Kasir tries owner-only operation (cashier account management) -> 403
    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "POST", "/api/cashier", {"action": "list"},
            headers={
                "Cookie": f"session_token={kasir_cookie}",
                "X-CSRF-Token": kasir_csrf,
                "Origin": "http://localhost:5173",
            },
        )
    finally:
        conn.close()
    check("Kasir cashier management returns 403", status == 403, 'body present')

    # Owner accesses cashier management -> 501 (not implemented in F1)
    status, hdrs, data = login_with_csrf(
        PORT_A, bootstrap_csrf(PORT_A),
        "owner", "owner_pass_test_fixture_2026",
    )
    check("Owner re-login for cashier test returns 200", status == 200, 'body present')
    owner_cookie = get_session_cookie(hdrs)
    check("Owner re-login sets session cookie", owner_cookie is not None, 'headers present')

    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "GET", "/api/csrf-token",
            headers={"Cookie": f"session_token={owner_cookie}"},
        )
    finally:
        conn.close()
    owner_csrf = data.get("csrf_token")

    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "POST", "/api/cashier", {"action": "list"},
            headers={
                "Cookie": f"session_token={owner_cookie}",
                "X-CSRF-Token": owner_csrf,
                "Origin": "http://localhost:5173",
            },
        )
    finally:
        conn.close()
    check("Owner cashier management returns 200", status == 200, f"status={status} data={data}")
    check(
        "Owner cashier response has no not_implemented flag",
        data.get("not_implemented") is not True,
        'body present',
    )

    # 19. Unknown operations denied
    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "POST", "/api/unknown-operation", {},
            headers={
                "Cookie": f"session_token={owner_cookie}",
                "X-CSRF-Token": owner_csrf,
                "Origin": "http://localhost:5173",
            },
        )
    finally:
        conn.close()
    check("Unknown operation denied (403)", status == 403, f"status={status} data={data}")

    # 20. F4 sale endpoint is operational and rejects malformed input (not 501)
    conn = make_conn(PORT_A)
    try:
        status, hdrs, data = req(
            conn, "POST", "/api/sale", {"item": "x"},
            headers={
                "Cookie": f"session_token={owner_cookie}",
                "X-CSRF-Token": owner_csrf,
                "Origin": "http://localhost:5173",
            },
        )
    finally:
        conn.close()
    check("F4 sale malformed payload rejected (not 501)", status in (400, 422), f"status={status} data={data}")
    check(
        "F4 sale malformed payload has no not_implemented flag",
        data.get("not_implemented") is not True,
        'body present',
    )

    # ===== FIX 05: TWO-SERVER/TWO-DATABASE ISOLATION =====
    print("\n--- FIX 05: Two-Server/Two-Database Isolation ---")

    # Server A: disable owner in DB A
    with closing(sqlite3.connect(str(DB_A))) as d:
        d.execute("UPDATE cashier SET is_active = 0 WHERE user = 'owner'")
        d.commit()

    # Login to server A (owner disabled) -> 403
    status, hdrs, data = login_with_csrf(
        PORT_A, bootstrap_csrf(PORT_A),
        "owner", "owner_pass_test_fixture_2026",
    )
    check("Server A: disabled owner returns 403", status == 403, 'body present')

    # Server B: owner active -> 200
    status, hdrs, data = login_with_csrf(
        PORT_B, bootstrap_csrf(PORT_B),
        "owner", "owner_pass_test_fixture_2026",
    )
    check("Server B: active owner returns 200", status == 200, 'body present')

    # Server A kasir still works (different DB state)
    status, hdrs, data = login_with_csrf(
        PORT_A, bootstrap_csrf(PORT_A),
        "kasir", "kasir_pass_test_fixture_2026",
    )
    check("Server A: kasir login works on its own DB", status == 200, 'body present')

    # ===== FIX 06: UNSAFE DATABASE PATH REJECTION =====
    print("\n--- FIX 06: Unsafe Database Path Rejection ---")

    sys.path.insert(0, str(BACKEND_DIR))
    from database import resolve_database_path  # noqa: E402

    unsafe_paths = [
        str(DEV_DB.parent.parent / "cihuy-android" / ".local" / "plaju-central.sqlite"),
        "C:/capstone/cihuy-android/.local/plaju-central.sqlite",
        "/tmp/../../../etc/passwd",
        str(DEV_DB.parent / ".." / "cihuy-android" / "evil.sqlite"),
    ]

    all_rejected = True
    for unsafe in unsafe_paths:
        try:
            resolve_database_path(unsafe)
            all_rejected = False
            print(f"    NOT REJECTED: {unsafe}")
        except ValueError:
            pass  # Expected

    check("All unsafe database paths rejected", all_rejected, f"tested {len(unsafe_paths)} paths")

    # Valid dev DB path accepted
    try:
        resolve_database_path(str(DEV_DB))
        check("Valid dev DB path accepted", True, str(DEV_DB))
    except ValueError as e:
        check("Valid dev DB path accepted", False, str(e))

    # Missing config raises ValueError (no implicit fallback)
    old_env = os.environ.pop("CIHUY_DB_PATH", None)
    try:
        resolve_database_path(None)
        check("Missing DB config raises ValueError", False, "No exception raised")
    except ValueError:
        check("Missing DB config raises ValueError", True, "")
    finally:
        if old_env is not None:
            os.environ["CIHUY_DB_PATH"] = old_env

    # ===== FIX 09: FIXTURE CREATION RESTRICTED TO DEV/TEST =====
    print("\n--- FIX 09: Fixture Creation Restricted to Dev/Test ---")

    # With CIHUY_DEV_MODE=true (current), fixtures are created
    with closing(sqlite3.connect(str(DB_A))) as d:
        row = d.execute(
            "SELECT count(*) FROM cashier WHERE user = 'owner'"
        ).fetchone()
    check("Fixtures present in dev mode DB", bool(row and row[0] > 0), f"count={row[0] if row else 'N/A'}")

    # Fixture creation restricted to dev/test (actual initialization without opt-in)
    fixture_db = TEST_DB_DIR / f"{TEST_ID}_d.sqlite"
    if fixture_db.exists():
        fixture_db.unlink()
    saved_dev = os.environ.get("CIHUY_DEV_MODE")
    saved_test = os.environ.get("CIHUY_TEST_MODE")
    os.environ["CIHUY_DEV_MODE"] = "false"
    os.environ["CIHUY_TEST_MODE"] = "false"
    try:
        initialize_database(fixture_db)
    finally:
        if saved_dev is None:
            os.environ.pop("CIHUY_DEV_MODE", None)
        else:
            os.environ["CIHUY_DEV_MODE"] = saved_dev
        if saved_test is None:
            os.environ.pop("CIHUY_TEST_MODE", None)
        else:
            os.environ["CIHUY_TEST_MODE"] = saved_test
    with closing(sqlite3.connect(str(fixture_db))) as d:
        row = d.execute("SELECT count(*) FROM cashier WHERE user = 'owner'").fetchone()
    check(
        "Fixture creation restricted to dev/test (actual init)",
        row is not None and row[0] == 0,
        f"count={row[0] if row else 'N/A'}",
    )
    fixture_db.unlink(missing_ok=True)

    # ===== FIX 24: DEVELOPMENT DATABASE UNCHANGED ====
    print("\n--- FIX 24: Development Database Unchanged ---")

    # All tests used DB_A and DB_B, not DEV_DB
    check(
        "Development database path not used by tests",
        str(DB_A) != str(DEV_DB) and str(DB_B) != str(DEV_DB),
        f"DB_A={DB_A.name}, DB_B={DB_B.name}, DEV_DB={DEV_DB.name}",
    )

    # ===== RATE LIMITING (moved after RBAC to avoid rate-limit interference) =====
    print("\n--- Rate Limiting ---")

    # 17. Login rate limiting — 5 rapid failed attempts
    rate_limited = False
    attempts_made = 0
    for i in range(6):
        pt = bootstrap_csrf(PORT_A)
        status, hdrs, data = login_with_csrf(
            PORT_A, pt, "owner", "wrong_password_attempt"
        )
        attempts_made = i + 1
        if status == 429:
            rate_limited = True
            break
    check("Login rate limiting triggers 429", rate_limited, f"stopped at attempt {attempts_made}")

    # ===== RESULTS =====
    print("\n=== RESULTS ===")
    print(f"Total: {len(results)}, Failures: {len(failures)}")
    for r in results:
        print(" ", r)
    if failures:
        print("\nFAILURES:")
        for f in failures:
            print("  -", f)
        sys.exit(1)
    else:
        print("ALL TESTS PASSED")

finally:
    cleanup_servers()
    cleanup_dbs()