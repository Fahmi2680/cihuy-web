"""F6: read-only history, financial reports, QRIS reconciliation, QRIS evidence
and verified backup/recovery for the PLAJU web backend.

All calculations are server-side and use historical sale snapshots. Reports
attribute cash refunds/corrections by correction.time (the event date) while
recording the original sale_id; that attribution policy is documented in the
response and docs/API_CONTRACT.md. It is a technical proposal, not a business
approval.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import threading
import unicodedata
import uuid
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Any, Iterable

from . import inventory

APPROVED_BRANCH = "PLAJU"
JAKARTA = timezone(timedelta(hours=7))
UTC = timezone.utc
MAX_LIMIT = 100
DEFAULT_LIMIT = 20
MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_NOTE_LENGTH = 500
PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PHOTO_REF_RE = re.compile(r"^photo/[A-Za-z0-9_-]+\.(?:jpg|png|pdf)$")
PHOTO_MAGIC = {
    "image/jpeg": (b"\xff\xd8\xff", ".jpg"),
    "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
    "application/pdf": (b"%PDF-", ".pdf"),
}
_PHOTO_LOCK = threading.Lock()

ATTRIBUTION_POLICY = (
    "Refund dan koreksi diatribusikan pada correction.time (tanggal kejadian) "
    "dengan original_sale_id sebagai referensi; penjualan pada sale.created. "
    "Ini usulan teknis atribusi aktivitas; belum persetujuan bisnis."
)


class F6Error(Exception):
    def __init__(self, status: int, code: str, message: str, detail: Any | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.detail = detail


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _clean_text(value: Any, *, max_length: int = 500) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise F6Error(400, "INVALID_PARAMETER", "Parameter teks tidak valid")
    value = unicodedata.normalize("NFC", value).strip()
    if len(value) > max_length:
        raise F6Error(400, "INVALID_PARAMETER", f"Parameter terlalu panjang (maks {max_length})")
    return value or None


def _int_param(value: Any, name: str, *, default: int | None = None) -> int:
    if value is None:
        if default is None:
            raise F6Error(400, "INVALID_PARAMETER", f"{name} wajib diisi")
        return default
    if isinstance(value, bool):
        raise F6Error(400, "INVALID_PARAMETER", f"{name} harus angka")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise F6Error(400, "INVALID_PARAMETER", f"{name} harus angka") from exc


def _pagination(body: dict[str, Any]) -> tuple[int, int]:
    limit = _int_param(body.get("limit"), "limit", default=DEFAULT_LIMIT)
    offset = _int_param(body.get("offset"), "offset", default=0)
    if limit < 1:
        limit = DEFAULT_LIMIT
    if limit > MAX_LIMIT:
        limit = MAX_LIMIT
    if offset < 0:
        raise F6Error(400, "INVALID_PARAMETER", "offset tidak boleh negatif")
    return limit, offset


def _bounds(body: dict[str, Any]) -> tuple[datetime, datetime, str, str | None]:
    """Return WIB-local half-open bounds converted to naive UTC strings."""
    date_value = body.get("date")
    period = body.get("period")
    if date_value is not None:
        if not isinstance(date_value, str) or not DATE_RE.fullmatch(date_value):
            raise F6Error(400, "INVALID_PARAMETER", "date harus YYYY-MM-DD")
        start_date = date.fromisoformat(date_value)
        end_date = start_date + timedelta(days=1)
        period_value = date_value[:7]
    elif period is not None:
        if not isinstance(period, str) or not PERIOD_RE.fullmatch(period):
            raise F6Error(400, "INVALID_PARAMETER", "period harus YYYY-MM")
        start_date = date.fromisoformat(period + "-01")
        year, month = start_date.year, start_date.month
        end_date = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
        period_value = period
    else:
        start_date = datetime.now(JAKARTA).date()
        end_date = start_date + timedelta(days=1)
        period_value = start_date.isoformat()[:7]
    start_local = datetime.combine(start_date, time.min, tzinfo=JAKARTA)
    end_local = datetime.combine(end_date, time.min, tzinfo=JAKARTA)
    start_utc = start_local.astimezone(UTC).replace(tzinfo=None)
    end_utc = end_local.astimezone(UTC).replace(tzinfo=None)
    return start_utc, end_utc, period_value, (date_value if date_value is not None else None)


def _sql_bounds(start: datetime, end: datetime) -> tuple[str, str]:
    return (
        start.strftime("%Y-%m-%d %H:%M:%S"),
        end.strftime("%Y-%m-%d %H:%M:%S"),
    )


def _row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def _history_scope(ctx: dict[str, str]) -> list[str]:
    # Kasir only sees shifts/sales belonging to that cashier. The join on duty
    # enforces this for both list and direct detail queries.
    if ctx["role"] == "kasir":
        return ["d.user = ?"]
    return ["1=1"]


def _history_conditions(ctx: dict[str, str], body: dict[str, Any]) -> tuple[list[str], list[Any]]:
    where = _history_scope(ctx)
    params: list[Any] = []
    if ctx["role"] == "kasir":
        params.append(ctx["user"])
    start, end, _period, _date = _bounds(body)
    if "date" in body or "period" in body:
        where.append("julianday(s.created) >= julianday(?)")
        where.append("julianday(s.created) < julianday(?)")
        params.extend(_sql_bounds(start, end))
    if body.get("shift_id") is not None:
        where.append("s.duty_id = ?")
        params.append(_int_param(body.get("shift_id"), "shift_id"))
    operator = _clean_text(body.get("operator"), max_length=128)
    if operator is not None:
        where.append("s.seller = ?")
        params.append(operator)
    method = _clean_text(body.get("payment_method"), max_length=32)
    if method is not None:
        if method not in {"Tunai", "QRIS", "Kombinasi"}:
            raise F6Error(400, "INVALID_PARAMETER", "payment_method tidak valid")
        where.append("s.payment_method = ?")
        params.append(method)
    status = _clean_text(body.get("status"), max_length=32)
    if status is not None:
        if status not in {"aktif", "batal"}:
            raise F6Error(400, "INVALID_PARAMETER", "status harus aktif atau batal")
        where.append("s.status = ?")
        params.append(status)
    return where, params


def history_list(db: sqlite3.Connection, ctx: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    db.row_factory = sqlite3.Row
    limit, offset = _pagination(body)
    where, params = _history_conditions(ctx, body)
    where_sql = " and ".join(where)
    rows = db.execute(
        f"""
        select s.id as sale_id, s.duty_id, s.seller as operator, s.created as created_at,
               s.payment_method, s.cash_amount, s.qr_amount, s.status,
               d.user as duty_user, d.slot as shift_slot,
               (select count(*) from sale_item i where i.sale_id=s.id) as item_count,
               (select coalesce(sum(i.quantity),0) from sale_item i where i.sale_id=s.id) as total_qty,
               coalesce((select sum(i.subtotal) from sale_item i where i.sale_id=s.id),
                        s.cash_amount + s.qr_amount) as sale_total,
               (select coalesce(sum(ci.refund_amount),0)
                from correction_item ci
                join correction c on c.id=ci.correction_id
                where ci.sale_id=s.id and ci.refund_method='Tunai') as refund_total,
               (select count(distinct c.id)
                from correction_item ci
                join correction c on c.id=ci.correction_id
                where ci.sale_id=s.id) as correction_count,
               (select count(*) from qr_payment_evidence e where e.sale_id=s.id) as evidence_count
        from sale s
        join duty d on d.id=s.duty_id
        where {where_sql}
        order by julianday(s.created) desc, s.rowid desc
        limit ? offset ?
        """,
        (*params, limit, offset),
    ).fetchall()
    total = db.execute(
        f"select count(*) from sale s join duty d on d.id=s.duty_id where {where_sql}",
        params,
    ).fetchone()[0]
    items = []
    for row in rows:
        item = dict(row)
        item["total"] = int(item.pop("sale_total"))
        item["net_total"] = int(item["total"]) - int(item["refund_total"])
        items.append(item)
    return {
        "ok": True,
        "items": items,
        "total": int(total),
        "limit": limit,
        "offset": offset,
        "scope": "owner" if ctx["role"] == "owner" else "kasir",
    }


def history_detail(db: sqlite3.Connection, ctx: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    db.row_factory = sqlite3.Row
    sale_key = _clean_text(body.get("sale_key"), max_length=128)
    if not sale_key:
        raise F6Error(400, "INVALID_PARAMETER", "sale_key wajib diisi")
    sale = db.execute(
        """
        select s.*, d.user as duty_user, d.slot as shift_slot, d.opened as opened_at,
               d.closed as closed_at, d.sys_close, d.phys_close
        from sale s join duty d on d.id=s.duty_id
        where s.id=?
        """,
        (sale_key,),
    ).fetchone()
    if sale is None:
        raise F6Error(404, "NOT_FOUND", "Transaksi tidak ditemukan")
    if ctx["role"] == "kasir" and sale["seller"] != ctx["user"]:
        raise F6Error(404, "NOT_FOUND", "Transaksi tidak ditemukan")
    sale_row = dict(sale)
    items = [
        dict(r)
        for r in db.execute(
            """
            select i.catalog_id, i.quantity, i.historical_price, i.subtotal,
                   i.historical_name, c.unit, c.stock_mode
            from sale_item i join catalog c on c.id=i.catalog_id
            where i.sale_id=? order by i.catalog_id
            """,
            (sale_key,),
        )
    ]
    movements = [
        dict(r)
        for r in db.execute(
            """
            select sm.id, sm.catalog_id, c.name, sm.type, sm.quantity, sm.time,
                   sm.actor, sm.reference_id, sm.reason
            from stock_movement sm
            left join catalog c on c.id=sm.catalog_id
            where sm.reference_id=? order by sm.id
            """,
            (sale_key,),
        )
    ]
    correction_rows = [
        dict(r)
        for r in db.execute(
            """
            select c.id, c.reference_type, c.reference_id, c.reason, c.actor,
                   c.time, c.refund_method, c.refund_amount, ci.id as item_id,
                   ci.sale_id, ci.catalog_id, cat.name as catalog_name,
                   ci.qty, ci.refund_method as item_refund_method,
                   ci.refund_amount as item_refund_amount,
                   ci.stock_movement_id, ci.direction
            from correction c
            join correction_item ci on ci.correction_id=c.id
            left join catalog cat on cat.id=ci.catalog_id
            where ci.sale_id=? order by c.id, ci.id
            """,
            (sale_key,),
        )
    ]
    corrections: list[dict[str, Any]] = []
    by_correction: dict[int, dict[str, Any]] = {}
    for row in correction_rows:
        corr_id = int(row["id"])
        correction = by_correction.get(corr_id)
        if correction is None:
            correction = {
                "correction_id": corr_id,
                "reference_type": row["reference_type"],
                "reference_id": row["reference_id"],
                "reason": row["reason"],
                "actor": row["actor"],
                "time": row["time"],
                "refund_method": row["refund_method"],
                "refund_amount": row["refund_amount"],
                "items": [],
            }
            by_correction[corr_id] = correction
            corrections.append(correction)
        correction["items"].append(
            {
                "item_id": row["item_id"],
                "sale_id": row["sale_id"],
                "catalog_id": row["catalog_id"],
                "catalog_name": row["catalog_name"],
                "qty": row["qty"],
                "refund_method": row["item_refund_method"],
                "refund_amount": row["item_refund_amount"],
                "stock_movement_id": row["stock_movement_id"],
                "direction": row["direction"],
            }
        )
    evidence = db.execute(
        """
        select sale_id, photo_ref, original_name, content_type, size_bytes,
               sha256, uploaded_by, uploaded_at, review_status, reviewed_by, reviewed_at
        from qr_payment_evidence where sale_id=?
        """,
        (sale_key,),
    ).fetchone()
    refund_total = sum(
        int(c["refund_amount"]) for c in corrections if c["refund_method"] == "Tunai"
    )
    gross = sum(int(item["subtotal"] or 0) for item in items)
    return {
        "ok": True,
        "sale": sale_row,
        "items": items,
        "stock_movements": movements,
        "corrections": corrections,
        "evidence": dict(evidence) if evidence is not None else None,
        "totals": {
            "gross": gross,
            "refund_total": refund_total,
            "net": gross - refund_total,
            "correction_count": len(corrections),
        },
    }


def shift_history(db: sqlite3.Connection, ctx: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    db.row_factory = sqlite3.Row
    limit, offset = _pagination(body)
    where = _history_scope(ctx)
    params: list[Any] = []
    if ctx["role"] == "kasir":
        params.append(ctx["user"])
    start, end, _period, _date = _bounds(body)
    if "date" in body or "period" in body:
        where.append("julianday(d.opened) >= julianday(?)")
        where.append("julianday(d.opened) < julianday(?)")
        params.extend(_sql_bounds(start, end))
    if body.get("shift_id") is not None:
        where.append("d.id = ?")
        params.append(_int_param(body.get("shift_id"), "shift_id"))
    operator = _clean_text(body.get("operator"), max_length=128)
    if operator is not None:
        where.append("d.user = ?")
        params.append(operator)
    slot = _clean_text(body.get("slot"), max_length=64)
    if slot is not None:
        where.append("d.slot = ?")
        params.append(slot)
    status = _clean_text(body.get("status"), max_length=16)
    if status is not None:
        if status not in {"open", "closed"}:
            raise F6Error(400, "INVALID_PARAMETER", "status harus open atau closed")
        if status == "open":
            where.append("(d.closed is null or trim(d.closed)='')")
        else:
            where.append("d.closed is not null and trim(d.closed)<>''")
    where_sql = " and ".join(where)
    rows = db.execute(
        f"""
        select d.id, d.user, d.slot, d.opened as opened_at, d.closed as closed_at,
               d.sys_close, d.phys_close, d.sys_open, d.phys_open, d.float_cash,
               (select count(*) from sale s where s.duty_id=d.id) as sale_count,
               (select coalesce(sum(coalesce((select sum(i.subtotal) from sale_item i where i.sale_id=s.id),
                                            s.cash_amount+s.qr_amount) - s.qr_amount),0)
                from sale s where s.duty_id=d.id) as cash_sales,
               (select coalesce(sum(s.qr_amount),0) from sale s where s.duty_id=d.id) as qr_sales,
               (select coalesce(sum(ci.refund_amount),0)
                from sale s
                join correction_item ci on ci.sale_id=s.id
                join correction c on c.id=ci.correction_id
                where s.duty_id=d.id and ci.refund_method='Tunai') as refund_total,
               (select coalesce(sum(coalesce((select sum(i.subtotal) from sale_item i where i.sale_id=s.id),
                                            s.cash_amount+s.qr_amount)),0)
                from sale s where s.duty_id=d.id) as gross_sales
        from duty d
        where {where_sql}
        order by julianday(d.opened) desc, d.id desc
        limit ? offset ?
        """,
        (*params, limit, offset),
    ).fetchall()
    total = db.execute(
        f"select count(*) from duty d where {where_sql}",
        params,
    ).fetchone()[0]
    items = []
    for row in rows:
        item = dict(row)
        item["is_open"] = item["closed_at"] is None or not str(item["closed_at"]).strip()
        item["net_sales"] = int(item["gross_sales"]) - int(item["refund_total"])
        items.append(item)
    return {
        "ok": True,
        "items": items,
        "total": int(total),
        "limit": limit,
        "offset": offset,
    }


def _report_catalog_stock(db: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = db.execute(
        """
        select id, name, unit, stock_mode, is_internal, is_active
        from catalog where branch_id=? order by id
        """,
        (APPROVED_BRANCH,),
    ).fetchall()
    stock = []
    for row in rows:
        snap = inventory.independent_snapshot(db, int(row["id"]))
        stock.append(
            {
                "catalog_id": int(row["id"]),
                "name": row["name"],
                "unit": row["unit"],
                "stock_mode": row["stock_mode"],
                "is_internal": bool(row["is_internal"]),
                "is_active": bool(row["is_active"]),
                "book_stock": int(snap["book_stock"]),
                "pending_delta": int(snap["pending_delta"]),
                "projected_physical": int(snap["projected_physical"]),
                "safe_available": int(snap["safe_available"]),
                "case_status": snap["case_status"],
                "case_version": snap["case_version"],
            }
        )
    return stock


def _wib_datetime(value: Any) -> datetime | None:
    """Parse a sale/correction timestamp as Asia/Jakarta (UTC+7)."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        parsed = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
            try:
                parsed = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        if parsed is None:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(JAKARTA)


