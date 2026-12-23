"""Role-Based Access Control for the web backend.

Approved roles:
  * Owner
  * Kasir

Centralized server-side authorization:

* Deny access by default.
* Validate authentication and role for every protected operation.
* Never trust role values supplied by the browser.
* Frontend route guards are UX only — backend enforces final authorization.
* Owner-management operations are not accessible to Kasir.
* Role model limited to Owner and Kasir.

Account-management rules (F1 authorized operations):
  * Account listing — owner only.
  * Account creation — owner only.
  * Account update — owner only (kasir status changes only).
  * Password changes — owner only for other accounts; self-change protected.
  * Account activation/deactivation — owner only.
  * Protection of the last authorized owner.
  * Active-shift restrictions: kasir with an active shift cannot be deactivated.
"""

from __future__ import annotations

from dataclasses import dataclass

ROLE_OWNER = "owner"
ROLE_KASIR = "kasir"
VALID_ROLES = {ROLE_OWNER, ROLE_KASIR}

# Explicit operation-to-roles permission mapping.
# Only operations explicitly listed here are authorized. Unknown and
# unregistered operations are denied by default (FIX 08).
#
# F1-authorized operations:
#   * logout, session, csrf-token — both Owner and Kasir (authenticated)
#   * cashier, correction, qr-reconciliation, report — Owner only
#
# Login is public (no role required) and is handled separately in server.py.
#
# F3–F6 business operations (sale, delivery, catalog, open, close, etc.)
# are intentionally NOT in this map — they remain unavailable in F1.
OPERATION_PERMISSIONS: dict[str, frozenset[str]] = {
    "initial-inventory": frozenset({ROLE_OWNER}),
    "initial-inventory-balance": frozenset({ROLE_OWNER}),
    "password-reset": frozenset({ROLE_OWNER}),
    "password-change": frozenset({ROLE_OWNER, ROLE_KASIR}),
    "logout": frozenset({ROLE_OWNER, ROLE_KASIR}),
    "session": frozenset({ROLE_OWNER, ROLE_KASIR}),
    "csrf-token": frozenset({ROLE_OWNER, ROLE_KASIR}),
    "cashier": frozenset({ROLE_OWNER}),
    "correction": frozenset({ROLE_OWNER}),
    "qr-reconciliation": frozenset({ROLE_OWNER}),
    "report": frozenset({ROLE_OWNER}),
    # F3-A: pembukaan shift — owner dan kasir berdua boleh membuka shift milik sendiri.
    "open": frozenset({ROLE_OWNER, ROLE_KASIR}),
    # F3-B: terima kiriman dan tutup shift — owner dan kasir.
    "delivery": frozenset({ROLE_OWNER, ROLE_KASIR}),
    "close": frozenset({ROLE_OWNER, ROLE_KASIR}),
    "preview-close": frozenset({ROLE_OWNER, ROLE_KASIR}),
    # F3-C: katalog — owner dan kasir boleh lihat; tambah/ubah hanya owner.
    "catalog": frozenset({ROLE_OWNER, ROLE_KASIR}),
    "package-composition": frozenset({ROLE_OWNER}),
    # F3-B/C: inventori dan mutasi stok (baca).
    "stock-movement": frozenset({ROLE_OWNER, ROLE_KASIR}),
    # F4 POS: transaksi penjualan atomik/idempoten — owner dan kasir.
    "sale": frozenset({ROLE_OWNER, ROLE_KASIR}),
    # F3-C: daftar selisih stok (BUG-10) — owner only.
    "stock-discrepancy": frozenset({ROLE_OWNER}),
    # F6: read-only history/shift (owner and cashier scope enforced server-side),
    # QRIS evidence upload/download, and owner-only reconciliation/backup.
    "history": frozenset({ROLE_OWNER, ROLE_KASIR}),
    "transaction-detail": frozenset({ROLE_OWNER, ROLE_KASIR}),
    "shift-history": frozenset({ROLE_OWNER, ROLE_KASIR}),
    "photo-upload": frozenset({ROLE_OWNER, ROLE_KASIR}),
    "photo-download": frozenset({ROLE_OWNER, ROLE_KASIR}),
    "backup": frozenset({ROLE_OWNER}),
    # F8: product photos are owner-writable and owner/kasir-readable.
    "catalog-photo-upload": frozenset({ROLE_OWNER}),
    "catalog-photo-delete": frozenset({ROLE_OWNER}),
    "catalog-photo-download": frozenset({ROLE_OWNER, ROLE_KASIR}),
}

# Backward-compatible alias: owner-only operations.
OWNER_ONLY_OPERATIONS = frozenset(
    {
        "password-reset",
        "correction",
        "qr-reconciliation",
        "report",
        "cashier",
        "backup",
        "catalog-photo-upload",
        "catalog-photo-delete",
    }
)


@dataclass
class AuthContext:
    user: str
    role: str


def require_role(ctx: AuthContext, operation: str) -> None:
    """Raise PermissionError if the context is not authorized for the operation.

    * Denies by default — unknown and unregistered operations are rejected.
    * Role must be one of the approved roles (Owner/Kasir).
    * Operation must be explicitly registered in OPERATION_PERMISSIONS.
    * Role must be in the allowed set for the operation.
    * Never trusts role values supplied by the browser — role comes from
      server-side session validation.
    """
    if ctx.role not in VALID_ROLES:
        raise PermissionError("Role tidak dikenal")

    allowed = OPERATION_PERMISSIONS.get(operation)
    if allowed is None:
        # Unknown/unregistered operation — deny by default.
        raise PermissionError(
            f"Operasi '{operation}' tidak diizinkan dalam fase F1"
        )

    if ctx.role not in allowed:
        raise PermissionError("Akses ditolak; hanya owner yang berwenang")


def is_owner(ctx: AuthContext) -> bool:
    return ctx.role == ROLE_OWNER


def is_kasir(ctx: AuthContext) -> bool:
    return ctx.role == ROLE_KASIR


def validate_role(role: str) -> None:
    """Validate that a role string is one of the approved roles."""
    if role not in VALID_ROLES:
        raise ValueError("Peran tidak dikenal")
