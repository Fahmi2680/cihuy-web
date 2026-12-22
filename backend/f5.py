"""F5 owner workflows: discrepancy approval/rejection/recount and corrections.

All mutations run in one IMMEDIATE transaction. The module is deliberately
backend-only: the HTTP handlers in server.py parse JSON and call these
functions, so authorization and atomicity stay server-side.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from contextlib import closing
from typing import Any

from .auth import password_hash
from .database import connect_validated
from . import inventory

APPROVED_BRANCH = "PLAJU"
DISCREPANCY_ACTIVE = ("pending", "recount_required")
DISCREPANCY_CLOSED = ("approved", "rejected", "reconciled_without_adjustment", "superseded")
REFUND_METHODS = ("Tunai", "Penyesuaian stok")
PAYMENT_REFUND_METHODS = ("Tunai", "QRIS")
CORRECTION_ACTIONS = ("batal", "retur", "penyesuaian")


class F5Error(Exception):
    def __init__(self, status: int, code: str, message: str, detail: dict[str, Any] | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.detail = detail or {}


def _error(exc: F5Error) -> tuple[int, dict[str, Any]]:
    body: dict[str, Any] = {
        "ok": False,
        "error": exc.message,
        "code": exc.code,
        "retryable": False,
    }
    if exc.detail:
        body["detail"] = exc.detail
    return exc.status, body


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _case_row(d: sqlite3.Connection, case_id: int) -> sqlite3.Row | None:
    return d.execute(
        "select * from stock_discrepancy where id=?", (int(case_id),)
    ).fetchone()


def _computed(d: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    """Server-side book/projected/pending/safe for a discrepancy row.

    Active cases use the anchor pair; resolved/legacy rows report zero pending
    and book stock so history cannot masquerade as an active adjustment.
    """
    status = row["check_status"]
    catalog_id = row["catalog_id"]
    book = int(inventory._book_stock(d, int(catalog_id))) if catalog_id is not None else 0
    if status in DISCREPANCY_ACTIVE and row["anchor_physical"] is not None and row["anchor_book_stock"] is not None:
        anchor_physical = int(row["anchor_physical"])
        anchor_book = int(row["anchor_book_stock"])
        pending = anchor_physical - anchor_book
        projected = book + pending
        safe = max(0, min(book, projected))
    else:
        pending = 0
        projected = book
        safe = max(0, book)
    return {
        "book_stock": book,
        "projected_physical": projected,
        "pending_delta": pending,
        "safe_available": safe,
    }


def _public_case(row: sqlite3.Row, values: dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    result.update(values)
    return result


def _insert_event(
    d: sqlite3.Connection,
    row: sqlite3.Row,
    event: str,
    actor: str,
    *,
    case_version: int,
    values: dict[str, Any],
    note: str | None = None,
    correction_ref_id: str | None = None,
) -> None:
    d.execute(
        "insert into stock_discrepancy_event("
        "discrepancy_id,event,actor,event_at,case_version,book_snapshot,"
        "projected_snapshot,pending_delta,physical_snapshot,note,correction_ref_id"
        ") values(?,?,?,?,?,?,?,?,?,?,?)",
        (
            int(row["id"]),
            event,
            actor,
            _now(),
            int(case_version),
            int(values["book_stock"]),
            int(values["projected_physical"]),
            int(values["pending_delta"]),
            int(row["anchor_physical"]) if row["anchor_physical"] is not None else None,
            note,
            correction_ref_id,
        ),
    )


def _list_query(status: str | None) -> str:
    where = ""
    params: tuple[Any, ...] = ()
    if status:
        where = "where d.check_status=?"
        params = (status,)
    return f"""
        select d.*,
               c.name as catalog_name,
               c.unit as catalog_unit,
               du.user as duty_user,
               du.slot as duty_slot,
               ic.system_quantity as counted_system,
               ic.physical_quantity as counted_physical
        from stock_discrepancy d
        left join catalog c on c.id=d.catalog_id
        left join duty du on du.id=d.duty_id
        left join duty_inventory_count ic on ic.id=d.inventory_count_id
        {where}
        order by d.id desc
        limit 200
    """, params


def list_discrepancies(d: sqlite3.Connection, check_status: str | None = None) -> dict[str, Any]:
    sql, params = _list_query(check_status)
    rows = d.execute(sql, params).fetchall()
    items: list[dict[str, Any]] = []
    for row in rows:
        values = _computed(d, row)
        item = _public_case(row, values)
        items.append(item)
    pending_count = d.execute(
        "select count(*) from stock_discrepancy where check_status in ('pending','recount_required')"
    ).fetchone()[0]
    total_count = d.execute("select count(*) from stock_discrepancy").fetchone()[0]
    return {
        "ok": True,
        "discrepancies": items,
        "pending_count": int(pending_count),
        "total_count": int(total_count),
        "limit": 200,
    }


def get_discrepancy(d: sqlite3.Connection, case_id: int) -> dict[str, Any]:
    row = _case_row(d, case_id)
    if row is None:
        raise F5Error(404, "NOT_FOUND", "Kasus selisih tidak ditemukan")
    values = _computed(d, row)
    catalog = d.execute(
        "select id,name,unit,stock_mode,is_internal,is_active from catalog where id=?",
        (int(row["catalog_id"]),),
    ).fetchone() if row["catalog_id"] is not None else None
    duty = d.execute(
        "select id,user,slot,opened,closed,sys_open,phys_open,sys_close,phys_close from duty where id=?",
        (int(row["duty_id"]),),
    ).fetchone() if row["duty_id"] is not None else None
    count = None
    if row["inventory_count_id"] is not None:
        count = d.execute(
            "select * from duty_inventory_count where id=?",
            (int(row["inventory_count_id"]),),
        ).fetchone()
    events = d.execute(
        "select * from stock_discrepancy_event where discrepancy_id=? order by event_at,id",
        (int(case_id),),
    ).fetchall()
    return {
        "ok": True,
        "discrepancy": _public_case(row, values),
        "catalog": dict(catalog) if catalog else None,
        "duty": dict(duty) if duty else None,
        "inventory_count": dict(count) if count else None,
        "events": [dict(e) for e in events],
    }


def approve_discrepancy(
    db_path: str,
    ctx: dict[str, str],
    case_id: int,
    case_version: int,
    reason: str | None,
    anchor_physical: int | None = None,
    anchor_book_stock: int | None = None,
) -> tuple[int, dict[str, Any]]:
    try:
        with closing(connect_validated(db_path)) as d:
            d.execute("BEGIN IMMEDIATE")
            try:
                row = _case_row(d, case_id)
                if row is None:
                    raise F5Error(404, "NOT_FOUND", "Kasus selisih tidak ditemukan")
                if row["check_status"] != "pending":
                    raise F5Error(
                        409, "CASE_NOT_PENDING",
                        f"Kasus berstatus {row['check_status']}; hanya pending yang dapat disetujui",
                    )
                if int(row["case_version"]) != int(case_version):
                    raise F5Error(
                        409, "STALE_CASE_VERSION",
                        "case_version berubah; periksa kondisi terbaru sebelum approve ulang",
                    )
                if anchor_physical is not None and int(row["anchor_physical"]) != int(anchor_physical):
                    raise F5Error(
                        409, "ANCHOR_CHANGED",
                        "anchor fisik berubah; periksa kondisi terbaru sebelum approve ulang",
                        {"anchor_physical": int(row["anchor_physical"]), "submitted": int(anchor_physical)},
                    )
                if anchor_book_stock is not None and int(row["anchor_book_stock"]) != int(anchor_book_stock):
                    raise F5Error(
                        409, "ANCHOR_CHANGED",
                        "anchor stok buku berubah; periksa kondisi terbaru sebelum approve ulang",
                        {"anchor_book_stock": int(row["anchor_book_stock"]), "submitted": int(anchor_book_stock)},
                    )
                values = _computed(d, row)
                if int(values["pending_delta"]) == 0:
                    raise F5Error(422, "NOTHING_TO_ADJUST", "Tidak ada delta penyesuaian untuk disetujui")
                new_book = int(values["book_stock"]) + int(values["pending_delta"])
                if new_book < 0:
                    raise F5Error(
                        422, "ADJUSTMENT_INFEASIBLE",
                        "Penyesuaian membuat stok buku negatif; pertimbangkan recount/review",
                        {"book_stock": values["book_stock"], "pending_delta": values["pending_delta"]},
                    )
                if int(values["pending_delta"]) < 0:
                    movement_type = "penyesuaian"
                    movement_qty = -int(values["pending_delta"])
                else:
                    movement_type = "masuk"
                    movement_qty = int(values["pending_delta"])
                cur = d.execute(
                    "insert into stock_movement("
                    "branch_id,catalog_id,type,quantity,actor,reference_id,reason"
                    ") values(?,?,?,?,?,?,?)",
                    (
                        APPROVED_BRANCH,
                        int(row["catalog_id"]),
                        movement_type,
                        movement_qty,
                        ctx["user"],
                        str(int(row["id"])),
                        f"Penyesuaian selisih stok (discrepancy #{int(row['id'])})",
                    ),
                )
                movement_id = int(cur.lastrowid)
                clean_reason = (reason or "").strip() or "Disetujui owner"
                cur2 = d.execute(
                    "update stock_discrepancy set "
                    "check_status='approved', resolved_by=?, resolved_at=?, "
                    "resolution_reason=?, correction_ref_id=? "
                    "where id=? and check_status='pending' and case_version=?",
                    (
                        ctx["user"], _now(), clean_reason[:500], str(movement_id),
                        int(row["id"]), int(row["case_version"]),
                    ),
                )
                if cur2.rowcount != 1:
                    raise F5Error(409, "CASE_CHANGED", "Kasus berubah selama approval; ulangi dengan data terbaru")
                row2 = _case_row(d, case_id)
                assert row2 is not None
                values2 = _computed(d, row2)
                _insert_event(
                    d, row2, "approve", ctx["user"],
                    case_version=int(row["case_version"]),
                    values=values2, note=clean_reason, correction_ref_id=str(movement_id),
                )
                d.commit()
                return 200, {
                    "ok": True,
                    "discrepancy": _public_case(row2, values2),
                    "stock_movement_id": movement_id,
                    "pending_delta": int(values["pending_delta"]),
                }
            except F5Error as exc:
                d.rollback()
                return _error(exc)
            except sqlite3.Error:
                d.rollback()
                return 503, {"ok": False, "error": "Gagal memproses persetujuan", "code": "DB_UNAVAILABLE", "retryable": True}
    except sqlite3.Error:
        return 503, {"ok": False, "error": "Database tidak tersedia", "code": "DB_UNAVAILABLE", "retryable": True}


def reject_discrepancy(
    db_path: str,
    ctx: dict[str, str],
    case_id: int,
    case_version: int | None,
    reason: str,
) -> tuple[int, dict[str, Any]]:
    try:
        with closing(connect_validated(db_path)) as d:
            d.execute("BEGIN IMMEDIATE")
            try:
                row = _case_row(d, case_id)
                if row is None:
                    raise F5Error(404, "NOT_FOUND", "Kasus selisih tidak ditemukan")
                if row["check_status"] != "pending":
                    raise F5Error(
                        409, "CASE_NOT_PENDING",
                        f"Kasus berstatus {row['check_status']}; hanya pending yang dapat ditolak",
                    )
                if case_version is not None and int(row["case_version"]) != int(case_version):
                    raise F5Error(
                        409, "STALE_CASE_VERSION",
                        "case_version berubah; periksa kondisi terbaru sebelum tolak ulang",
                    )
                clean_reason = (reason or "").strip()
                if not clean_reason:
                    raise F5Error(422, "REASON_REQUIRED", "Alasan penolakan wajib diisi")
                sql = (
                    "update stock_discrepancy set "
                    "check_status='recount_required', resolved_by=?, resolved_at=?, "
                    "resolution_reason=?, correction_ref_id=NULL "
                    "where id=? and check_status='pending'"
                )
                params: list[Any] = [ctx["user"], _now(), clean_reason[:500], int(row["id"])]
                if case_version is not None:
                    sql += " and case_version=?"
                    params.append(int(row["case_version"]))
                cur = d.execute(sql, params)
                if cur.rowcount != 1:
                    raise F5Error(409, "CASE_CHANGED", "Kasus berubah selama penolakan; ulangi dengan data terbaru")
                row2 = _case_row(d, case_id)
                assert row2 is not None
                values2 = _computed(d, row2)
                _insert_event(
                    d, row2, "reject", ctx["user"],
                    case_version=int(row["case_version"]),
                    values=values2, note=clean_reason,
                )
                d.commit()
                return 200, {
                    "ok": True,
                    "discrepancy": _public_case(row2, values2),
                    "stock_movement_id": None,
                }
            except F5Error as exc:
                d.rollback()
                return _error(exc)
            except sqlite3.Error:
                d.rollback()
                return 503, {"ok": False, "error": "Gagal memproses penolakan", "code": "DB_UNAVAILABLE", "retryable": True}
    except sqlite3.Error:
        return 503, {"ok": False, "error": "Database tidak tersedia", "code": "DB_UNAVAILABLE", "retryable": True}


def recount_discrepancy(
    db_path: str,
    ctx: dict[str, str],
    case_id: int,
    physical_quantity: int,
    note: str | None,
) -> tuple[int, dict[str, Any]]:
    try:
        with closing(connect_validated(db_path)) as d:
            d.execute("BEGIN IMMEDIATE")
            try:
                row = _case_row(d, case_id)
                if row is None:
                    raise F5Error(404, "NOT_FOUND", "Kasus selisih tidak ditemukan")
                if row["check_status"] != "recount_required":
                    raise F5Error(
                        409, "RECOUNT_NOT_REQUIRED",
                        f"Kasus berstatus {row['check_status']}; recount hanya untuk recount_required",
                    )
                values = _computed(d, row)
                book = int(values["book_stock"])
                projected = int(values["projected_physical"])
                physical = int(physical_quantity)
                clean_note = (note or "").strip()[:500] or None
                if physical == book:
                    new_status = "reconciled_without_adjustment"
                    anchor_physical = book
                    anchor_book = book
                    reason = clean_note or "Recount fisik sesuai stok buku; tanpa penyesuaian"
                    event = "recount_reconciled"
                else:
                    new_status = "pending"
                    anchor_physical = physical
                    anchor_book = book
                    reason = clean_note or "Recount dikembalikan pending untuk review ulang"
                    event = "recount_pending"
                resolved_by = None if new_status == "pending" else ctx["user"]
                resolved_at = None if new_status == "pending" else _now()
                cur = d.execute(
                    "update stock_discrepancy set "
                    "check_status=?, anchor_physical=?, anchor_book_stock=?, "
                    "case_version=case_version+1, resolved_by=?, resolved_at=?, "
                    "resolution_reason=?, correction_ref_id=NULL "
                    "where id=? and check_status='recount_required'",
                    (
                        new_status, anchor_physical, anchor_book, resolved_by, resolved_at,
                        reason[:500], int(row["id"]),
                    ),
                )
                if cur.rowcount != 1:
                    raise F5Error(409, "CASE_CHANGED", "Kasus berubah selama recount; ulangi dengan data terbaru")
                row2 = _case_row(d, case_id)
                assert row2 is not None
                values2 = _computed(d, row2)
                _insert_event(
                    d, row2, event, ctx["user"],
                    case_version=int(row["case_version"]) + 1,
                    values=values2, note=clean_note,
                )
                d.commit()
                return 200, {
                    "ok": True,
                    "discrepancy": _public_case(row2, values2),
                    "new_status": new_status,
                    "case_version": int(row2["case_version"]),
                }
            except F5Error as exc:
                d.rollback()
                return _error(exc)
            except sqlite3.Error:
                d.rollback()
                return 503, {"ok": False, "error": "Gagal memproses recount", "code": "DB_UNAVAILABLE", "retryable": True}
    except sqlite3.Error:
        return 503, {"ok": False, "error": "Database tidak tersedia", "code": "DB_UNAVAILABLE", "retryable": True}


# ---------------------------------------------------------------------------
# Corrections, returns and refunds
# ---------------------------------------------------------------------------

def _refund_header_method(lines: list[dict[str, Any]]) -> str:
    """Aggregate the correction header refund method from payment refunds only.

    Penyesuaian stok is a stock movement, never a payment refund method, so it
    must not turn an all-cash refund into Campuran.  QRIS is handled here for
    payment-method aggregation even though the current F5 input domain accepts
    Tunai/Penyesuaian stok.
    """
    payment_methods = {
        str(line.get("refund_method"))
        for line in lines
        if line.get("refund_method") in PAYMENT_REFUND_METHODS
    }
    if payment_methods == {"Tunai"}:
        return "Tunai"
    if payment_methods == {"QRIS"}:
        return "QRIS"
    if len(payment_methods) > 1:
        return "Campuran"
    if any(line.get("refund_method") == "Penyesuaian stok" for line in lines):
        return "Penyesuaian stok"
    return "Penyesuaian stok"


def _require_text(value: Any, field: str, max_len: int = 500, required: bool = True) -> str:
    if not isinstance(value, str):
        if required:
            raise F5Error(422, "INVALID_INPUT", f"{field} harus teks")
        return ""
    value = value.strip()
    if required and not value:
        raise F5Error(422, "INVALID_INPUT", f"{field} wajib diisi")
    if len(value) > max_len:
        raise F5Error(422, "INVALID_INPUT", f"{field} maksimal {max_len} karakter")
    return value


def _require_int(value: Any, field: str, minimum: int = 1) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise F5Error(422, "INVALID_INPUT", f"{field} harus bilangan bulat >= {minimum}")
    return int(value)


def _correction_fingerprint(body: dict[str, Any]) -> str:
    raw_items = body.get("items")
    if isinstance(raw_items, list):
        items: list[dict[str, Any]] = []
        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            items.append({
                "catalog_id": raw.get("catalog_id"),
                "qty": raw.get("qty"),
                "refund_method": raw.get("refund_method"),
                "refund_amount": raw.get("refund_amount"),
            })
        items.sort(key=lambda x: (str(x["catalog_id"]), str(x["qty"]), str(x["refund_method"]), str(x["refund_amount"])))
    else:
        items = None
    canonical = {
        "reference_type": body.get("reference_type"),
        "reference_id": str(body.get("reference_id") or ""),
        "reason": (body.get("reason") or "").strip(),
        "act_koreksi": body.get("act_koreksi"),
        "items": items,
        "direction": body.get("direction"),
        "qty_kembali": body.get("qty_kembali", body.get("qty")),
        "refund_method": body.get("refund_method"),
    }
    return hashlib.sha256(
        json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    ).hexdigest()


def _remaining_by_catalog(
    d: sqlite3.Connection, sale_id: str
) -> dict[int, dict[str, Any]]:
    originals = d.execute(
        "select catalog_id, quantity, historical_price, subtotal, historical_name "
        "from sale_item where sale_id=? order by catalog_id",
        (sale_id,),
    ).fetchall()
    prior_rows = d.execute(
        "select ci.catalog_id, sum(ci.qty) as returned "
        "from correction_item ci "
        "join correction c on c.id=ci.correction_id "
        "where c.reference_type='sale' and c.reference_id=? and ci.sale_id=? "
        "group by ci.catalog_id",
        (sale_id, sale_id),
    ).fetchall()
    prior = {int(r["catalog_id"]): int(r["returned"]) for r in prior_rows}
    result: dict[int, dict[str, Any]] = {}
    for row in originals:
        catalog_id = int(row["catalog_id"])
        original_qty = int(row["quantity"])
        returned = prior.get(catalog_id, 0)
        if returned >= original_qty:
            continue
        result[catalog_id] = {
            "original_qty": original_qty,
            "returned_qty": returned,
            "remaining_qty": original_qty - returned,
            "historical_price": int(row["historical_price"]),
            "subtotal": int(row["subtotal"]),
            "historical_name": row["historical_name"],
        }
    return result


def _parse_sale_lines(
    d: sqlite3.Connection,
    sale_id: str,
    act: str,
    body: dict[str, Any],
) -> list[dict[str, Any]]:
    remaining = _remaining_by_catalog(d, sale_id)
    if not remaining:
        raise F5Error(422, "NOTHING_TO_RETURN", "Transaksi tidak memiliki sisa produk yang dapat dikembalikan")
    raw_items = body.get("items")
    default_method = body.get("refund_method")
    if default_method is not None and default_method not in REFUND_METHODS:
        raise F5Error(422, "INVALID_REFUND_METHOD", "refund_method harus Tunai atau Penyesuaian stok")

    lines: list[dict[str, Any]] = []
    if act == "batal":
        if raw_items is None:
            for catalog_id, info in sorted(remaining.items()):
                lines.append({
                    "catalog_id": catalog_id,
                    "qty": int(info["remaining_qty"]),
                    "refund_method": default_method,
                    "refund_amount": None,
                    "info": info,
                })
        else:
            if not isinstance(raw_items, list) or not raw_items:
                raise F5Error(422, "ITEMS_REQUIRED", "items harus array tidak kosong")
            seen: set[int] = set()
            for raw in raw_items:
                if not isinstance(raw, dict):
                    raise F5Error(422, "INVALID_ITEMS", "setiap item harus objek")
                catalog_id = _require_int(raw.get("catalog_id"), "catalog_id", 0)
                qty = _require_int(raw.get("qty"), "qty")
                if catalog_id not in remaining:
                    raise F5Error(422, "INVALID_ITEM", "Item tidak ada pada transaksi atau sudah semua dikembalikan")
                if catalog_id in seen:
                    raise F5Error(422, "DUPLICATE_ITEM", "Item duplikat dalam satu koreksi")
                seen.add(catalog_id)
                info = remaining[catalog_id]
                if qty != int(info["remaining_qty"]):
                    raise F5Error(
                        422, "INCOMPLETE_CANCELLATION",
                        "Koreksi batal harus memuat seluruh sisa produk transaksi",
                        {"catalog_id": catalog_id, "remaining_qty": info["remaining_qty"], "requested_qty": qty},
                    )
                lines.append({
                    "catalog_id": catalog_id,
                    "qty": qty,
                    "refund_method": raw.get("refund_method", default_method),
                    "refund_amount": raw.get("refund_amount"),
                    "info": info,
                })
            if seen != set(remaining):
                missing = sorted(set(remaining) - seen)
                raise F5Error(
                    422, "INCOMPLETE_CANCELLATION",
                    "Koreksi batal belum memuat semua sisa produk",
                    {"missing_catalog_ids": missing},
                )
    else:  # retur
        if raw_items is None:
            raise F5Error(422, "ITEMS_REQUIRED", "items wajib untuk retur parsial")
        if not isinstance(raw_items, list) or not raw_items:
            raise F5Error(422, "ITEMS_REQUIRED", "items harus array tidak kosong")
        seen = set()
        for raw in raw_items:
            if not isinstance(raw, dict):
                raise F5Error(422, "INVALID_ITEMS", "setiap item harus objek")
            catalog_id = _require_int(raw.get("catalog_id"), "catalog_id", 0)
            qty = _require_int(raw.get("qty"), "qty")
            if catalog_id not in remaining:
                raise F5Error(422, "INVALID_ITEM", "Item tidak ada pada transaksi atau sudah semua dikembalikan")
            if catalog_id in seen:
                raise F5Error(422, "DUPLICATE_ITEM", "Item duplikat dalam satu koreksi")
            seen.add(catalog_id)
            info = remaining[catalog_id]
            if qty > int(info["remaining_qty"]):
                raise F5Error(
                    422, "RETURN_EXCEEDS_SOLD",
                    "Jumlah retur melebihi stok yang sudah dibeli dan belum dikembalikan",
                    {
                        "catalog_id": catalog_id,
                        "remaining_qty": info["remaining_qty"],
                        "requested_qty": qty,
                    },
                )
            lines.append({
                "catalog_id": catalog_id,
                "qty": qty,
                "refund_method": raw.get("refund_method", default_method),
                "refund_amount": raw.get("refund_amount"),
                "info": info,
            })
    return lines


def _historical_shared_pool_components(
    d: sqlite3.Connection,
    sale_id: str,
    package_id: int,
    return_qty: int,
    original_qty: int,
    prior_returned_qty: int = 0,
) -> list[tuple[int, int]] | None:
    """Resolve a shared_pool return from the sale's historical stock movements.

    package_composition is the current catalog recipe, not a receipt of what
    was sold.  A sale with one shared_pool line leaves one movement per
    component with reason ``Penjualan paket``; those movements are the
    evidence of the historical composition.  Partial returns restore the
    historical proportion, and repeated partial returns allocate cumulative
    quantities so rounding cannot double- or under-restore stock.  If the sale
    has no usable historical movement, return None so the caller refuses
    instead of guessing.
    """
    if int(return_qty) <= 0 or int(original_qty) <= 0:
        return None
    if int(prior_returned_qty) < 0 or int(prior_returned_qty) + int(return_qty) > int(original_qty):
        return None
    shared_count = d.execute(
        "select count(*) from sale_item si "
        "join catalog c on c.id=si.catalog_id "
        "where si.sale_id=? and c.stock_mode='shared_pool'",
        (sale_id,),
    ).fetchone()[0]
    if int(shared_count) != 1:
        # Several package lines sharing a component cannot be split from an
        # aggregate movement; refusing is safer than guessing the split.
        return None
    rows = d.execute(
        "select catalog_id, sum(quantity) as quantity "
        "from stock_movement "
        "where reference_id=? and type='keluar' and reason in ('Penjualan paket','Penjualan') "
        "group by catalog_id order by catalog_id",
        (sale_id,),
    ).fetchall()
    if not rows:
        return None
    component_ids = [int(r["catalog_id"]) for r in rows]
    placeholders = ",".join("?" for _ in component_ids)
    extra_items = d.execute(
        f"select count(*) from sale_item "
        f"where sale_id=? and catalog_id in ({placeholders}) "
        f"and catalog_id != ?",
        (sale_id, *component_ids, int(package_id)),
    ).fetchone()[0]
    if int(extra_items) != 0:
        # A standalone line for a component would mix with the package
        # movement and make the split ambiguous.
        return None

    def components_for(qty: int) -> dict[int, int] | None:
        if qty <= 0:
            return {}
        result: dict[int, int] = {}
        for row in rows:
            movement_qty = int(row["quantity"])
            if movement_qty <= 0:
                return None
            numerator = movement_qty * int(qty)
            restored, remainder = divmod(numerator, int(original_qty))
            if remainder * 2 >= int(original_qty):
                restored += 1
            if restored > movement_qty:
                return None
            if restored > 0:
                result[int(row["catalog_id"])] = int(restored)
        return result

    prior_qty = int(prior_returned_qty)
    if prior_qty == 0:
        # Stock-adjustment returns do not create a package correction_item line,
        # so recover the prior package quantity from the component stock
        # movements already restored by earlier corrections.  This keeps
        # repeated partial returns cumulative and prevents double restoration.
        restored_rows = d.execute(
            "select ci.catalog_id, sum(sm.quantity) as quantity "
            "from correction_item ci "
            "join correction c on c.id=ci.correction_id "
            "join stock_movement sm on sm.id=ci.stock_movement_id "
            f"where c.reference_type='sale' and c.reference_id=? and ci.sale_id=? "
            f"and ci.catalog_id in ({placeholders}) and sm.type='masuk' "
            "group by ci.catalog_id",
            (sale_id, sale_id, *component_ids),
        ).fetchall()
        if restored_rows:
            prior_components = {int(r["catalog_id"]): int(r["quantity"]) for r in restored_rows}
            matched: int | None = None
            for candidate in range(1, int(original_qty) + 1):
                if components_for(candidate) == prior_components:
                    matched = candidate
                    break
            if matched is None:
                return None
            prior_qty = matched
    if prior_qty + int(return_qty) > int(original_qty):
        return None
    cumulative_qty = prior_qty + int(return_qty)
    cumulative = components_for(cumulative_qty)
    prior = components_for(prior_qty)
    if cumulative is None or prior is None:
        return None
    components: list[tuple[int, int]] = []
    for catalog_id, full_qty in cumulative.items():
        restored = full_qty - int(prior.get(catalog_id, 0))
        if restored <= 0:
            # If a component was already fully restored by an earlier
            # partial return, do not restore it again.
            continue
        if restored > int(next(r["quantity"] for r in rows if int(r["catalog_id"]) == catalog_id)):
            return None
        components.append((catalog_id, int(restored)))
    return components


def _aggregate_shared_pool_full_cancel_components(
    d: sqlite3.Connection,
    sale_id: str,
) -> list[tuple[int, int]] | None:
    """Resolve aggregate component restoration for a multi-shared_pool full cancel.

    F4 aggregates component demand across all shared_pool lines in one sale and
    records one ``stock_movement`` per physical holder.  A full cancellation can
    therefore restore the historical aggregate outflow without splitting it
    per package.  The historical movement rows are the evidence; current
    package_composition is never used to reconstruct history.

    Fail closed when the evidence is missing/ambiguous, when a standalone
    component line is mixed into the sale, or when an earlier correction
    restored shared_pool components without a corresponding package line
    (which would make the remaining package/refund quantities ambiguous).
    """
    shared_rows = d.execute(
        "select distinct si.catalog_id from sale_item si "
        "join catalog c on c.id=si.catalog_id "
        "where si.sale_id=? and c.stock_mode='shared_pool'",
        (sale_id,),
    ).fetchall()
    package_ids = sorted({int(row["catalog_id"]) for row in shared_rows})
    if len(package_ids) <= 1:
        return None

    historical = d.execute(
        "select catalog_id, sum(quantity) as quantity "
        "from stock_movement "
        "where reference_id=? and type='keluar' "
        "and reason in ('Penjualan paket','Penjualan') "
        "group by catalog_id order by catalog_id",
        (sale_id,),
    ).fetchall()
    if not historical:
        return None
    component_ids = [int(row["catalog_id"]) for row in historical]
    if any(int(row["quantity"]) <= 0 for row in historical):
        return None

    component_ph = ",".join("?" for _ in component_ids)
    package_ph = ",".join("?" for _ in package_ids)
    standalone_component = d.execute(
        f"select count(*) from sale_item "
        f"where sale_id=? and catalog_id in ({component_ph}) "
        f"and catalog_id not in ({package_ph})",
        (sale_id, *component_ids, *package_ids),
    ).fetchone()[0]
    if int(standalone_component) != 0:
        return None

    prior_rows = d.execute(
        "select c.id as correction_id, ci.catalog_id, ci.qty, "
        "ci.stock_movement_id, sm.type as movement_type, sm.quantity as restored "
        "from correction c "
        "join correction_item ci on ci.correction_id=c.id "
        "left join stock_movement sm on sm.id=ci.stock_movement_id "
        "where c.reference_type='sale' and c.reference_id=? and ci.sale_id=? "
        "order by c.id, ci.id",
        (sale_id, sale_id),
    ).fetchall()
    by_correction: dict[int, list[sqlite3.Row]] = {}
    for row in prior_rows:
        by_correction.setdefault(int(row["correction_id"]), []).append(row)

    prior_restored: dict[int, int] = {}
    for items in by_correction.values():
        has_component = any(
            int(item["catalog_id"]) in component_ids and int(item["qty"]) > 0
            for item in items
        )
        has_package = any(
            int(item["catalog_id"]) in package_ids and int(item["qty"]) > 0
            for item in items
        )
        if has_component and not has_package:
            # A prior shared_pool stock-adjustment return did not record a
            # package line; remaining package/refund quantity is ambiguous.
            return None
        for item in items:
            catalog_id = int(item["catalog_id"])
            if catalog_id not in component_ids or int(item["qty"]) <= 0:
                continue
            if item["stock_movement_id"] is None or item["movement_type"] != "masuk":
                return None
            prior_restored[catalog_id] = prior_restored.get(catalog_id, 0) + int(
                item["restored"] or 0
            )

    if set(prior_restored) - set(component_ids):
        return None
    remaining: list[tuple[int, int]] = []
    for row in historical:
        catalog_id = int(row["catalog_id"])
        restored = int(prior_restored.get(catalog_id, 0))
        historical_qty = int(row["quantity"])
        if restored < 0 or restored > historical_qty:
            return None
        left = historical_qty - restored
        if left > 0:
            remaining.append((catalog_id, left))
    if not remaining:
        return None
    return remaining


def _prepare_sale_lines(
    d: sqlite3.Connection,
    sale: sqlite3.Row,
    lines: list[dict[str, Any]],
    act: str | None = None,
) -> list[dict[str, Any]]:
    sale_total = int(
        d.execute(
            "select coalesce(sum(subtotal),0) from sale_item where sale_id=?",
            (sale["id"],),
        ).fetchone()[0]
    )
    if sale_total <= 0:
        sale_total = int(sale["cash_amount"]) + int(sale["qr_amount"])
    # Cash actually collected = transaction value minus QRIS portion.
    # cash_amount for Tunai is the tender (may include change), so it must not
    # be used as the refund ceiling.
    cash_remaining = sale_total - int(sale["qr_amount"])
    prior_cash = d.execute(
        "select coalesce(sum(ci.refund_amount),0) as total "
        "from correction_item ci "
        "join correction c on c.id=ci.correction_id "
        "where c.reference_type='sale' and c.reference_id=? and ci.sale_id=? "
        "and ci.refund_method='Tunai'",
        (sale["id"], sale["id"]),
    ).fetchone()[0]
    cash_remaining -= int(prior_cash)
    if cash_remaining < 0:
        cash_remaining = 0

    shared_pool_ids = {
        int(row["catalog_id"])
        for row in d.execute(
            "select si.catalog_id from sale_item si "
            "join catalog c on c.id=si.catalog_id "
            "where si.sale_id=? and c.stock_mode='shared_pool'",
            (sale["id"],),
        ).fetchall()
    }
    use_aggregate = (
        act == "batal"
        and len(shared_pool_ids) > 1
        and any(int(line["catalog_id"]) in shared_pool_ids for line in lines)
    )
    aggregate_components: list[tuple[int, int]] | None = None
    if use_aggregate:
        aggregate_components = _aggregate_shared_pool_full_cancel_components(d, sale["id"])
        if aggregate_components is None:
            first_line = next(
                line for line in lines if int(line["catalog_id"]) in shared_pool_ids
            )
            if first_line.get("refund_method") == "Tunai":
                raise F5Error(
                    422,
                    "SHARED_POOL_STOCK_ADJUSTMENT_REQUIRED",
                    "Retur paket shared_pool tunai memerlukan bukti komposisi historis; "
                    "tidak ada mutasi stok yang dibuat",
                    {"catalog_id": int(first_line["catalog_id"])},
                )
            raise F5Error(
                422,
                "PACKAGE_COMPOSITION_REVIEW",
                "Retur paket shared_pool memerlukan bukti komposisi historis; "
                "tidak ada mutasi stok yang dibuat",
                {"catalog_id": int(first_line["catalog_id"])},
            )

    prepared: list[dict[str, Any]] = []
    for line in lines:
        info = line["info"]
        catalog_id = int(line["catalog_id"])
        qty = int(line["qty"])
        value = int(info["historical_price"]) * qty
        method = line.get("refund_method")
        if method not in REFUND_METHODS:
            raise F5Error(422, "REFUND_METHOD_REQUIRED", "refund_method wajib Tunai atau Penyesuaian stok")
        catalog = d.execute(
            "select id,name,stock_mode from catalog where id=?", (catalog_id,)
        ).fetchone()
        if catalog is None:
            raise F5Error(422, "INVALID_PRODUCT", "Produk tidak ditemukan")
        mode = catalog["stock_mode"]
        stock_restore = False
        shared_components: list[tuple[int, int]] | None = None
        if mode == "independent":
            stock_restore = True
        else:
            # shared_pool/untracked need a business decision or do not move stock.
            if mode == "untracked" and method == "Penyesuaian stok":
                raise F5Error(
                    422, "UNTRACKED_NO_STOCK_MUTATION",
                    "Produk untracked tidak menghasilkan mutasi stok",
                )
            if mode == "shared_pool" and not use_aggregate:
                # Historical movement, not the current catalog recipe.
                shared_components = _historical_shared_pool_components(
                    d, sale["id"], catalog_id, qty, int(info["original_qty"]),
                    int(info["returned_qty"]),
                )
                if shared_components is None:
                    if method == "Tunai":
                        raise F5Error(
                            422, "SHARED_POOL_STOCK_ADJUSTMENT_REQUIRED",
                            "Retur paket shared_pool tunai memerlukan bukti komposisi historis; "
                            "tidak ada mutasi stok yang dibuat",
                            {"catalog_id": catalog_id},
                        )
                    raise F5Error(
                        422, "PACKAGE_COMPOSITION_REVIEW",
                        "Retur paket shared_pool memerlukan bukti komposisi historis; "
                        "tidak ada mutasi stok yang dibuat",
                        {"catalog_id": catalog_id},
                    )
        explicit_amount = line.get("refund_amount")
        if method == "Tunai":
            if explicit_amount is not None:
                amount = _require_int(explicit_amount, "refund_amount", 1)
                if amount > value:
                    raise F5Error(
                        422, "REFUND_AMOUNT_MISMATCH",
                        "Refund tunai tidak boleh melebihi nilai historis produk yang dikembalikan",
                        {"catalog_id": catalog_id, "value": value, "requested": amount},
                    )
            else:
                amount = value
            if amount > cash_remaining:
                raise F5Error(
                    422, "REFUND_EXCEEDS_PAID",
                    "Refund tunai melebihi sisa uang tunai yang dibayarkan setelah refund sebelumnya",
                    {"cash_remaining": cash_remaining, "requested": amount},
                )
            cash_remaining -= amount
        else:
            if explicit_amount not in (None, 0):
                raise F5Error(
                    422, "REFUND_AMOUNT_MISMATCH",
                    "Penyesuaian stok tidak boleh memiliki refund tunai",
                    {"catalog_id": catalog_id, "requested": explicit_amount},
                )
            amount = 0
        if mode == "shared_pool":
            if method == "Tunai":
                prepared.append({
                    "catalog_id": catalog_id,
                    "qty": qty,
                    "refund_method": "Tunai",
                    "refund_amount": amount,
                    "value": value,
                    "info": info,
                    "stock_restore": False,
                    "stock_movement_type": None,
                })
            if use_aggregate:
                continue
            for component_id, restored_qty in (shared_components or []):
                prepared.append({
                    "catalog_id": component_id,
                    "qty": restored_qty,
                    "refund_method": "Penyesuaian stok",
                    "refund_amount": 0,
                    "value": 0,
                    "info": {
                        "original_qty": restored_qty,
                        "returned_qty": restored_qty,
                        "remaining_qty": restored_qty,
                        "historical_price": 0,
                        "subtotal": 0,
                        "historical_name": None,
                    },
                    "stock_restore": True,
                    "stock_movement_type": "masuk",
                })
            continue
        prepared.append({
            "catalog_id": catalog_id,
            "qty": qty,
            "refund_method": method,
            "refund_amount": amount,
            "value": value,
            "info": info,
            "stock_restore": stock_restore,
            "stock_movement_type": "masuk" if stock_restore else None,
        })
    if use_aggregate:
        for component_id, restored_qty in (aggregate_components or []):
            prepared.append({
                "catalog_id": component_id,
                "qty": restored_qty,
                "refund_method": "Penyesuaian stok",
                "refund_amount": 0,
                "value": 0,
                "info": {
                    "original_qty": restored_qty,
                    "returned_qty": restored_qty,
                    "remaining_qty": restored_qty,
                    "historical_price": 0,
                    "subtotal": 0,
                    "historical_name": None,
                },
                "stock_restore": True,
                "stock_movement_type": "masuk",
            })
    return prepared


def _load_correction(d: sqlite3.Connection, correction_id: int) -> dict[str, Any]:
    row = d.execute("select * from correction where id=?", (int(correction_id),)).fetchone()
    if row is None:
        raise F5Error(404, "NOT_FOUND", "Koreksi tidak ditemukan")
    items = d.execute(
        "select ci.*, c.name as catalog_name, s.status as sale_status "
        "from correction_item ci "
        "left join catalog c on c.id=ci.catalog_id "
        "left join sale s on s.id=ci.sale_id "
        "where ci.correction_id=? order by ci.id",
        (int(correction_id),),
    ).fetchall()
    result = dict(row)
    result["items"] = [dict(i) for i in items]
    return result


def _list_corrections(
    d: sqlite3.Connection,
    limit: int = 500,
    offset: int = 0,
    q: str | None = None,
    act: str | None = None,
) -> dict[str, Any]:
    where: list[str] = []
    params: list[Any] = []
    if act is not None:
        act = str(act).strip() or None
        if act not in {"batal", "retur", "penyesuaian"}:
            raise F5Error(422, "INVALID_ACTION", "act_koreksi harus batal, retur, atau penyesuaian")
        where.append("c.act_koreksi = ?")
        params.append(act)
    if q is not None:
        q = str(q).strip()[:128]
        if q:
            where.append(
                "(c.reason LIKE ? OR c.actor LIKE ? OR c.operation_id LIKE ? "
                "OR c.reference_id LIKE ? OR CAST(c.id AS TEXT) LIKE ?)"
            )
            params.extend([f"%{q}%"] * 5)
    where_sql = " and ".join(where) if where else "1=1"
    total = int(d.execute(f"select count(*) from correction c where {where_sql}", params).fetchone()[0])
    headers = d.execute(
        f"select c.* from correction c where {where_sql} order by c.id desc limit ? offset ?",
        (*params, limit, offset),
    ).fetchall()
    items_by_correction: dict[int, list[dict[str, Any]]] = {}
    if headers:
        ids = [int(row["id"]) for row in headers]
        placeholders = ",".join("?" for _ in ids)
        item_rows = d.execute(
            f"select ci.*, cat.name as catalog_name, s.status as sale_status "
            f"from correction_item ci "
            f"left join catalog cat on cat.id=ci.catalog_id "
            f"left join sale s on s.id=ci.sale_id "
            f"where ci.correction_id in ({placeholders}) order by ci.id",
            ids,
        ).fetchall()
        for row in item_rows:
            cid = int(row["correction_id"])
            items_by_correction.setdefault(cid, []).append({
                "id": int(row["id"]),
                "sale_id": row["sale_id"],
                "catalog_id": int(row["catalog_id"]),
                "catalog_name": row["catalog_name"],
                "qty": int(row["qty"]),
                "refund_method": row["refund_method"],
                "refund_amount": int(row["refund_amount"]),
                "stock_movement_id": row["stock_movement_id"],
                "direction": row["direction"],
                "sale_status": row["sale_status"],
            })
    corrections = []
    for header in headers:
        item = dict(header)
        item["items"] = items_by_correction.get(int(header["id"]), [])
        corrections.append(item)
    return {
        "ok": True,
        "corrections": corrections,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def create_correction(
    db_path: str,
    ctx: dict[str, str],
    body: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    try:
        with closing(connect_validated(db_path)) as d:
            d.execute("BEGIN IMMEDIATE")
            try:
                operation_id = _require_text(body.get("operation_id"), "operation_id", 128)
                reference_type = body.get("reference_type")
                if reference_type not in ("sale", "stock_movement"):
                    raise F5Error(422, "INVALID_REFERENCE_TYPE", "reference_type harus sale atau stock_movement")
                reference_id = _require_text(body.get("reference_id"), "reference_id", 128)
                reason = _require_text(body.get("reason"), "reason", 500)
                act = body.get("act_koreksi")
                if act not in CORRECTION_ACTIONS:
                    raise F5Error(422, "INVALID_ACTION", "act_koreksi harus batal, retur, atau penyesuaian")
                fingerprint = _correction_fingerprint(body)

                existing = d.execute(
                    "select id,payload_fingerprint from correction where operation_id=?",
                    (operation_id,),
                ).fetchone()
                if existing is not None:
                    if existing["payload_fingerprint"] != fingerprint:
                        raise F5Error(
                            409, "IDEMPOTENCY_CONFLICT",
                            "operation_id sudah dipakai dengan payload berbeda",
                        )
                    d.rollback()
                    return 200, {
                        "ok": True,
                        "duplicate": True,
                        "correction": _load_correction(d, int(existing["id"])),
                    }

                lines: list[dict[str, Any]] = []
                header_method: str | None = None
                header_refund_amount = 0

                if reference_type == "sale":
                    sale = d.execute(
                        "select id,duty_id,seller,status,cash_amount,qr_amount,payment_method "
                        "from sale where id=?",
                        (reference_id,),
                    ).fetchone()
                    if sale is None:
                        raise F5Error(404, "NOT_FOUND", "Transaksi penjualan tidak ditemukan")
                    if sale["status"] != "aktif":
                        raise F5Error(
                            409, "ALREADY_CANCELLED",
                            "Transaksi sudah batal; tidak dapat dikoreksi lagi",
                        )
                    if act not in ("batal", "retur"):
                        raise F5Error(422, "INVALID_ACTION", "Untuk reference sale, act_koreksi harus batal atau retur")
                    raw_lines = _parse_sale_lines(d, reference_id, act, body)
                    lines = _prepare_sale_lines(d, sale, raw_lines, act)
                    header_method = _refund_header_method(lines)
                    header_refund_amount = sum(int(line["refund_amount"]) for line in lines)
                else:
                    if act != "penyesuaian":
                        raise F5Error(422, "INVALID_ACTION", "Untuk reference stock_movement, act_koreksi harus penyesuaian")
                    movement = d.execute(
                        "select id,catalog_id,type,quantity,actor,reference_id,reason "
                        "from stock_movement where id=?",
                        (int(reference_id),),
                    ).fetchone()
                    if movement is None:
                        raise F5Error(404, "NOT_FOUND", "Mutasi stok tidak ditemukan")
                    catalog = d.execute(
                        "select id,stock_mode from catalog where id=?",
                        (int(movement["catalog_id"]),),
                    ).fetchone()
                    if catalog is None:
                        raise F5Error(422, "INVALID_PRODUCT", "Produk mutasi stok tidak ditemukan")
                    if catalog["stock_mode"] == "untracked":
                        raise F5Error(
                            422, "UNTRACKED_NO_STOCK_MUTATION",
                            "Produk untracked tidak menghasilkan mutasi stok",
                        )
                    direction = body.get("direction")
                    if direction not in ("masuk", "keluar"):
                        raise F5Error(422, "INVALID_DIRECTION", "direction harus masuk atau keluar")
                    qty = body.get("qty_kembali", body.get("qty"))
                    qty = _require_int(qty, "qty_kembali", 1)
                    lines = [{
                        "catalog_id": int(movement["catalog_id"]),
                        "qty": qty,
                        "refund_method": "Penyesuaian stok",
                        "refund_amount": 0,
                        "value": 0,
                        "info": {},
                        "direction": direction,
                        "stock_restore": True,
                        "stock_movement_type": "masuk" if direction == "masuk" else "penyesuaian",
                    }]
                    header_method = "Penyesuaian stok"
                    header_refund_amount = 0

                cur = d.execute(
                    "insert into correction("
                    "operation_id,reference_type,reference_id,reason,actor,time,"
                    "act_koreksi,refund_method,refund_amount,payload_fingerprint"
                    ") values(?,?,?,?,?,?,?,?,?,?)",
                    (
                        operation_id, reference_type, reference_id, reason, ctx["user"], _now(),
                        act, header_method, header_refund_amount, fingerprint,
                    ),
                )
                correction_id = int(cur.lastrowid)

                for line in lines:
                    catalog_id = int(line["catalog_id"])
                    qty = int(line["qty"])
                    method = line["refund_method"]
                    amount = int(line["refund_amount"])
                    movement_id = None
                    direction = line.get("direction")
                    if line.get("stock_restore"):
                        movement_type = line["stock_movement_type"]
                        cur2 = d.execute(
                            "insert into stock_movement("
                            "branch_id,catalog_id,type,quantity,actor,reference_id,reason"
                            ") values(?,?,?,?,?,?,?)",
                            (
                                APPROVED_BRANCH, catalog_id, movement_type, qty,
                                ctx["user"], str(correction_id),
                                f"Koreksi stok (correction #{correction_id})",
                            ),
                        )
                        movement_id = int(cur2.lastrowid)
                    d.execute(
                        "insert into correction_item("
                        "correction_id,sale_id,catalog_id,qty,refund_method,refund_amount,"
                        "stock_movement_id,direction"
                        ") values(?,?,?,?,?,?,?,?)",
                        (
                            correction_id,
                            reference_id if reference_type == "sale" else None,
                            catalog_id,
                            qty,
                            method,
                            amount,
                            movement_id,
                            direction,
                        ),
                    )

                if reference_type == "sale" and act == "batal":
                    cur3 = d.execute(
                        "update sale set status='batal' where id=? and status='aktif'",
                        (reference_id,),
                    )
                    if cur3.rowcount != 1:
                        raise F5Error(409, "ALREADY_CANCELLED", "Transaksi sudah batal; ulangi dengan data terbaru")

                d.commit()
                return 200, {
                    "ok": True,
                    "duplicate": False,
                    "correction": _load_correction(d, correction_id),
                }
            except F5Error as exc:
                d.rollback()
                return _error(exc)
            except sqlite3.IntegrityError:
                d.rollback()
                return 409, {
                    "ok": False,
                    "error": "Koreksi gagal karena konflik data/idempoten",
                    "code": "IDEMPOTENCY_CONFLICT",
                    "retryable": False,
                }
            except sqlite3.Error:
                d.rollback()
                return 503, {"ok": False, "error": "Gagal menyimpan koreksi", "code": "DB_UNAVAILABLE", "retryable": True}
    except sqlite3.Error:
        return 503, {"ok": False, "error": "Database tidak tersedia", "code": "DB_UNAVAILABLE", "retryable": True}


def list_corrections(
    db_path: str,
    limit: int | str = 500,
    offset: int | str = 0,
    q: str | None = None,
    act: str | None = None,
) -> tuple[int, dict[str, Any]]:
    try:
        try:
            limit_value = int(limit)
            offset_value = int(offset)
        except (TypeError, ValueError):
            raise F5Error(400, "INVALID_PARAMETER", "limit dan offset harus bilangan bulat")
        if limit_value < 1:
            limit_value = 1
        if limit_value > 1000:
            limit_value = 1000
        if offset_value < 0:
            offset_value = 0
        with closing(connect_validated(db_path)) as d:
            return 200, _list_corrections(d, limit_value, offset_value, q, act)
    except F5Error as exc:
        return _error(exc)
    except sqlite3.Error:
        return 503, {"ok": False, "error": "Data koreksi tidak tersedia", "code": "DB_UNAVAILABLE", "retryable": True}


# ---------------------------------------------------------------------------
# Cashier account management (F5-05)
# ---------------------------------------------------------------------------

def list_cashiers(db_path: str) -> tuple[int, dict[str, Any]]:
    try:
        with closing(connect_validated(db_path)) as d:
            rows = d.execute(
                "select c.user,c.role,c.is_active, "
                "case when exists(select 1 from duty d where d.user=c.user and d.closed is null) "
                "then 1 else 0 end as active_shift "
                "from cashier c order by c.user"
            ).fetchall()
            return 200, {
                "ok": True,
                "cashiers": [dict(r) for r in rows],
            }
    except sqlite3.Error:
        return 503, {"ok": False, "error": "Data akun tidak tersedia", "code": "DB_UNAVAILABLE", "retryable": True}


def add_cashier(db_path: str, ctx: dict[str, str], body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    try:
        user = _require_text(body.get("user"), "user", 64)
        password = body.get("password")
        if not isinstance(password, str) or len(password) < 8 or len(password) > 128:
            raise F5Error(422, "INVALID_PASSWORD", "Kata sandi harus 8..128 karakter")
        role = body.get("role")
        if role not in ("owner", "kasir"):
            raise F5Error(422, "INVALID_ROLE", "role harus owner atau kasir")
        with closing(connect_validated(db_path)) as d:
            d.execute("BEGIN IMMEDIATE")
            try:
                exists = d.execute("select 1 from cashier where user=?", (user,)).fetchone()
                if exists is not None:
                    raise F5Error(409, "USER_EXISTS", "Nama akun sudah digunakan")
                salt = secrets.token_bytes(16)
                digest = password_hash(password, salt)
                d.execute(
                    "insert into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
                    (user, salt, digest, role),
                )
                d.commit()
                return 200, {"ok": True, "user": user, "role": role}
            except F5Error as exc:
                d.rollback()
                return _error(exc)
            except sqlite3.Error:
                d.rollback()
                return 503, {"ok": False, "error": "Gagal menambah akun", "code": "DB_UNAVAILABLE", "retryable": True}
    except sqlite3.Error:
        return 503, {"ok": False, "error": "Database tidak tersedia", "code": "DB_UNAVAILABLE", "retryable": True}


def update_cashier(
    db_path: str,
    ctx: dict[str, str],
    body: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    try:
        user = _require_text(body.get("user"), "user", 64)
        is_active = body.get("is_active")
        if isinstance(is_active, bool):
            is_active = 1 if is_active else 0
        if not isinstance(is_active, int) or is_active not in (0, 1):
            raise F5Error(422, "INVALID_INPUT", "is_active harus 0 atau 1")
        with closing(connect_validated(db_path)) as d:
            d.execute("BEGIN IMMEDIATE")
            try:
                row = d.execute(
                    "select user,role,is_active from cashier where user=?",
                    (user,),
                ).fetchone()
                if row is None:
                    raise F5Error(404, "NOT_FOUND", "Akun tidak ditemukan")
                if int(is_active) == 0 and int(row["is_active"]) == 1:
                    if row["role"] == "owner":
                        active_owners = d.execute(
                            "select count(*) from cashier where role='owner' and is_active=1"
                        ).fetchone()[0]
                        if int(active_owners) <= 1:
                            raise F5Error(
                                409, "LAST_OWNER",
                                "Tidak dapat menonaktifkan owner terakhir yang aktif",
                            )
                    active_shift = d.execute(
                        "select 1 from duty where user=? and closed is null limit 1",
                        (user,),
                    ).fetchone()
                    if active_shift is not None:
                        raise F5Error(
                            409, "ACTIVE_SHIFT",
                            "Akun memiliki shift aktif; tutup shift sebelum menonaktifkan",
                        )
                d.execute(
                    "update cashier set is_active=? where user=?",
                    (int(is_active), user),
                )
                d.commit()
                return 200, {"ok": True, "user": user, "is_active": int(is_active)}
            except F5Error as exc:
                d.rollback()
                return _error(exc)
            except sqlite3.Error:
                d.rollback()
                return 503, {"ok": False, "error": "Gagal memperbarui akun", "code": "DB_UNAVAILABLE", "retryable": True}
    except sqlite3.Error:
        return 503, {"ok": False, "error": "Database tidak tersedia", "code": "DB_UNAVAILABLE", "retryable": True}