def _report_charts(
    *,
    rows: list[sqlite3.Row],
    refunds: list[dict[str, Any]],
    items: list[dict[str, Any]],
    start: datetime,
    end: datetime,
    date_value: str | None,
    period_value: str,
    has_date: bool,
    has_period: bool,
    gross: int,
    tunai: int,
    qr: int,
    net_sales: int,
) -> dict[str, Any]:
    """Build additive chart data from the same authoritative report rows."""
    granularity = "day" if (has_period and not has_date) else "hour"
    buckets: list[dict[str, Any]] = []
    if granularity == "hour":
        local_date = (
            date.fromisoformat(date_value)
            if date_value
            else start.replace(tzinfo=UTC).astimezone(JAKARTA).date()
        )
        for hour in range(24):
            buckets.append(
                {
                    "key": f"{local_date.isoformat()}T{hour:02d}",
                    "label": f"{hour:02d}:00",
                    "gross": 0,
                    "refund": 0,
                    "net": 0,
                    "tunai": 0,
                    "qr": 0,
                    "transactions": 0,
                }
            )
    else:
        current = start.replace(tzinfo=UTC).astimezone(JAKARTA).date()
        end_local = end.replace(tzinfo=UTC).astimezone(JAKARTA).date()
        while current < end_local:
            buckets.append(
                {
                    "key": current.isoformat(),
                    "label": f"{current.day:02d}/{current.month:02d}",
                    "gross": 0,
                    "refund": 0,
                    "net": 0,
                    "tunai": 0,
                    "qr": 0,
                    "transactions": 0,
                }
            )
            current += timedelta(days=1)
    by_key = {bucket["key"]: bucket for bucket in buckets}

    def bucket_key(value: Any) -> str | None:
        parsed = _wib_datetime(value)
        if parsed is None:
            return None
        if granularity == "hour":
            return f"{parsed.date().isoformat()}T{parsed.hour:02d}"
        return parsed.date().isoformat()

    for row in rows:
        key = bucket_key(row["created"])
        bucket = by_key.get(key) if key else None
        if bucket is None:
            continue
        total = int(row["sale_total"])
        qr_value = int(row["qr_amount"])
        bucket["gross"] += total
        bucket["tunai"] += total - qr_value
        bucket["qr"] += qr_value
        bucket["transactions"] += 1
    for refund in refunds:
        key = bucket_key(refund.get("occurred_at"))
        bucket = by_key.get(key) if key else None
        if bucket is not None:
            bucket["refund"] += int(refund.get("refund_amount") or 0)
    for bucket in buckets:
        bucket["net"] = bucket["gross"] - bucket["refund"]

    top_products = [
        {
            "catalog_id": int(item["catalog_id"]),
            "name": item["historical_name"],
            "quantity": int(item["quantity"]),
            "subtotal": int(item["subtotal"]),
        }
        for item in items[:10]
    ]
    return {
        "timezone": "Asia/Jakarta",
        "granularity": granularity,
        "timeline": buckets,
        "payment_composition": {"tunai": int(tunai), "qr": int(qr), "total": int(gross)},
        "gross_vs_net": {"gross": int(gross), "net": int(net_sales)},
        "top_products": top_products,
        "top_products_basis": "gross_quantity_before_returns",
    }


