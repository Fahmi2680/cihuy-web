"""One-time initial inventory balance for a fresh production database.

The production fresh-init path stamps production_origin_marker and leaves the
ledger with one system opening row (qty 0). This module allows the first Owner
to record the physical opening balance before the first shift, atomically and
idempotently, without creating deliveries, sales, or discrepancies. Legacy or
already-operational databases never have an eligible origin/marker pair.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import sqlite3
from contextlib import closing
from typing import Any

from .database import connect_validated

APPROVED_BRANCH = "PLAJU"
INITIAL_INVENTORY_REASON = "Saldo awal inventori"
MAX_QUANTITY = 1_000_000
_OPERATION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{7,63}$")


class InitialInventoryError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _error(exc: InitialInventoryError) -> tuple[int, dict[str, Any]]:
    return exc.status, {
        "ok": False,
        "error": exc.message,
        "code": exc.code,
        "retryable": False,
    }


def _origin_present(d: sqlite3.Connection) -> bool:
    return d.execute(
        "select 1 from production_origin_marker where branch_id=?",
        (APPROVED_BRANCH,),
    ).fetchone() is not None


def _marker(d: sqlite3.Connection):
    return d.execute(
        "select branch_id, operation_id, payload_fingerprint, initialized_at, "
        "initialized_by, reason, item_count, total_quantity "
        "from initial_inventory_balance where branch_id=?",
        (APPROVED_BRANCH,),
    ).fetchone()


def _activity_counts(d: sqlite3.Connection) -> dict[str, int]:
    tables = (
        "duty", "sale", "delivery", "delivery_legacy", "delivery_item",
        "delivery_reference_allocation", "correction", "correction_item",
        "stock_discrepancy", "stock_discrepancy_event", "duty_inventory_count",
        "qr_reconciliation", "qr_reconciliation_event", "qr_payment_evidence",
    )
    counts: dict[str, int] = {}
    for table in tables:
        counts[table] = int(d.execute(f"select count(*) from {table}").fetchone()[0])
    return counts


def _unexpected_movements(d: sqlite3.Connection) -> int:
    return int(
        d.execute(
            "select count(*) from stock_movement where not ("
            "branch_id=? and catalog_id=5 and type='awal' and quantity=0 "
            "and actor='sistem' and reference_id is null)"
        , (APPROVED_BRANCH,)).fetchone()[0]
    )


def _eligible_products(d: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = d.execute(
        "select id,name,unit,is_internal from catalog "
        "where branch_id=? and is_active=1 and stock_mode='independent' "
        "order by id",
        (APPROVED_BRANCH,),
    ).fetchall()
    return [
        {
            "catalog_id": int(row[0]),
            "name": row[1],
            "unit": row[2],
            "is_internal": bool(row[3]),
        }
        for row in rows
    ]


def _recorded_items(d: sqlite3.Connection, operation_id: str) -> list[dict[str, Any]]:
    rows = d.execute(
        "select m.id,m.catalog_id,c.name,c.unit,m.quantity,m.actor,m.time,m.reason "
        "from stock_movement m join catalog c on c.id=m.catalog_id "
        "where m.branch_id=? and m.type='awal' and m.reference_id=? "
        "order by m.id",
        (APPROVED_BRANCH, operation_id),
    ).fetchall()
    return [
        {
            "stock_movement_id": int(r[0]),
            "catalog_id": int(r[1]),
            "name": r[2],
            "unit": r[3],
            "quantity": int(r[4]),
            "actor": r[5],
            "time": r[6],
            "reason": r[7],
        }
        for r in rows
    ]


def status(d: sqlite3.Connection) -> dict[str, Any]:
    """Read-only status for the inventory page and API."""
    origin = _origin_present(d)
    marker = _marker(d)
    activities = _activity_counts(d)
    unexpected = _unexpected_movements(d)
    recorded = marker is not None
    eligible = (
        origin
        and not recorded
        and all(value == 0 for value in activities.values())
        and unexpected == 0
    )
    result: dict[str, Any] = {
        "origin_initialized": bool(origin),
        "recorded": recorded,
        "eligible": bool(eligible),
        "recorded_at": marker[3] if marker else None,
        "recorded_by": marker[4] if marker else None,
        "reason": marker[5] if marker else None,
        "operation_id": marker[1] if marker else None,
        "item_count": int(marker[6]) if marker else 0,
        "total_quantity": int(marker[7]) if marker else 0,
        "items": _recorded_items(d, marker[1]) if marker else [],
        "products": _eligible_products(d),
    }
    if not origin:
        result["unavailable_reason"] = "Database ini bukan database production baru."
    elif recorded:
        result["unavailable_reason"] = "Saldo awal sudah dicatat."
    elif not eligible:
        result["unavailable_reason"] = "Saldo awal tidak tersedia setelah aktivitas operasional."
    else:
        result["unavailable_reason"] = None
    return result


def _validate_payload(body: Any) -> tuple[str, list[tuple[int, int]], str]:
    if not isinstance(body, dict):
        raise InitialInventoryError(400, "INVALID_INPUT", "Data saldo awal tidak valid")
    allowed = {"action", "operation_id", "reason", "items"}
    unknown = set(body) - allowed
    if unknown:
        raise InitialInventoryError(400, "INVALID_INPUT", "Data saldo awal tidak valid")
    operation_id = body.get("operation_id")
    if not isinstance(operation_id, str) or not _OPERATION_ID_RE.fullmatch(operation_id):
        raise InitialInventoryError(400, "INVALID_OPERATION_ID", "operation_id saldo awal tidak valid")
    reason = body.get("reason")
    if reason is None:
        reason = INITIAL_INVENTORY_REASON
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 200:
        raise InitialInventoryError(400, "INVALID_REASON", "Alasan saldo awal wajib dan maksimal 200 karakter")
    reason = reason.strip()
    items = body.get("items")
    if not isinstance(items, list) or not items or len(items) > 100:
        raise InitialInventoryError(400, "INVALID_ITEMS", "Daftar produk saldo awal wajib diisi")
    seen: set[int] = set()
    normalized: list[tuple[int, int]] = []
    for item in items:
        if not isinstance(item, dict) or set(item) != {"catalog_id", "quantity"}:
            raise InitialInventoryError(400, "INVALID_ITEMS", "Setiap item wajib berisi catalog_id dan quantity")
        cid = item.get("catalog_id")
        qty = item.get("quantity")
        if type(cid) is not int or cid < 0:
            raise InitialInventoryError(400, "INVALID_ITEMS", "catalog_id harus bilangan bulat >= 0")
        if type(qty) is not int or qty < 0 or qty > MAX_QUANTITY:
            raise InitialInventoryError(400, "INVALID_QUANTITY", "Jumlah saldo awal harus bilangan bulat 0–1000000")
        if cid in seen:
            raise InitialInventoryError(400, "DUPLICATE_PRODUCT", "Produk duplikat pada saldo awal")
        seen.add(cid)
        normalized.append((cid, qty))
    normalized.sort()
    return operation_id, normalized, reason


def _fingerprint(actor: str, items: list[tuple[int, int]], reason: str) -> str:
    canonical = json.dumps(
        {"v": "initial-inventory-v1", "branch": APPROVED_BRANCH, "actor": actor,
         "reason": reason, "items": [{"catalog_id": c, "quantity": q} for c, q in items]},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record(db_path: str, ctx: dict[str, str], body: Any) -> tuple[int, dict[str, Any]]:
    """Record one initial balance inside a single IMMEDIATE transaction."""
    if ctx.get("role") != "owner":
        return _error(InitialInventoryError(403, "FORBIDDEN", "Akses ditolak; hanya owner"))
    try:
        operation_id, items, reason = _validate_payload(body)
    except InitialInventoryError as exc:
        return _error(exc)
    actor = ctx.get("user")
    if not isinstance(actor, str) or not actor:
        return _error(InitialInventoryError(401, "SESSION_INVALID", "Sesi tidak berlaku"))
    fingerprint = _fingerprint(actor, items, reason)
    try:
        with closing(connect_validated(db_path)) as d:
            d.execute("BEGIN IMMEDIATE")
            try:
                marker = _marker(d)
                if marker is not None:
                    if (marker[1] == operation_id and marker[4] == actor
                            and hmac.compare_digest(marker[2], fingerprint)):
                        d.rollback()
                        return 200, {
                            "ok": True,
                            "duplicate": True,
                            "initial_balance": status(d),
                        }
                    d.rollback()
                    raise InitialInventoryError(409, "ALREADY_RECORDED", "Saldo awal sudah dicatat")
                if not _origin_present(d):
                    d.rollback()
                    raise InitialInventoryError(409, "NOT_PRODUCTION_ORIGIN", "Saldo awal hanya tersedia untuk database production baru")
                activities = _activity_counts(d)
                if any(value != 0 for value in activities.values()) or _unexpected_movements(d) != 0:
                    d.rollback()
                    raise InitialInventoryError(409, "OPERATIONAL_ACTIVITY", "Saldo awal tidak tersedia setelah aktivitas operasional")
                for catalog_id, _quantity in items:
                    row = d.execute(
                        "select branch_id,stock_mode,is_active from catalog where id=?",
                        (catalog_id,),
                    ).fetchone()
                    if (row is None or row[0] != APPROVED_BRANCH
                            or row[1] != "independent" or not bool(row[2])):
                        d.rollback()
                        raise InitialInventoryError(400, "INVALID_PRODUCT", "Produk saldo awal harus produk independent aktif")
                for catalog_id, quantity in items:
                    d.execute(
                        "insert into stock_movement"
                        "(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                        "values(?,?,'awal',?,?,?,?)",
                        (APPROVED_BRANCH, catalog_id, quantity, actor, operation_id, reason),
                    )
                d.execute(
                    "insert into initial_inventory_balance"
                    "(branch_id,operation_id,payload_fingerprint,initialized_by,reason,item_count,total_quantity) "
                    "values(?,?,?,?,?,?,?)",
                    (APPROVED_BRANCH, operation_id, fingerprint, actor, reason,
                     len(items), sum(quantity for _, quantity in items)),
                )
                d.commit()
                snapshot = status(d)
            except InitialInventoryError:
                raise
            except Exception:
                d.rollback()
                raise
        return 200, {"ok": True, "duplicate": False, "initial_balance": snapshot}
    except InitialInventoryError as exc:
        return _error(exc)
    except sqlite3.Error:
        return _error(InitialInventoryError(503, "DATABASE_UNAVAILABLE", "Saldo awal tidak tersedia"))
