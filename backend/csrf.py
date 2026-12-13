"""CSRF protection for the web backend.

Implements the approved same-origin security architecture:

* Protected mutations require valid authentication AND valid CSRF protection.
* CSRF token is obtained via GET /api/csrf-token:
  - Anonymous (pre-authentication): returns a pre-auth CSRF token bound to
    a short-lived anonymous context cookie (csrf_preauth).
  - Authenticated: returns a CSRF token bound to the authenticated session.
* Token sent in X-CSRF-Token header on every state-changing request.
* CSRF token is NOT an authentication token — separate from the session cookie.
* Missing or invalid CSRF tokens are rejected.
* Mismatched session/CSRF token associations are rejected.
* Login is protected against login CSRF (pre-auth CSRF token required before login).
* Logout is CSRF-protected.
* Read-only operations follow their documented security requirements.
* No CORS middleware — same-origin only.
"""

from __future__ import annotations

import secrets
import time
from typing import Optional

CSRF_TOKEN_BYTES = 32
CSRF_TTL_SECONDS = 10 * 60  # CSRF tokens expire after 10 minutes.
PREAUTH_TTL_SECONDS = 5 * 60  # Pre-auth context expires after 5 minutes.

# Session-bound CSRF tokens: session_digest -> {token: expiry}.
# Keyed by the SHA-256 digest of the session token, not the username.
# This ensures tokens are bound to the actual authenticated session identity.
_session_csrf_tokens: dict[str, dict[str, float]] = {}

# Pre-authentication CSRF context: preauth_token -> expiry.
# Bound to an anonymous browser context via the csrf_preauth cookie.
_preauth_contexts: dict[str, float] = {}

# Cookie name for the pre-authentication CSRF context.
PREAUTH_COOKIE_NAME = "csrf_preauth"


# ---------------------------------------------------------------------------
# Pre-authentication (anonymous) CSRF bootstrap
# ---------------------------------------------------------------------------

def generate_preauth_token() -> str:
    """Generate a new pre-authentication CSRF token for anonymous login."""
    token = secrets.token_urlsafe(CSRF_TOKEN_BYTES)
    expiry = time.time() + PREAUTH_TTL_SECONDS
    _preauth_contexts[token] = expiry
    _prune_preauth()
    return token


def _prune_preauth() -> None:
    """Remove expired pre-authentication contexts."""
    now = time.time()
    expired = [t for t, e in _preauth_contexts.items() if e <= now]
    for t in expired:
        _preauth_contexts.pop(t, None)


def validate_preauth_token(preauth_token: Optional[str]) -> bool:
    """Validate a pre-authentication CSRF token.

    Returns True if the token exists and has not expired.
    Consumes (invalidates) the token after successful validation —
    pre-auth tokens are single-use.
    """
    if not preauth_token or not isinstance(preauth_token, str):
        return False
    now = time.time()
    expiry = _preauth_contexts.get(preauth_token)
    if expiry is None or expiry <= now:
        return False
    # Single-use: consume the token after validation.
    _preauth_contexts.pop(preauth_token, None)
    return True


def consume_preauth_token(preauth_token: str) -> None:
    """Explicitly consume a pre-authentication token (e.g. after login)."""
    _preauth_contexts.pop(preauth_token, None)


# ---------------------------------------------------------------------------
# Session-bound CSRF tokens (authenticated context)
# ---------------------------------------------------------------------------

def _session_digest(session_token: str) -> str:
    """Compute the SHA-256 digest of a session token for CSRF binding."""
    import hashlib

    return hashlib.sha256(session_token.encode()).hexdigest()


def generate_csrf_token(session_token: str) -> str:
    """Generate a new CSRF token bound to the authenticated session.

    Args:
        session_token: The HttpOnly session token value. The CSRF token is
            bound to the SHA-256 digest of this session token.

    Returns:
        A new CSRF token string.
    """
    token = secrets.token_urlsafe(CSRF_TOKEN_BYTES)
    expiry = time.time() + CSRF_TTL_SECONDS
    digest = _session_digest(session_token)
    _session_csrf_tokens.setdefault(digest, {})[token] = expiry
    _prune_session(digest)
    return token


def _prune_session(digest: str) -> None:
    """Remove expired CSRF tokens for a session digest."""
    now = time.time()
    tokens = _session_csrf_tokens.get(digest, {})
    _session_csrf_tokens[digest] = {
        t: e for t, e in tokens.items() if e > now
    }


def validate_csrf_token(
    session_token: Optional[str],
    csrf_token: Optional[str],
) -> bool:
    """Validate a CSRF token against the authenticated session.

    The CSRF token must:
    - Be present and non-empty.
    - Belong to the same session (bound by session digest).
    - Not be expired.
    - Not belong to a revoked/rotated session (digest changes on rotation).

    Returns True if valid, False otherwise.
    """
    if not session_token or not isinstance(session_token, str):
        return False
    if not csrf_token or not isinstance(csrf_token, str):
        return False

    digest = _session_digest(session_token)
    tokens = _session_csrf_tokens.get(digest, {})
    expiry = tokens.get(csrf_token)
    if expiry is None or expiry <= time.time():
        return False
    return True


def consume_csrf_token(session_token: str, csrf_token: str) -> None:
    """Optionally consume (remove) a CSRF token after successful validation."""
    digest = _session_digest(session_token)
    tokens = _session_csrf_tokens.get(digest, {})
    tokens.pop(csrf_token, None)


def clear_csrf_for_session(session_token: str) -> None:
    """Remove all CSRF tokens for a session (e.g., on logout or rotation)."""
    digest = _session_digest(session_token)
    _session_csrf_tokens.pop(digest, None)


def require_csrf_for(method: str) -> bool:
    """Return True if the HTTP method requires CSRF protection (state-changing)."""
    return method in ("POST", "PUT", "PATCH", "DELETE")