def financial_report(db: sqlite3.Connection, ctx: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    db.row_factory = sqlite3.Row
    if ctx["role"] != "owner":
        raise PermissionError("Akses ditolak; hanya owner yang berwenang")
    branch_id = _clean_text(body.get("branch_id"), max_length=32)
    if branch_id is not None and branch_id != APPROVED_BRANCH:
        raise F6Error(403, "FORBIDDEN_BRANCH", "Hanya cabang PLAJU")
    start, end, period_value, date_value = _bounds(body)
    start_sql, end_sql = _sql_bounds(start, end)
    where = ["julianday(s.created) >= julianday(?)", "julianday(s.created) < julianday(?)"]
    params: list[Any] = [start_sql, end_sql]
    shift_filter: int | None = None
    if body.get("shift_id") is not None:
        shift_filter = _int_param(body.get("shift_id"), "shift_id")
        where.append("s.duty_id = ?")
        params.append(shift_filter)
    rows = db.execute(
        f"""
        select s.id, s.created, s.cash_amount, s.qr_amount, s.status,
               coalesce((select sum(i.subtotal) from sale_item i where i.sale_id=s.id),
                        s.cash_amount + s.qr_amount) as sale_total
        from sale s where {' and '.join(where)}
        """,
        params,
    ).fetchall()
    gross = sum(int(r["sale_total"]) for r in rows)
    cash_sales = sum(int(r["sale_total"]) - int(r["qr_amount"]) for r in rows)
    qr_sales = sum(int(r["qr_amount"]) for r in rows)
    transaction_count = len(rows)

    refund_where = [
        "ci.refund_method='Tunai' and ci.refund_amount>0",
        "julianday(c.time) >= julianday(?) and julianday(c.time) < julianday(?)",
    ]
    refund_params: list[Any] = [start_sql, end_sql]
    if shift_filter is not None:
        refund_where.append("ci.sale_id in (select fs.id from sale fs where fs.duty_id = ?)")
        refund_params.append(shift_filter)
    refund_rows = db.execute(
        f"""
        select c.id as correction_id, c.time as occurred_at, c.reference_type,
               c.reference_id, ci.sale_id, ci.catalog_id, cat.name as catalog_name,
               ci.qty, ci.refund_amount, ci.refund_method,
               c.reason, c.actor
        from correction c
        join correction_item ci on ci.correction_id=c.id
        left join catalog cat on cat.id=ci.catalog_id
        where {' and '.join(refund_where)}
        order by c.time, c.id, ci.id
        """,
        refund_params,
    ).fetchall()
    refunds = [dict(r) for r in refund_rows]
    refund_total = sum(int(r["refund_amount"]) for r in refunds)

    adjustment_where = [
        "ci.refund_method='Penyesuaian stok'",
        "julianday(c.time) >= julianday(?) and julianday(c.time) < julianday(?)",
    ]
    adjustment_params: list[Any] = [start_sql, end_sql]
    if shift_filter is not None:
        adjustment_where.append("ci.sale_id in (select fs.id from sale fs where fs.duty_id = ?)")
        adjustment_params.append(shift_filter)
    adjustment_rows = db.execute(
        f"""
        select c.id as correction_id, c.time as occurred_at, c.reference_type,
               c.reference_id, ci.catalog_id, cat.name as catalog_name,
               ci.qty, ci.refund_method, c.reason, c.actor
        from correction c
        join correction_item ci on ci.correction_id=c.id
        left join catalog cat on cat.id=ci.catalog_id
        where {' and '.join(adjustment_where)}
        order by c.time, c.id, ci.id
        """,
        adjustment_params,
    ).fetchall()
    stock_adjustments = [dict(r) for r in adjustment_rows]

    item_rows = db.execute(
        f"""
        select i.catalog_id, i.historical_name, sum(i.quantity) as quantity,
               sum(i.subtotal) as subtotal
        from sale_item i
        join sale s on s.id=i.sale_id
        where {' and '.join(where)}
        group by i.catalog_id, i.historical_name
        order by subtotal desc, i.catalog_id
        """,
        params,
    ).fetchall()
    items = [dict(r) for r in item_rows]
    item_quantity = sum(int(r["quantity"]) for r in items)
    stock = _report_catalog_stock(db)
    pending_count = sum(1 for row in stock if int(row["pending_delta"]) != 0)
    stock_adjustment_units = sum(int(r["qty"]) for r in stock_adjustments)
    net_sales = gross - refund_total
    period_out = period_value if date_value is None else date_value[:7]
    charts = _report_charts(
        rows=rows,
        refunds=refunds,
        items=items,
        start=start,
        end=end,
        date_value=date_value,
        period_value=period_out,
        has_date="date" in body,
        has_period="period" in body,
        gross=gross,
        tunai=cash_sales,
        qr=qr_sales,
        net_sales=net_sales,
    )
    return {
        "ok": True,
        "report": {
            "branch_id": APPROVED_BRANCH,
            "date": date_value,
            "period": period_out,
            "shift_id": shift_filter,
            "gross_sales": gross,
            "tunai": cash_sales,
            "qr": qr_sales,
            "refund_total": refund_total,
            "net_sales": net_sales,
            "total": gross,
            "transaction_count": transaction_count,
            "item_count": item_quantity,
            "correction_count": len({int(r["correction_id"]) for r in refunds + stock_adjustments}),
            "stock_adjustment_units": stock_adjustment_units,
            "pending_discrepancy_count": pending_count,
            "items": items,
            "stock": stock,
            "refunds": refunds,
            "stock_adjustments": stock_adjustments,
            "charts": charts,
            "attribution_policy": ATTRIBUTION_POLICY,
            "generated_at": _now(),
        },
    }


def qr_reconciliation(
    db: sqlite3.Connection,
    ctx: dict[str, str],
    action: str,
    body: dict[str, Any],
) -> dict[str, Any]:
    db.row_factory = sqlite3.Row
    if ctx["role"] != "owner":
        raise PermissionError("Akses ditolak; hanya owner yang berwenang")
    action = _clean_text(action, max_length=32) or "list"
    if action == "list":
        limit, offset = _pagination(body)
        rows = db.execute(
            """
            select * from qr_reconciliation
            order by period desc, id desc limit ? offset ?
            """,
            (limit, offset),
        ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["review_status"] = (
                "sesuai" if int(item["difference"]) == 0 else "perlu_peninjauan"
            )
            items.append(item)
        return {"ok": True, "items": items, "total": len(items), "limit": limit, "offset": offset}
    if action == "events":
        limit, offset = _pagination(body)
        if body.get("period") is not None:
            period = _clean_text(body.get("period"), max_length=7)
            if period is None or not PERIOD_RE.fullmatch(period):
                raise F6Error(400, "INVALID_PARAMETER", "period harus YYYY-MM")
            where = "r.period = ?"
            params: list[Any] = [period]
        elif body.get("reconciliation_id") is not None:
            where = "e.reconciliation_id = ?"
            params = [_int_param(body.get("reconciliation_id"), "reconciliation_id")]
        else:
            where = "1=1"
            params = []
        rows = db.execute(
            f"""
            select e.*, r.period from qr_reconciliation_event e
            join qr_reconciliation r on r.id=e.reconciliation_id
            where {where}
            order by e.event_at desc, e.id desc limit ? offset ?
            """,
            (*params, limit, offset),
        ).fetchall()
        return {
            "ok": True,
            "items": [dict(r) for r in rows],
            "total": len(rows),
            "limit": limit,
            "offset": offset,
        }
    if action != "add":
        raise F6Error(400, "INVALID_PARAMETER", "action harus list, events, atau add")
    period = _clean_text(body.get("period"), max_length=7)
    if period is None or not PERIOD_RE.fullmatch(period):
        raise F6Error(400, "INVALID_PARAMETER", "period harus YYYY-MM")
    merchant = _int_param(body.get("merchant_qr_total"), "merchant_qr_total")
    if merchant < 0:
        raise F6Error(400, "INVALID_PARAMETER", "merchant_qr_total tidak boleh negatif")
    note = _clean_text(body.get("note"), max_length=MAX_NOTE_LENGTH)
    start, end, _period_value, _date = _bounds({"period": period})
    start_sql, end_sql = _sql_bounds(start, end)
    pos_row = db.execute(
        """
        select coalesce(sum(qr_amount),0), count(*)
        from sale
        where julianday(created) >= julianday(?) and julianday(created) < julianday(?)
        """,
        (start_sql, end_sql),
    ).fetchone()
    pos_total = int(pos_row[0])
    difference = pos_total - merchant
    now = _now()
    # Caller owns the transaction; this function only computes and returns.
    return {
        "ok": True,
        "period": period,
        "pos_qr_total": pos_total,
        "merchant_qr_total": merchant,
        "difference": difference,
        "review_status": "sesuai" if difference == 0 else "perlu_peninjauan",
        "sale_count": int(pos_row[1]),
        "note": note,
        "computed_at": now,
    }


def qr_reconciliation_save(
    db: sqlite3.Connection,
    ctx: dict[str, str],
    body: dict[str, Any],
) -> dict[str, Any]:
    """Atomic add/update for a QRIS reconciliation period."""
    db.row_factory = sqlite3.Row
    if ctx["role"] != "owner":
        raise PermissionError("Akses ditolak; hanya owner yang berwenang")
    period = _clean_text(body.get("period"), max_length=7)
    if period is None or not PERIOD_RE.fullmatch(period):
        raise F6Error(400, "INVALID_PARAMETER", "period harus YYYY-MM")
    merchant = _int_param(body.get("merchant_qr_total"), "merchant_qr_total")
    if merchant < 0:
        raise F6Error(400, "INVALID_PARAMETER", "merchant_qr_total tidak boleh negatif")
    note = _clean_text(body.get("note"), max_length=MAX_NOTE_LENGTH)
    start, end, _period_value, _date = _bounds({"period": period})
    start_sql, end_sql = _sql_bounds(start, end)
    pos_row = db.execute(
        """
        select coalesce(sum(qr_amount),0), count(*)
        from sale
        where julianday(created) >= julianday(?) and julianday(created) < julianday(?)
        """,
        (start_sql, end_sql),
    ).fetchone()
    pos_total = int(pos_row[0])
    difference = pos_total - merchant
    now = _now()
    existing = db.execute(
        "select id from qr_reconciliation where branch_id=? and period=?",
        (APPROVED_BRANCH, period),
    ).fetchone()
    if existing is None:
        cur = db.execute(
            """
            insert into qr_reconciliation(
                branch_id,period,pos_qr_total,merchant_qr_total,difference,note,
                created_by,created_at,updated_by,updated_at
            ) values(?,?,?,?,?,?,?,?,?,?)
            """,
            (
                APPROVED_BRANCH,
                period,
                pos_total,
                merchant,
                difference,
                note,
                ctx["user"],
                now,
                ctx["user"],
                now,
            ),
        )
        reconciliation_id = int(cur.lastrowid)
        action = "add"
    else:
        reconciliation_id = int(existing[0])
        cur = db.execute(
            """
            update qr_reconciliation
            set pos_qr_total=?, merchant_qr_total=?, difference=?, note=?,
                updated_by=?, updated_at=?
            where id=?
            """,
            (pos_total, merchant, difference, note, ctx["user"], now, reconciliation_id),
        )
        if cur.rowcount == 0:
            raise F6Error(409, "CONFLICT", "Rekonsiliasi berubah; muat ulang")
        action = "update"
    db.execute(
        """
        insert into qr_reconciliation_event(
            reconciliation_id,action,actor,event_at,pos_qr_total,merchant_qr_total,
            difference,note
        ) values(?,?,?,?,?,?,?,?)
        """,
        (
            reconciliation_id,
            action,
            ctx["user"],
            now,
            pos_total,
            merchant,
            difference,
            note,
        ),
    )
    return {
        "ok": True,
        "reconciliation_id": reconciliation_id,
        "period": period,
        "pos_qr_total": pos_total,
        "merchant_qr_total": merchant,
        "difference": difference,
        "review_status": "sesuai" if difference == 0 else "perlu_peninjauan",
        "sale_count": int(pos_row[1]),
        "note": note,
        "action": action,
        "updated_at": now,
    }


def _safe_original_name(filename: str) -> str:
    name = filename.replace("\\", "/").split("/")[-1]
    name = unicodedata.normalize("NFC", name).strip()
    if name in {"", ".", ".."}:
        name = "bukti-qris.jpg"
    return name[:255]


def _parse_multipart(handler: Any, max_bytes: int) -> tuple[dict[str, str], str | None, bytes | None, str | None]:
    ctype = handler.headers.get("Content-Type", "")
    if not ctype.lower().startswith("multipart/form-data"):
        raise F6Error(400, "INVALID_CONTENT_TYPE", "Harus multipart/form-data")
    try:
        length = int(handler.headers.get("Content-Length", "0"))
    except ValueError as exc:
        raise F6Error(400, "INVALID_PARAMETER", "Content-Length tidak valid") from exc
    if length <= 0:
        raise F6Error(400, "INVALID_PARAMETER", "Body kosong")
    if length > max_bytes + 65536:
        raise F6Error(413, "PAYLOAD_TOO_LARGE", "Ukuran request melebihi batas")
    body = handler.rfile.read(length)
    if len(body) != length:
        raise F6Error(400, "INVALID_PARAMETER", "Body tidak lengkap")
    raw = (
        b"Content-Type: "
        + ctype.encode("latin-1")
        + b"\r\nMIME-Version: 1.0\r\n\r\n"

        + body
    )
    message = BytesParser(policy=policy.default).parsebytes(raw)
    if not message.is_multipart():
        raise F6Error(400, "INVALID_CONTENT_TYPE", "Format multipart tidak valid")
    fields: dict[str, str] = {}
    filename: str | None = None
    data: bytes | None = None
    file_content_type: str | None = None
    for part in message.iter_parts():
        raw_name = part.get_param("name", header="content-disposition")
        if not isinstance(raw_name, str):
            continue
        name: str = raw_name
        part_filename = part.get_filename()
        if part_filename is not None:
            filename = part_filename
            payload = part.get_payload(decode=True)
            data = bytes(payload) if isinstance(payload, (bytes, bytearray)) else None
            if data is None:
                raise F6Error(400, "INVALID_PARAMETER", "Isi file tidak valid")
            file_content_type = part.get_content_type()
        else:
            payload = part.get_payload(decode=True)
            if not isinstance(payload, (bytes, bytearray)):
                raise F6Error(400, "INVALID_PARAMETER", "Field teks tidak valid")
            try:
                fields[name] = bytes(payload).decode("utf-8")
            except UnicodeDecodeError as exc:
                raise F6Error(400, "INVALID_PARAMETER", "Field teks tidak valid") from exc
    if filename is None or data is None:
        raise F6Error(400, "INVALID_PARAMETER", "File bukti wajib diunggah")
    return fields, filename, data, file_content_type


def _validate_photo(data: bytes, content_type: str | None) -> tuple[str, str]:
    if len(data) <= 0 or len(data) > MAX_PHOTO_BYTES:
        raise F6Error(413, "FILE_TOO_LARGE", "Ukuran file maksimum 5 MB")
    spec = PHOTO_MAGIC.get(content_type or "")
    if spec is None:
        raise F6Error(415, "UNSUPPORTED_FILE_TYPE", "Jenis file harus JPEG, PNG, atau PDF")
    magic, extension = spec
    if not data.startswith(magic):
        raise F6Error(415, "UNSUPPORTED_FILE_TYPE", "Isi file tidak sesuai tipe yang dilaporkan")
    if content_type == "image/jpeg" and not data.rstrip(b"\x00\r\n ").endswith(b"\xff\xd9"):

        raise F6Error(415, "UNSUPPORTED_FILE_TYPE", "File bukan JPEG yang valid")
    return content_type or "", extension


def photo_upload(db_path: str, ctx: dict[str, str], handler: Any) -> dict[str, Any]:
    """Validate and store a QRIS/kombinasi payment photo, linked to a sale."""
    if ctx["role"] not in {"owner", "kasir"}:
        raise PermissionError("Akses ditolak")
    with _PHOTO_LOCK:
        return _photo_upload_locked(db_path, ctx, handler)


def _photo_upload_locked(db_path: str, ctx: dict[str, str], handler: Any) -> dict[str, Any]:
    """Serialize photo writes so backup cannot observe a partial upload."""
    fields, filename, data, part_content_type = _parse_multipart(handler, MAX_PHOTO_BYTES + 65536)
    if data is None:
        raise F6Error(400, "INVALID_PARAMETER", "Isi file tidak valid")
    sale_key = _clean_text(fields.get("sale_key"), max_length=128)
    if not sale_key:
        raise F6Error(400, "INVALID_PARAMETER", "sale_key wajib diisi")
    original_name = _safe_original_name(filename or "bukti-qris.jpg")
    content_type = _clean_text(fields.get("content_type"), max_length=100) or part_content_type or "image/jpeg"
    content_type, extension = _validate_photo(data, content_type)
    sha256 = hashlib.sha256(data).hexdigest()
    with closing(sqlite3.connect(db_path)) as db:
        db.row_factory = sqlite3.Row
        sale = db.execute(
            "select id,seller,payment_method,qr_amount from sale where id=?",
            (sale_key,),
        ).fetchone()
        if sale is None:
            raise F6Error(404, "NOT_FOUND", "Transaksi tidak ditemukan")
        if ctx["role"] == "kasir" and sale["seller"] != ctx["user"]:
            raise F6Error(404, "NOT_FOUND", "Transaksi tidak ditemukan")
        if sale["payment_method"] not in {"QRIS", "Kombinasi"} or int(sale["qr_amount"] or 0) <= 0:
            raise F6Error(422, "NOT_QRIS_EVIDENCE", "Bukti hanya untuk transaksi QRIS/kombinasi")
        existing = db.execute(
            "select sale_id from qr_payment_evidence where sale_id=?",
            (sale_key,),
        ).fetchone()
        if existing is not None:
            raise F6Error(409, "EVIDENCE_EXISTS", "Bukti untuk transaksi ini sudah ada")
        photo_ref = f"photo/{uuid.uuid4().hex}{extension}"
        photos_dir = Path(db_path).parent / "photos"
        photos_dir.mkdir(parents=True, exist_ok=True)
        target = photos_dir / photo_ref.split("/", 1)[1]
        try:
            target.write_bytes(data)
            now = _now()
            db.execute("begin immediate")
            db.execute(
                """
                insert into qr_payment_evidence(
                    sale_id,photo_ref,original_name,content_type,size_bytes,sha256,
                    uploaded_by,uploaded_at,review_status
                ) values(?,?,?,?,?,?,?,?,'menunggu')
                """,
                (
                    sale_key,
                    photo_ref,
                    original_name,
                    content_type,
                    len(data),
                    sha256,
                    ctx["user"],
                    now,
                ),
            )
            cur = db.execute(
                "update sale set qr_photo_ref=? where id=? and (qr_photo_ref is null or qr_photo_ref='')",
                (photo_ref, sale_key),
            )
            if cur.rowcount != 1:
                raise F6Error(409, "PHOTO_ALREADY_SET", "sale.qr_photo_ref sudah terisi")
            db.commit()
        except Exception:
            db.rollback()
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
            raise
    return {
        "ok": True,
        "sale_id": sale_key,
        "photo_ref": photo_ref,
        "original_name": original_name,
        "content_type": content_type,
        "size_bytes": len(data),
        "sha256": sha256,
        "uploaded_by": ctx["user"],
        "uploaded_at": _now(),
        "review_status": "menunggu",
        "download_url": f"/api/photo/{photo_ref}",
    }


def photo_download(db_path: str, ctx: dict[str, str], photo_ref: str) -> tuple[str, bytes, dict[str, str]]:
    if not PHOTO_REF_RE.fullmatch(photo_ref):
        raise F6Error(404, "NOT_FOUND", "Bukti tidak ditemukan")
    with closing(sqlite3.connect(db_path)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            """
            select e.sale_id,e.photo_ref,e.original_name,e.content_type,e.size_bytes,
                   s.seller
            from qr_payment_evidence e join sale s on s.id=e.sale_id
            where e.photo_ref=?
            """,
            (photo_ref,),
        ).fetchone()
        if row is None:
            raise F6Error(404, "NOT_FOUND", "Bukti tidak ditemukan")
        if ctx["role"] == "kasir" and row["seller"] != ctx["user"]:
            raise F6Error(404, "NOT_FOUND", "Bukti tidak ditemukan")
        photos_dir = (Path(db_path).parent / "photos").resolve()
        target = (photos_dir / photo_ref.split("/", 1)[1]).resolve()
        if target.parent != photos_dir or not target.is_file():
            raise F6Error(404, "NOT_FOUND", "Bukti tidak ditemukan")
        data = target.read_bytes()
        content_type = row["content_type"]
    headers = {
        "Content-Type": content_type,
        "Content-Length": str(len(data)),
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    }
    return content_type, data, headers


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_sqlite(path: Path) -> dict[str, Any]:
    with closing(sqlite3.connect(path)) as db:
        integrity = db.execute("pragma integrity_check").fetchone()[0]
        foreign_keys = db.execute("pragma foreign_key_check").fetchall()
        version = db.execute("pragma user_version").fetchone()[0]
        counts = {
            "sale": int(db.execute("select count(*) from sale").fetchone()[0]),
            "correction": int(db.execute("select count(*) from correction").fetchone()[0]),
            "stock_discrepancy": int(db.execute("select count(*) from stock_discrepancy").fetchone()[0]),
            "qr_reconciliation": int(db.execute("select count(*) from qr_reconciliation").fetchone()[0]),
            "qr_payment_evidence": int(db.execute("select count(*) from qr_payment_evidence").fetchone()[0]),
        }
    return {
        "path": str(path),
        "size_bytes": path.stat().st_size,
        "sha256": _sha256_file(path),
        "integrity_check": integrity,
        "foreign_key_check": "ok" if not foreign_keys else f"{len(foreign_keys)} violations",
        "schema_version": int(version),
        "counts": counts,
    }


def _verify_backup_photos(backup_path: Path, photos_dir: Path) -> int:
    """Verify every evidence row has a complete, matching photo file."""
    photos_dir = photos_dir.resolve()
    with closing(sqlite3.connect(backup_path)) as db:
        rows = db.execute(
            "select photo_ref,size_bytes,sha256 from qr_payment_evidence"
        ).fetchall()
    for photo_ref, size_bytes, sha256 in rows:
        filename = photo_ref.split("/", 1)[1]
        path = (photos_dir / filename).resolve()
        if path.parent != photos_dir or not path.is_file():
            raise F6Error(500, "BACKUP_PHOTO_MISSING", "Backup tidak memuat bukti QRIS")
        data = path.read_bytes()
        if len(data) != int(size_bytes) or hashlib.sha256(data).hexdigest() != sha256:
            raise F6Error(500, "BACKUP_PHOTO_MISMATCH", "Isi bukti QRIS tidak sesuai manifest")
    return len(rows)


def _verify_backup_product_photos(
    backup_path: Path,
    product_photos_dir: Path,
    expected_sha256: dict[str, str] | None = None,
) -> tuple[int, dict[str, str]]:
    """Verify catalog.photo_ref files and return ref -> sha256 for the manifest."""
    product_photos_dir = product_photos_dir.resolve()
    with closing(sqlite3.connect(backup_path)) as db:
        rows = db.execute(
            "select photo_ref from catalog "
            "where photo_ref is not null and trim(photo_ref) <> '' "
            "and photo_ref like 'product_photos/%'"
        ).fetchall()
    sha_map: dict[str, str] = {}
    for (photo_ref,) in rows:
        filename = photo_ref.split("/", 1)[1]
        path = (product_photos_dir / filename).resolve()
        if path.parent != product_photos_dir or not path.is_file():
            raise F6Error(500, "BACKUP_PHOTO_MISSING", "Backup tidak memuat foto produk")
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if expected_sha256 and photo_ref in expected_sha256:
            if expected_sha256[photo_ref] != digest:
                raise F6Error(
                    500,
                    "BACKUP_PHOTO_MISMATCH",
                    "Isi foto produk tidak sesuai manifest",
                )
        sha_map[photo_ref] = digest
    return len(rows), sha_map


def backup_database(
    db_path: str,
    backup_dir: str,
    actor: str,
) -> dict[str, Any]:
    """Create a consistent SQLite backup via the backup API, verify it, and
    include QRIS photo files. The operational database is never modified.
    """
    with _PHOTO_LOCK:
        return _backup_database_locked(db_path, backup_dir, actor)


def _backup_database_locked(
    db_path: str,
    backup_dir: str,
    actor: str,
) -> dict[str, Any]:
    source = Path(db_path).resolve()
    directory = Path(backup_dir).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    target = directory / f"cihuy-{stamp}.sqlite"
    suffix = 1
    while target.exists():
        target = directory / f"cihuy-{stamp}-{suffix}.sqlite"
        suffix += 1
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=30)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()
    verified = _verify_sqlite(target)
    if verified["integrity_check"] != "ok" or verified["foreign_key_check"] != "ok":
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise F6Error(500, "BACKUP_VERIFICATION_FAILED", "Backup gagal verifikasi integritas")
    photos_source = source.parent / "photos"
    photos_copied = 0
    try:
        if photos_source.is_dir():
            photos_backup = directory / "photos"
            photos_backup.mkdir(parents=True, exist_ok=True)
            for photo in photos_source.rglob("*"):
                if photo.is_file():
                    relative = photo.relative_to(photos_source)
                    destination = photos_backup / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(photo, destination)
                    photos_copied += 1
        photos_verified = _verify_backup_photos(target, (directory / "photos").resolve())
        product_source = source.parent / "product_photos"
        product_copied = 0
        product_sha256: dict[str, str] = {}
        if product_source.is_dir():
            product_backup = directory / "product_photos"
            product_backup.mkdir(parents=True, exist_ok=True)
            for photo in product_source.rglob("*"):
                if photo.is_file() and not photo.is_symlink():
                    relative = photo.relative_to(product_source)
                    destination = product_backup / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(photo, destination)
                    product_copied += 1
        product_verified, product_sha256 = _verify_backup_product_photos(
            target, (directory / "product_photos").resolve()
        )
    except Exception:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    manifest = {
        "backup_id": target.stem,
        "created_at": _now(),
        "created_by": actor,
        "source_database": str(source),
        "backup_path": str(target),
        "photos_path": str(directory / "photos"),
        "photos_copied": photos_copied,
        "photos_verified": photos_verified,
        "product_photos_path": str(directory / "product_photos"),
        "product_photos_copied": product_copied,
        "product_photos_verified": product_verified,
        "product_photos_sha256": product_sha256,
        "schema_version": verified["schema_version"],
        "integrity_check": verified["integrity_check"],
        "foreign_key_check": verified["foreign_key_check"],
        "counts": verified["counts"],
        "sha256": verified["sha256"],
        "size_bytes": verified["size_bytes"],
    }
    manifest_path = directory / f"{target.stem}.manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    manifest["manifest_path"] = str(manifest_path)
    manifest["photos_copied"] = photos_copied
    manifest["photos_verified"] = photos_verified
    manifest["product_photos_copied"] = product_copied
    manifest["product_photos_verified"] = product_verified
    return manifest


def verify_backup(backup_path: str) -> dict[str, Any]:
    path = Path(backup_path).resolve()
    if not path.is_file():
        raise F6Error(404, "NOT_FOUND", "Backup tidak ditemukan")
    verified = _verify_sqlite(path)
    if verified["integrity_check"] != "ok" or verified["foreign_key_check"] != "ok":
        raise F6Error(500, "BACKUP_INVALID", "Backup gagal verifikasi integritas")
    manifest_path = path.with_suffix(".manifest.json")
    manifest = None
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            manifest = None
    if manifest and ("product_photos_path" in manifest or "product_photos_copied" in manifest):
        product_dir = Path(str(manifest.get("product_photos_path") or (path.parent / "product_photos"))).resolve()
        expected = manifest.get("product_photos_sha256") or None
        _, product_sha = _verify_backup_product_photos(path, product_dir, expected)
        if len(product_sha) != int(manifest.get("product_photos_verified", 0)):
            raise F6Error(500, "BACKUP_INVALID", "Jumlah foto produk dalam backup tidak sesuai manifest")
    return {"ok": True, "backup": verified, "manifest": manifest}


def restore_backup(
    backup_path: str,
    target_path: str,
    operational_db: str,
    allowed_root: str,
) -> dict[str, Any]:
    backup = Path(backup_path).resolve()
    target = Path(target_path).resolve()
    operational = Path(operational_db).resolve()
    allowed = Path(allowed_root).resolve()
    if not backup.is_file():
        raise F6Error(404, "NOT_FOUND", "Backup tidak ditemukan")
    if target == operational:
        raise F6Error(403, "RESTORE_FORBIDDEN", "Restore ke database operasional tidak diizinkan")
    if allowed not in target.parents:
        raise F6Error(403, "RESTORE_FORBIDDEN", "Target harus berada di dalam direktori backup terisolasi")
    if target.suffix != ".sqlite":
        raise F6Error(400, "INVALID_PARAMETER", "Target harus berakhiran .sqlite")
    if target.is_dir():
        raise F6Error(400, "INVALID_PARAMETER", "Target harus berupa file SQLite")
    if target.exists():
        try:
            if os.path.samefile(target, operational):
                raise F6Error(403, "RESTORE_FORBIDDEN", "Restore ke database operasional tidak diizinkan")
        except OSError:
            pass
        raise F6Error(409, "TARGET_EXISTS", "Target restore sudah ada; pilih target baru")
    verified = _verify_sqlite(backup)
    if verified["integrity_check"] != "ok" or verified["foreign_key_check"] != "ok":
        raise F6Error(500, "BACKUP_INVALID", "Backup gagal verifikasi integritas")
    manifest_path = backup.with_suffix(".manifest.json")
    manifest = None
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            manifest = None
    product_source = backup.parent / "product_photos"
    if manifest and manifest.get("product_photos_path"):
        product_source = Path(str(manifest["product_photos_path"])).resolve()
    product_photos_copied = 0
    if product_source.is_dir():
        target_photos = target.parent / "product_photos"
        if target.parent == product_source.parent:
            pass
        elif target_photos.exists():
            raise F6Error(409, "RESTORE_CONFLICT", "Target sudah memiliki direktori product_photos")
        else:
            shutil.copytree(product_source, target_photos)
            product_photos_copied = sum(1 for p in target_photos.rglob("*") if p.is_file())
    target.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(backup)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()
    restored = _verify_sqlite(target)
    if restored["integrity_check"] != "ok" or restored["foreign_key_check"] != "ok":
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise F6Error(500, "RESTORE_VERIFICATION_FAILED", "Restore gagal verifikasi integritas")
    target_photos = target.parent / "product_photos"
    product_verified, _ = _verify_backup_product_photos(target, target_photos)
    if product_verified and product_source.is_dir() is False:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise F6Error(500, "RESTORE_PHOTO_MISSING", "Backup tidak memuat foto produk")
    return {
        "ok": True,
        "target_path": str(target),
        "backup_path": str(backup),
        "schema_version": restored["schema_version"],
        "counts": restored["counts"],
        "integrity_check": restored["integrity_check"],
        "foreign_key_check": restored["foreign_key_check"],
        "product_photos_copied": product_photos_copied,
        "product_photos_verified": product_verified,
        "smoke_ok": True,
    }


def backup_action(db_path: str, ctx: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    if ctx["role"] != "owner":
        raise PermissionError("Akses ditolak; hanya owner yang berwenang")
    action = _clean_text(body.get("action"), max_length=32) or "create"
    backup_dir = str(Path(db_path).parent / "backup")
    if action == "create":
        return {"ok": True, "backup": backup_database(db_path, backup_dir, ctx["user"])}
    if action == "list":
        directory = Path(backup_dir)
        items = []
        if directory.is_dir():
            for manifest in sorted(directory.glob("*.manifest.json"), reverse=True)[:100]:
                try:
                    data = json.loads(manifest.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                items.append(data)
        return {"ok": True, "items": items, "total": len(items)}
    if action == "verify":
        backup_path = _clean_text(body.get("backup_path"), max_length=512)
        if not backup_path:
            raise F6Error(400, "INVALID_PARAMETER", "backup_path wajib diisi")
        return verify_backup(backup_path)
    if action == "restore":
        backup_path = _clean_text(body.get("backup_path"), max_length=512)
        if not backup_path:
            raise F6Error(400, "INVALID_PARAMETER", "backup_path wajib diisi")
        target = _clean_text(body.get("target_path"), max_length=1024)
        if target is None:
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
            target = str(Path(backup_dir) / f"restore-{stamp}.sqlite")
        return restore_backup(backup_path, target, db_path, backup_dir)
    raise F6Error(400, "INVALID_PARAMETER", "action harus create, list, verify, atau restore")