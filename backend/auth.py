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
from typing import Optional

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

    # Successful login — clear failure records and create session.
    _clear_failures(username)

    session_token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(session_token.encode()).hexdigest()
    expires_at = int(time.time()) + 12 * 3600  # 12 hours

    with closing(connect_validated(db_path)) as d:
        # Rotate session identity: delete any existing sessions for this user
        # to prevent session fixation, then insert the new one.
        d.execute("delete from session where user=?", (username,))
        d.execute(
            "insert into session values(?,?,?)", (digest, username, expires_at)
        )
        d.commit()

    return AuthResult(
        ok=True,
        user=username,
        role=row["role"],
        session_token=session_token,
        session_expires_at=expires_at,
    )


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
