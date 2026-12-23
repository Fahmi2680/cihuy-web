"""Authentication logic for the web backend.

Implements the approved web authentication contract:

* Password hashing with PBKDF2-HMAC-SHA256 (600,000 iterations).
* Never stores plaintext passwords.
* Generic invalid-credential messages (no user enumeration).
* Rejects inactive accounts.
* Login brute-force protection with rate limiting.
* Login CSRF protection (session token is not an auth token).
* Session identity rotation to prevent session fixation.
* Returns session metadata only — no bearer tokens or session secrets in JSON.

Synthetic test fixtures only — no production credentials.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .rbac import AuthContext, require_role
from .database import connect_validated, resolve_database_path

PBKDF2_ITERATIONS = 600_000
# Login rate limiting: max 5 failed attempts per 5 minutes per username.
LOGIN_RATE_LIMIT_ATTEMPTS = 5
LOGIN_RATE_LIMIT_WINDOW_SECONDS = 300

# In-memory login failure tracker (keyed by username).
# In production this should be backed by a persistent store.
_login_failures: dict[str, list[float]] = {}
_login_failures_lock = threading.Lock()


def password_hash(password: str, salt: bytes) -> bytes:
    """Hash a password with PBKDF2-HMAC-SHA256."""
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)


def _is_rate_limited(username: str) -> bool:
    """Return True if the username has exceeded the login rate limit."""
    now = time.time()
    with _login_failures_lock:
        attempts = _login_failures.get(username, [])
        # Prune old attempts outside the window.
        recent = [t for t in attempts if now - t < LOGIN_RATE_LIMIT_WINDOW_SECONDS]
        _login_failures[username] = recent
        return len(recent) >= LOGIN_RATE_LIMIT_ATTEMPTS


def _record_failure(username: str) -> None:
    """Record a failed login attempt for the username."""
    now = time.time()
    with _login_failures_lock:
        attempts = _login_failures.get(username, [])
        attempts.append(now)
        _login_failures[username] = attempts


def _clear_failures(username: str) -> None:
    """Clear failure records after a successful login."""
    with _login_failures_lock:
        _login_failures.pop(username, None)


def reset_rate_limiter() -> None:
    """Reset all rate limiter state. For test isolation only."""
    with _login_failures_lock:
        _login_failures.clear()
    with _password_failures_lock:
        _password_failures.clear()


@dataclass
class AuthResult:
    ok: bool
    user: Optional[str] = None
    role: Optional[str] = None
    session_token: Optional[str] = None
    session_expires_at: Optional[int] = None
    error: Optional[str] = None
    status: int = 200


def authenticate(
    db_path: str | Path,
    username: str,
    password: str,
) -> AuthResult:
    """Authenticate a user and create a secure session.

    Returns AuthResult with ok=True on success, including a new session token.
    On failure returns ok=False with a generic message (no user enumeration).
    """
    # Validate input shape before any DB lookup.
    if not isinstance(username, str) or not isinstance(password, str):
        return AuthResult(ok=False, error="Data login tidak valid", status=400)
    if not username or not password:
        return AuthResult(ok=False, error="Data login tidak valid", status=400)
    if len(password) > 128:
        return AuthResult(ok=False, error="Data login tidak valid", status=400)

    if _is_rate_limited(username):
        return AuthResult(
            ok=False,
            error="Terlalu banyak percobaan masuk. Coba lagi nanti.",
            status=429,
        )

    with closing(connect_validated(db_path)) as d:
        row = d.execute("select * from cashier where user=?", (username,)).fetchone()

    # Generic failure whether user exists or password is wrong — no enumeration.
    if not row:
        _record_failure(username)
        return AuthResult(ok=False, error="Nama akun atau kata sandi salah", status=401)

    candidate = password_hash(password, row["salt"])
    if not hmac.compare_digest(candidate, row["hash"]):
        _record_failure(username)
        return AuthResult(ok=False, error="Nama akun atau kata sandi salah", status=401)

    if row["is_active"] != 1:
        _record_failure(username)
        return AuthResult(ok=False, error="Akun tidak aktif", status=403)

    session_token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(session_token.encode()).hexdigest()
    expires_at = int(time.time()) + 12 * 3600  # 12 hours

    with closing(connect_validated(db_path)) as d:
        # PBKDF2 berjalan di luar transaksi. Jangan terbitkan sesi bila
        # kata sandi berubah selama verifikasi (termasuk reset oleh owner).
        d.execute("BEGIN IMMEDIATE")
        fresh = d.execute("SELECT * FROM cashier WHERE user=?", (username,)).fetchone()
        if not fresh or not fresh["is_active"] or fresh["salt"] != row["salt"] or not hmac.compare_digest(
            fresh["hash"], row["hash"]
        ):
            return AuthResult(False, error="Nama akun atau kata sandi salah", status=401)
        # Rotate session identity: delete any existing sessions for this user
        # to prevent session fixation, then insert the new one.
        d.execute("delete from session where user=?", (username,))
        d.execute(
            "insert into session values(?,?,?)", (digest, username, expires_at)
        )
        d.commit()

    _clear_failures(username)
    return AuthResult(
        ok=True,
        user=username,
        role=fresh["role"],
        session_token=session_token,
        session_expires_at=expires_at,
    )


# Terpisah dari login: masuk ulang tidak menghapus batas verifikasi.
# BEGIN IMMEDIATE menserialisasi pemeriksaan dan pencatatan untuk DB yang sama.
_password_failures: dict[tuple[Path, str], list[float]] = {}
_password_failures_lock = threading.Lock()


def update_password(db_path: str | Path, token: str, user: str, op: str, body: dict) -> AuthResult:
    """Periksa kembali sesi dan hak akses dalam transaksi pencabutan sesi."""
    digest = hashlib.sha256(token.encode()).hexdigest()
    with closing(connect_validated(db_path)) as d, d:
        d.execute("BEGIN IMMEDIATE")
        actor = d.execute(
            "SELECT c.* FROM session s JOIN cashier c ON s.user=c.user "
            "WHERE s.digest=? AND s.expires>? AND c.user=? AND c.is_active=1",
            (digest, int(time.time()), user),
        ).fetchone()
        if not actor:
            return AuthResult(False, error="Sesi tidak berlaku", status=401)
        try:
            require_role(AuthContext(user, actor["role"]), op)
        except PermissionError:
            return AuthResult(False, error="Akses ditolak", status=403)

        fields = {"current_password", "new_password", "confirm_password"}
        if op == "password-reset":
            fields.add("target_user")
        invalid = AuthResult(False, error="Data kata sandi tidak valid", status=400)
        if set(body) != fields or not all(isinstance(v, str) and v.strip() for v in body.values()):
            return invalid
        current, new = body["current_password"], body["new_password"]
        if len(current) > 128 or not 12 <= len(new) <= 128 or new != body["confirm_password"]:
            return invalid
        try:
            for value in body.values():
                value.encode()
        except UnicodeError:
            return invalid
        key = (Path(db_path).resolve(), user)
        now = time.monotonic()
        # Lock covers check + PBKDF2 verification + failure record so concurrent
        # attempts cannot all pass the threshold before failures are recorded.
        with _password_failures_lock:
            failures = [t for t in _password_failures.get(key, ())
                        if now - t < LOGIN_RATE_LIMIT_WINDOW_SECONDS]
            if len(failures) >= LOGIN_RATE_LIMIT_ATTEMPTS:
                return AuthResult(False, error="Terlalu banyak percobaan. Coba lagi nanti.", status=429)
            if not hmac.compare_digest(password_hash(current, actor["salt"]), actor["hash"]):
                _password_failures[key] = failures + [now]
                return AuthResult(False, error="Kata sandi saat ini salah", status=400)
            _password_failures.pop(key, None)
        if new == current:
            return invalid

        target = user
        if op == "password-reset":
            target = body["target_user"]
            account = d.execute("SELECT role,salt,hash FROM cashier WHERE user=?", (target,)).fetchone()
            if not account:
                return invalid
            if account["role"] != "kasir":
                return AuthResult(False, error="Hanya kata sandi kasir yang dapat diatur ulang", status=403)
            if hmac.compare_digest(password_hash(new, account["salt"]), account["hash"]):
                return invalid

        salt = secrets.token_bytes(16)
        d.execute("UPDATE cashier SET salt=?, hash=? WHERE user=?",
                  (salt, password_hash(new, salt), target))
        d.execute("DELETE FROM session WHERE user=?", (target,))
    return AuthResult(True)


def revoke_session(db_path: str | Path, session_token: str) -> None:
    """Revoke a session by deleting its row from the database."""
    digest = hashlib.sha256(session_token.encode()).hexdigest()
    with closing(connect_validated(db_path)) as d:
        d.execute("delete from session where digest=?", (digest,))
        d.commit()


def validate_session(db_path: str | Path, session_token: str) -> Optional[dict]:
    """Validate a session token and return the account row, or None."""
    digest = hashlib.sha256(session_token.encode()).hexdigest()
    now = int(time.time())
    with closing(connect_validated(db_path)) as d:
        sess = d.execute(
            "select user from session where digest=? and expires>?",
            (digest, now),
        ).fetchone()
        if not sess:
            return None
        acct = d.execute(
            "select user,role,is_active from cashier where user=?", (sess["user"],)
        ).fetchone()
        if not acct or acct["is_active"] != 1:
            return None
        return {"user": acct["user"], "role": acct["role"]}
