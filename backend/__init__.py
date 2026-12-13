"""Dimsum Mentai Cihuy web backend package.

Adapted from the Android backend (central/service.py, read-only reference) for
the responsive web POS. Same-origin architecture with HttpOnly cookie
authentication and CSRF protection.

F1 authorized surface:
  POST /api/login, POST /api/logout, GET /api/session, GET /api/csrf-token

All other mutation endpoints remain NOT IMPLEMENTED in F1.
"""

from .database import (
    DEFAULT_DEV_DB,
    connect_validated,
    resolve_database_path,
    resolve_test_database_path,
)
from .schema import initialize_database

__all__ = [
    "DEFAULT_DEV_DB",
    "connect_validated",
    "resolve_database_path",
    "resolve_test_database_path",
    "initialize_database",
]
