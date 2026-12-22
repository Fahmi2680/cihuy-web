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
import hmac
import json
import logging
import os
import stat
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
SCHEMA_VERSION = 7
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
logger = logging.getLogger(__name__)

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
    date_from = body.get("date_from") or body.get("start_date")
    date_to = body.get("date_to") or body.get("end_date")
    if date_from is not None or date_to is not None:
        if date_from is None or date_to is None:
            raise F6Error(400, "INVALID_PARAMETER", "date_from dan date_to wajib diisi bersamaan")
        if not isinstance(date_from, str) or not DATE_RE.fullmatch(date_from):
            raise F6Error(400, "INVALID_PARAMETER", "date_from harus YYYY-MM-DD")
        if not isinstance(date_to, str) or not DATE_RE.fullmatch(date_to):
            raise F6Error(400, "INVALID_PARAMETER", "date_to harus YYYY-MM-DD")
        start_date = date.fromisoformat(date_from)
        end_date = date.fromisoformat(date_to)
        if end_date < start_date:
            raise F6Error(400, "INVALID_PARAMETER", "date_to tidak boleh sebelum date_from")
        start_local = datetime.combine(start_date, time.min, tzinfo=JAKARTA)
        end_local = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=JAKARTA)
        start_utc = start_local.astimezone(UTC).replace(tzinfo=None)
        end_utc = end_local.astimezone(UTC).replace(tzinfo=None)
        return start_utc, end_utc, start_date.isoformat()[:7], None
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
    granularity_override: str | None = None,
) -> dict[str, Any]:
    """Build additive chart data from the same authoritative report rows."""
    granularity = granularity_override or ("day" if (has_period and not has_date) else "hour")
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


def _report_payment_methods(rows: list[sqlite3.Row]) -> dict[str, dict[str, int]]:
    """Aggregate payment methods once per sale; a combined sale is one row."""
    methods = {
        "Tunai": {"count": 0, "tunai": 0, "qr": 0, "total": 0},
        "QRIS": {"count": 0, "tunai": 0, "qr": 0, "total": 0},
        "Kombinasi": {"count": 0, "tunai": 0, "qr": 0, "total": 0},
    }
    for row in rows:
        total = int(row["sale_total"])
        qr_value = int(row["qr_amount"])
        cash_value = total - qr_value
        if qr_value > 0 and cash_value > 0:
            method = "Kombinasi"
        elif qr_value > 0:
            method = "QRIS"
        else:
            method = "Tunai"
        bucket = methods[method]
        bucket["count"] += 1
        bucket["tunai"] += cash_value
        bucket["qr"] += qr_value
        bucket["total"] += total
    return methods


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
    has_range = any(key in body for key in ("date_from", "start_date", "date_to", "end_date"))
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
        granularity_override="day" if has_range else None,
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
            "payment_methods": _report_payment_methods(rows),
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


BACKUP_MANIFEST_VERSION = 2
_PRODUCT_PHOTO_REF_RE = re.compile(
    r"^product_photos/[A-Za-z0-9_-]+\.(?:jpg|png|webp)$"
    )


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _table_counts(db: sqlite3.Connection) -> dict[str, int]:
    tables = [
        row[0]
        for row in db.execute(
            "select name from sqlite_master "
            "where type='table' and name not like 'sqlite_%' order by name"
        )
    ]
    return {
        table: int(db.execute(f"select count(*) from {_quote_ident(table)}").fetchone()[0])
        for table in tables
    }


def _all_table_counts(path: Path) -> dict[str, int]:
    with closing(sqlite3.connect(path)) as db:
        return _table_counts(db)


def _canonical_manifest(manifest: dict[str, Any]) -> bytes:
    body = dict(manifest)
    body.pop("manifest_sha256", None)
    return json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _manifest_sha256(manifest: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_manifest(manifest)).hexdigest()


def _load_manifest(manifest_path: Path) -> dict[str, Any] | None:
    if not manifest_path.is_file():
        raise F6Error(500, "BACKUP_MANIFEST_MISSING", "Manifest backup tidak ditemukan")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise F6Error(500, "BACKUP_MANIFEST_INVALID", "Manifest backup rusak") from exc
    if not isinstance(manifest, dict):
        raise F6Error(500, "BACKUP_MANIFEST_INVALID", "Format manifest backup tidak valid")
    if manifest.get("manifest_version") == BACKUP_MANIFEST_VERSION and not _manifest_is_legacy_compat(manifest):
        expected = manifest.get("manifest_sha256")
        if not isinstance(expected, str) or not hmac.compare_digest(
            expected, _manifest_sha256(manifest)
        ):
            raise F6Error(500, "BACKUP_MANIFEST_CORRUPT", "Checksum manifest tidak cocok")
    return manifest


def _resolve_under_root(
    root: Path,
    value: str,
    label: str,
    *,
    allow_absolute: bool = True,
    ) -> Path:
    if value is None:
        raise F6Error(400, "INVALID_PARAMETER", f"{label} wajib diisi")
    raw = Path(value)
    if ".." in raw.parts:
        raise F6Error(500, "BACKUP_PATH_ESCAPE", f"{label} tidak boleh memuat '..'")
    canonical = root.resolve()
    try:
        if raw.is_absolute():
            if not allow_absolute:
                raise F6Error(500, "BACKUP_PATH_ESCAPE", f"{label} tidak boleh absolut")
            # Only the configured root may alias the canonical directory.
            prefix = root.absolute() if raw.is_relative_to(root.absolute()) else canonical
            relative = raw.relative_to(prefix)
        elif raw.anchor:
            raise ValueError("Path tanpa root lengkap")
        else:
            relative = raw
        current = canonical
        for part in relative.parts:
            current = current / part
            try:
                info = current.lstat()
            except FileNotFoundError:
                continue  # A new restore target need not exist yet.
            # Windows junctions are reparse points, not ordinary symlinks.
            if (stat.S_ISLNK(info.st_mode)
                    or (os.name == "nt" and info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
                    or (stat.S_ISREG(info.st_mode) and info.st_nlink > 1)):
                raise F6Error(500, "BACKUP_PATH_ESCAPE", f"{label} memuat tautan")
        resolved = current.resolve()
        resolved.relative_to(canonical)
    except (ValueError, OSError, RuntimeError) as exc:
        raise F6Error(500, "BACKUP_PATH_ESCAPE", f"{label} di luar root yang diizinkan") from exc
    return resolved


def _media_entries(root: Path, label: str) -> list[dict[str, Any]]:
    if root.is_symlink():
        raise F6Error(500, "BACKUP_MEDIA_UNSAFE", f"{label} adalah symlink")
    if not root.exists():
        return []
    if not root.is_dir():
        raise F6Error(500, "BACKUP_MEDIA_UNSAFE", f"{label} bukan direktori")
    entries: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise F6Error(500, "BACKUP_MEDIA_UNSAFE", f"{label} memuat symlink")
        if path.is_dir():
            continue
        if not path.is_file():
            raise F6Error(500, "BACKUP_MEDIA_UNSAFE", f"{label} memuat file khusus")
        relative = path.relative_to(root).as_posix()
        if Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise F6Error(500, "BACKUP_PATH_ESCAPE", f"{label} path tidak aman")
        entries.append(
            {
                "path": relative,
                "size_bytes": path.stat().st_size,
                "sha256": _sha256_file(path),
            }
        )
    return entries


def _compare_media_entries(
    actual: list[dict[str, Any]],
    expected: list[dict[str, Any]],
    label: str,
    *,
    strict: bool,
    ) -> dict[str, dict[str, Any]]:
    actual_map = {entry["path"]: entry for entry in actual}
    expected_map = {entry["path"]: entry for entry in expected}
    if strict:
        missing = sorted(set(expected_map) - set(actual_map))
        extra = sorted(set(actual_map) - set(expected_map))
        if missing:
            raise F6Error(500, "BACKUP_MEDIA_MISSING", f"{label} tidak lengkap")
        if extra:
            raise F6Error(500, "BACKUP_MEDIA_UNEXPECTED", f"{label} berisi file tak terduga")
    else:
        missing = sorted(set(expected_map) - set(actual_map))
        if missing:
            raise F6Error(500, "BACKUP_MEDIA_MISSING", f"{label} tidak lengkap")
    for relative, expected_entry in expected_map.items():
        actual_entry = actual_map[relative]
        if int(actual_entry["size_bytes"]) != int(expected_entry["size_bytes"]):
            raise F6Error(500, "BACKUP_MEDIA_MISMATCH", f"{label} ukuran tidak cocok")
        if actual_entry["sha256"] != expected_entry["sha256"]:
            raise F6Error(500, "BACKUP_MEDIA_MISMATCH", f"{label} checksum tidak cocok")
    return actual_map


def _db_media_refs(db_path: Path) -> tuple[list[tuple[str, int, str]], list[str]]:
    with closing(sqlite3.connect(db_path)) as db:
        qr_rows = db.execute(
            "select photo_ref,size_bytes,sha256 from qr_payment_evidence"
        ).fetchall()
        product_rows = db.execute(
            "select photo_ref from catalog "
            "where photo_ref is not null and trim(photo_ref) <> ''"
        ).fetchall()
    qr_refs: list[tuple[str, int, str]] = []
    for photo_ref, size_bytes, sha256 in qr_rows:
        if not PHOTO_REF_RE.fullmatch(photo_ref):
            raise F6Error(500, "BACKUP_DB_MEDIA_REF_INVALID", "Referensi QRIS tidak valid")
        qr_refs.append((photo_ref, int(size_bytes), sha256))
    product_refs: list[str] = []
    for (photo_ref,) in product_rows:
        if not _PRODUCT_PHOTO_REF_RE.fullmatch(photo_ref):
            raise F6Error(500, "BACKUP_DB_MEDIA_REF_INVALID", "Referensi foto produk tidak valid")
        product_refs.append(photo_ref)
    return qr_refs, product_refs


def _verify_media_against_db(
    db_path: Path,
    photos_dir: Path,
    product_dir: Path,
    manifest: dict[str, Any] | None,
    *,
    strict: bool,
    ) -> tuple[int, int, dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    qr_refs, product_refs = _db_media_refs(db_path)
    actual_photos = _media_entries(photos_dir, "photos")
    actual_product = _media_entries(product_dir, "product_photos")
    expected_photos = []
    expected_product = []
    if isinstance(manifest, dict) and isinstance(manifest.get("photos_files"), list):
        expected_photos = [
            entry for entry in manifest["photos_files"] if isinstance(entry, dict)
        ]
    if (
        isinstance(manifest, dict)
        and isinstance(manifest.get("product_photos_files"), list)
    ):
        expected_product = [
            entry
            for entry in manifest["product_photos_files"]
            if isinstance(entry, dict)
        ]
    if strict:
        photo_map = _compare_media_entries(
            actual_photos, expected_photos, "photos", strict=True
        )
        product_map = _compare_media_entries(
            actual_product, expected_product, "product_photos", strict=True
        )
    else:
        photo_map = _compare_media_entries(
            actual_photos, expected_photos, "photos", strict=False
        )
        product_map = _compare_media_entries(
            actual_product, expected_product, "product_photos", strict=False
        )
    for photo_ref, size_bytes, sha256 in qr_refs:
        filename = photo_ref.split("/", 1)[1]
        entry = photo_map.get(filename)
        if entry is None:
            raise F6Error(500, "BACKUP_PHOTO_MISSING", "Bukti QRIS hilang")
        if int(entry["size_bytes"]) != int(size_bytes) or entry["sha256"] != sha256:
            raise F6Error(500, "BACKUP_PHOTO_MISMATCH", "Bukti QRIS tidak sesuai manifest")
    for photo_ref in product_refs:
        filename = photo_ref.split("/", 1)[1]
        entry = product_map.get(filename)
        if entry is None:
            raise F6Error(500, "BACKUP_PHOTO_MISSING", "Foto produk hilang")
    if isinstance(manifest, dict):
        if "photos_verified" in manifest and int(manifest["photos_verified"]) != len(qr_refs):
            raise F6Error(500, "BACKUP_INVALID", "Jumlah bukti QRIS tidak sesuai manifest")
        if "product_photos_verified" in manifest and int(
            manifest["product_photos_verified"]
        ) != len(product_refs):
            raise F6Error(500, "BACKUP_INVALID", "Jumlah foto produk tidak sesuai manifest")
    return len(qr_refs), len(product_refs), photo_map, product_map


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_sqlite(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise F6Error(404, "BACKUP_DB_MISSING", "Database backup tidak ditemukan")
    if path.is_symlink():
        raise F6Error(500, "BACKUP_DB_UNSAFE", "Database backup adalah symlink")
    with closing(sqlite3.connect(path)) as db:
        try:
            integrity = db.execute("pragma integrity_check").fetchone()[0]
            foreign_keys = db.execute("pragma foreign_key_check").fetchall()
            version = db.execute("pragma user_version").fetchone()[0]
            counts = _table_counts(db)
        except sqlite3.DatabaseError as exc:
            raise F6Error(500, "BACKUP_DB_INVALID", str(exc)) from exc
    if str(integrity).lower() != "ok":
        raise F6Error(500, "BACKUP_DB_INVALID", f"integrity_check: {integrity}")
    if foreign_keys:
        raise F6Error(500, "BACKUP_DB_FK", "foreign_key_check gagal")
    if int(version) != SCHEMA_VERSION:
        raise F6Error(500, "BACKUP_SCHEMA_MISMATCH", f"schema_version {version} != {SCHEMA_VERSION}")
    return {
        "path": str(path),
        "size_bytes": path.stat().st_size,
        "sha256": _sha256_file(path),
        "integrity_check": str(integrity),
        "foreign_key_check": [],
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


def _manifest_is_v2(manifest: dict[str, Any] | None) -> bool:
    return (
        isinstance(manifest, dict)
        and manifest.get("manifest_version") == BACKUP_MANIFEST_VERSION
        and isinstance(manifest.get("photos_files"), list)
        and isinstance(manifest.get("product_photos_files"), list)
        and isinstance(manifest.get("manifest_sha256"), str)
        and all(
            key in manifest
            for key in (
                "product_photos_sha256",
                "product_photos_copied",
                "product_photos_verified",
                "product_photos_path",
            )
        )
    )


def _manifest_is_legacy_compat(manifest: dict[str, Any] | None) -> bool:
    return (
        isinstance(manifest, dict)
        and manifest.get("manifest_version") == BACKUP_MANIFEST_VERSION
        and not all(
            key in manifest
            for key in (
                "product_photos_sha256",
                "product_photos_copied",
                "product_photos_verified",
                "product_photos_path",
            )
        )
    )


def _resolve_manifest_media(
    manifest: dict[str, Any] | None,
    backup_path: Path,
    key: str,
    default_name: str,
    *,
    allow_absolute: bool,
    ) -> Path:
    value = manifest.get(key) if isinstance(manifest, dict) else None
    if value is None:
        value = default_name
    return _resolve_under_root(
        backup_path.parent, str(value), key, allow_absolute=allow_absolute
    )


def _copy_media_entries(source: Path, destination: Path, label: str) -> list[dict[str, Any]]:
    if source.is_symlink():
        raise F6Error(500, "BACKUP_MEDIA_UNSAFE", f"{label} adalah symlink")
    if not source.exists():
        destination.mkdir(parents=True, exist_ok=True)
        return []
    if not source.is_dir():
        raise F6Error(500, "BACKUP_MEDIA_UNSAFE", f"{label} bukan direktori")
    entries = _media_entries(source, label)
    destination.mkdir(parents=True, exist_ok=True)
    for entry in entries:
        source_file = source / entry["path"]
        destination_file = destination / entry["path"]
        destination_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_file, destination_file)
    copied = _media_entries(destination, label)
    _compare_media_entries(copied, entries, label, strict=True)
    return entries


def _snapshot_target(target: Path, snapshot_root: Path) -> None:
    """Salin target (DB + media) ke snapshot sebelum ada target yang berubah."""
    snapshot_root.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        if target.is_dir() and not target.is_symlink():
            raise F6Error(500, "RESTORE_TARGET_INVALID", "Target restore harus file SQLite")
        shutil.copy2(target, snapshot_root / "target.sqlite")
    for media_name in ("photos", "product_photos"):
        source = target.parent / media_name
        if source.exists() or source.is_symlink():
            if source.is_symlink() or not source.is_dir():
                raise F6Error(500, "RESTORE_TARGET_INVALID", f"Media target {media_name} tidak valid")
            shutil.copytree(source, snapshot_root / media_name)
    # Penanda menandakan snapshot selesai lengkap sebelum target berubah.
    (snapshot_root / "complete").write_text("1", encoding="utf-8")


def _rollback_source(rollback_root: Path, name: str) -> Path | None:
    """Ambil salah satu salinan lama (snapshot utamakan, current cadangan)."""
    for root in (rollback_root / "snapshot", rollback_root / "current"):
        candidate = root / name
        if candidate.exists() or candidate.is_symlink():
            return candidate
    return None


def _restore_rollback(target: Path, rollback_root: Path) -> None:
    """Kembalikan DB dan media dari salinan rollback.

    Salinan snapshot diambil sebelum target diganti, jadi menghapus target dan
    media yang sedang ditulis tidak dapat menghapus satu-satunya salinan lama.
    Jika sumber DB tidak ada, rollback dianggap gagal sebelum target dihapus.
    """
    db_source = _rollback_source(rollback_root, "target.sqlite") or _rollback_source(
        rollback_root, "current.sqlite"
    )
    if db_source is None:
        if any(_rollback_source(rollback_root, name) is not None for name in ("photos", "product_photos")):
            raise F6Error(
                500,
                "ROLLBACK_FAILED",
                f"Salinan rollback tidak lengkap di {rollback_root}",
            )
        # Target tidak pernah ada (mis. overwrite ke path baru); kembali ke keadaan semula.
        for candidate in (target, target.parent / "photos", target.parent / "product_photos"):
            if candidate.is_dir() and not candidate.is_symlink():
                shutil.rmtree(candidate)
            elif candidate.exists() or candidate.is_symlink():
                candidate.unlink()
        return
    # Target dan media hanya dihapus setelah sumber DB rollback terverifikasi ada.
    for candidate in (target, target.parent / "photos", target.parent / "product_photos"):
        if candidate.is_dir() and not candidate.is_symlink():
            shutil.rmtree(candidate)
        elif candidate.exists() or candidate.is_symlink():
            candidate.unlink()
    shutil.copy2(db_source, target)
    for media_name in ("photos", "product_photos"):
        source = _rollback_source(rollback_root, media_name)
        if source is None:
            continue
        destination = target.parent / media_name
        if source.is_dir() and not source.is_symlink():
            shutil.copytree(source, destination)
        else:
            shutil.copy2(source, destination)


def _replace_target(stage_root: Path, target: Path, *, overwrite: bool) -> None:
    """Tukar target secara bertahap dengan rollback utuh di rollback_root.

    Urutan untuk overwrite:
    1. salin target lama ke rollback_root/snapshot (DB, photos, product_photos);
    2. pindahkan target lama ke rollback_root/current (bukan menimpa snapshot);
    3. tukar photos, product_photos, lalu db dari staging ke target.

    Penggunaan lama menaruh salinan di rollback_root/photos lalu mencoba
    os.replace target lama ke jalur yang sama, sehingga Linux menolak
    OSError 39 (Directory not empty). Pemisahan snapshot/current menghilangkan
    tabrakan jalur dan memastikan rollback lengkap sebelum target berubah.
    """
    rollback_root = stage_root / "rollback"
    if overwrite:
        snapshot_root = rollback_root / "snapshot"
        _snapshot_target(target, snapshot_root)
        current_root = rollback_root / "current"
        current_root.mkdir(parents=True, exist_ok=True)
        if target.exists() or target.is_symlink():
            os.replace(target, current_root / "current.sqlite")
        for media_name in ("photos", "product_photos"):
            source = target.parent / media_name
            if source.exists() or source.is_symlink():
                os.replace(source, current_root / media_name)
    else:
        if target.exists() or target.is_symlink():
            raise F6Error(409, "TARGET_EXISTS", "Target restore sudah ada; pilih target baru")
        for media_name in ("photos", "product_photos"):
            source = target.parent / media_name
            if source.exists() or source.is_symlink():
                raise F6Error(409, "RESTORE_CONFLICT", f"Target sudah memuat {media_name}")
    os.replace(stage_root / "photos", target.parent / "photos")
    os.replace(stage_root / "product_photos", target.parent / "product_photos")
    os.replace(stage_root / "db", target)


def _verify_stage(
    stage_db: Path,
    stage_photos: Path,
    stage_product: Path,
    manifest: dict[str, Any],
    ) -> dict[str, Any]:
    verified = _verify_sqlite(stage_db)
    if (
        manifest.get("sha256") != verified["sha256"]
        or int(manifest.get("size_bytes", -1)) != verified["size_bytes"]
        or int(manifest.get("schema_version", -1)) != verified["schema_version"]
    ):
        raise F6Error(500, "RESTORE_VERIFICATION_FAILED", "Database hasil staging tidak sesuai manifest")
    if _manifest_is_v2(manifest):
        if manifest.get("counts") != verified["counts"]:
            raise F6Error(500, "RESTORE_VERIFICATION_FAILED", "Jumlah record staging tidak sesuai manifest")
        qr_count, product_count, _, _ = _verify_media_against_db(
            stage_db, stage_photos, stage_product, manifest, strict=True
        )
        if int(manifest.get("photos_verified", -1)) != qr_count:
            raise F6Error(500, "RESTORE_VERIFICATION_FAILED", "Jumlah bukti QRIS staging tidak sesuai manifest")
        if int(manifest.get("product_photos_verified", -1)) != product_count:
            raise F6Error(500, "RESTORE_VERIFICATION_FAILED", "Jumlah foto produk staging tidak sesuai manifest")
    else:
        if manifest.get("counts"):
            for key, value in manifest["counts"].items():
                if verified["counts"].get(key) != value:
                    raise F6Error(500, "RESTORE_VERIFICATION_FAILED", f"Jumlah record {key} tidak sesuai manifest")
        qr_count, product_count, _, _ = _verify_media_against_db(
            stage_db, stage_photos, stage_product, manifest, strict=False
        )
        if "photos_verified" in manifest and int(manifest["photos_verified"]) != qr_count:
            raise F6Error(500, "RESTORE_VERIFICATION_FAILED", "Jumlah bukti QRIS staging tidak sesuai manifest")
        if "product_photos_verified" in manifest and int(
            manifest["product_photos_verified"]
        ) != product_count:
            raise F6Error(500, "RESTORE_VERIFICATION_FAILED", "Jumlah foto produk staging tidak sesuai manifest")
    return verified


def _verify_backup_full(backup_path: str | Path) -> dict[str, Any]:
    path = Path(backup_path).resolve()
    if not path.is_file():
        raise F6Error(404, "BACKUP_DB_MISSING", "Backup database tidak ditemukan")
    verified = _verify_sqlite(path)
    manifest_path = path.with_suffix(".manifest.json")
    manifest = _load_manifest(manifest_path)
    assert manifest is not None
    if _manifest_is_v2(manifest):
        root = path.parent
        backup_value = manifest.get("backup_path")
        if not isinstance(backup_value, str) or Path(backup_value).is_absolute():
            raise F6Error(500, "BACKUP_MANIFEST_INVALID", "Manifest backup_path harus relatif")
        if (root / backup_value).resolve() != path:
            raise F6Error(500, "BACKUP_MANIFEST_INVALID", "Manifest backup_path tidak cocok")
        if int(manifest.get("schema_version", -1)) != SCHEMA_VERSION:
            raise F6Error(500, "BACKUP_SCHEMA_MISMATCH", "Manifest schema_version tidak valid")
        if manifest.get("sha256") != verified["sha256"]:
            raise F6Error(500, "BACKUP_CHECKSUM_MISMATCH", "SHA-256 database tidak sesuai manifest")
        if int(manifest.get("size_bytes", -1)) != verified["size_bytes"]:
            raise F6Error(500, "BACKUP_SIZE_MISMATCH", "Ukuran database tidak sesuai manifest")
        if manifest.get("counts") != verified["counts"]:
            raise F6Error(500, "BACKUP_COUNTS_MISMATCH", "Jumlah record tidak sesuai manifest")
        photos_dir = _resolve_under_root(
            root, manifest["photos_path"], "photos_path", allow_absolute=False
        )
        product_dir = _resolve_under_root(
            root, manifest["product_photos_path"], "product_photos_path", allow_absolute=False
        )
        if not photos_dir.is_dir() or not product_dir.is_dir():
            raise F6Error(500, "BACKUP_MEDIA_MISSING", "Direktori media backup tidak ditemukan")
        qr_count, product_count, photo_map, product_map = _verify_media_against_db(
            path, photos_dir, product_dir, manifest, strict=True
        )
        if int(manifest.get("photos_verified", -1)) != qr_count:
            raise F6Error(500, "BACKUP_COUNTS_MISMATCH", "Jumlah bukti QRIS tidak sesuai manifest")
        if int(manifest.get("product_photos_verified", -1)) != product_count:
            raise F6Error(500, "BACKUP_COUNTS_MISMATCH", "Jumlah foto produk tidak sesuai manifest")
        photos_files = manifest.get("photos_files", [])
        product_files = manifest.get("product_photos_files", [])
        if int(manifest.get("photos_copied", -1)) != len(photos_files):
            raise F6Error(500, "BACKUP_COUNTS_MISMATCH", "Jumlah file QRIS tidak sesuai manifest")
        if int(manifest.get("product_photos_copied", -1)) != len(product_files):
            raise F6Error(500, "BACKUP_COUNTS_MISMATCH", "Jumlah foto produk tidak sesuai manifest")
        if int(manifest.get("photos_bytes", -1)) != sum(int(e["size_bytes"]) for e in photos_files):
            raise F6Error(500, "BACKUP_SIZE_MISMATCH", "Total ukuran QRIS tidak sesuai manifest")
        if int(manifest.get("product_photos_bytes", -1)) != sum(
            int(e["size_bytes"]) for e in product_files
        ):
            raise F6Error(500, "BACKUP_SIZE_MISMATCH", "Total ukuran foto produk tidak sesuai manifest")
        product_sha_map = manifest.get("product_photos_sha256")
        if isinstance(product_sha_map, dict):
            for photo_ref in _db_media_refs(path)[1]:
                filename = photo_ref.split("/", 1)[1]
                if photo_ref in product_sha_map and product_sha_map[photo_ref] != product_map[filename]["sha256"]:
                    raise F6Error(500, "BACKUP_MEDIA_MISMATCH", "Checksum foto produk tidak sesuai manifest")
        return {
            "manifest": manifest,
            "backup": verified,
            "photos_dir": photos_dir,
            "product_dir": product_dir,
            "photos_count": len(photos_files),
            "product_count": len(product_files),
            "qr_count": qr_count,
            "product_ref_count": product_count,
            "strict": True,
        }
    photos_dir = _resolve_manifest_media(
        manifest, path, "photos_path", "photos", allow_absolute=True
    )
    product_dir = _resolve_manifest_media(
        manifest, path, "product_photos_path", "product_photos", allow_absolute=True
    )
    qr_count, product_count, _, _ = _verify_media_against_db(
        path, photos_dir, product_dir, manifest, strict=False
    )
    for key, value in (manifest.get("counts") or {}).items():
        if verified["counts"].get(key) != value:
            raise F6Error(500, "BACKUP_COUNTS_MISMATCH", f"Jumlah record {key} tidak sesuai manifest")
    if "photos_verified" in manifest and int(manifest["photos_verified"]) != qr_count:
        raise F6Error(500, "BACKUP_COUNTS_MISMATCH", "Jumlah bukti QRIS tidak sesuai manifest")
    if "product_photos_verified" in manifest and int(
        manifest["product_photos_verified"]
    ) != product_count:
        raise F6Error(500, "BACKUP_COUNTS_MISMATCH", "Jumlah foto produk tidak sesuai manifest")
    return {
        "manifest": manifest,
        "backup": verified,
        "photos_dir": photos_dir,
        "product_dir": product_dir,
        "photos_count": len(_media_entries(photos_dir, "photos")),
        "product_count": len(_media_entries(product_dir, "product_photos")),
        "qr_count": qr_count,
        "product_ref_count": product_count,
        "strict": False,
    }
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
    photos_name = f"photos-{target.stem}"
    product_name = f"product_photos-{target.stem}"
    photos_backup = directory / photos_name
    product_backup = directory / product_name
    manifest_path = directory / f"{target.stem}.manifest.json"
    cleanup_paths = [target, manifest_path, photos_backup, product_backup]

    def cleanup() -> None:
        for path in cleanup_paths:
            try:
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)
                else:
                    path.unlink(missing_ok=True)
            except OSError:
                pass

    try:
        src = sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=30)
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
            dst.commit()
        finally:
            dst.close()
            src.close()
        verified = _verify_sqlite(target)
        if verified["integrity_check"] != "ok" or verified["foreign_key_check"] != []:
            raise F6Error(500, "BACKUP_VERIFICATION_FAILED", "Backup gagal verifikasi integritas")
        qr_refs, product_refs = _db_media_refs(target)
        photos_entries = _copy_media_entries(
            source.parent / "photos", photos_backup, "photos"
        )
        product_entries = _copy_media_entries(
            source.parent / "product_photos", product_backup, "product_photos"
        )
        photo_map = {entry["path"]: entry for entry in photos_entries}
        product_map = {entry["path"]: entry for entry in product_entries}
        photos_sha_map = {
            photo_ref: photo_map[photo_ref.split("/", 1)[1]]["sha256"]
            for photo_ref, _, _ in qr_refs
        }
        product_sha_map = {
            photo_ref: product_map[photo_ref.split("/", 1)[1]]["sha256"]
            for photo_ref in product_refs
        }
        manifest = {
            "manifest_version": BACKUP_MANIFEST_VERSION,
            "backup_id": target.stem,
            "created_at": _now(),
            "created_by": actor,
            "source_database": str(source),
            "backup_path": target.name,
            "photos_path": photos_name,
            "product_photos_path": product_name,
            "photos_copied": len(photos_entries),
            "photos_verified": len(qr_refs),
            "photos_bytes": sum(int(entry["size_bytes"]) for entry in photos_entries),
            "photos_files": photos_entries,
            "photos_sha256": photos_sha_map,
            "product_photos_copied": len(product_entries),
            "product_photos_verified": len(product_refs),
            "product_photos_bytes": sum(
                int(entry["size_bytes"]) for entry in product_entries
            ),
            "product_photos_files": product_entries,
            "product_photos_sha256": product_sha_map,
            "schema_version": verified["schema_version"],
            "integrity_check": verified["integrity_check"],
            "foreign_key_check": "ok" if not verified["foreign_key_check"] else "violations",
            "counts": verified["counts"],
            "sha256": verified["sha256"],
            "size_bytes": verified["size_bytes"],
        }
        manifest["manifest_sha256"] = _manifest_sha256(manifest)
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        _verify_backup_full(target)
        response = dict(manifest)
        response["backup_path"] = str(target)
        response["photos_path"] = str(photos_backup)
        response["product_photos_path"] = str(product_backup)
        response["manifest_path"] = str(manifest_path)
        return response
    except Exception:
        cleanup()
        raise


def verify_backup(backup_path: str, allowed_root: str | None = None) -> dict[str, Any]:
    if allowed_root:
        try:
            path = _resolve_under_root(
                Path(allowed_root), backup_path, "backup_path", allow_absolute=True
            )
        except F6Error as exc:
            if exc.code == "BACKUP_PATH_ESCAPE":
                raise F6Error(403, "RESTORE_FORBIDDEN", "Backup di luar root terisolasi") from exc
            raise
    else:
        path = Path(backup_path).resolve()
    if not path.is_file():
        raise F6Error(404, "BACKUP_DB_MISSING", "Backup database tidak ditemukan")
    result = _verify_backup_full(path)
    return {
        "ok": True,
        "backup": result["backup"],
        "manifest": result["manifest"],
        "strict": result["strict"],
        "photos_count": result["photos_count"],
        "product_count": result["product_count"],
        "qr_count": result["qr_count"],
        "product_ref_count": result["product_ref_count"],
    }


def restore_backup(
    backup_path: str,
    target_path: str,
    operational_db: str,
    allowed_root: str,
    overwrite_target: bool = False,
    ) -> dict[str, Any]:
    operational = Path(operational_db).resolve()
    allowed = Path(allowed_root)
    try:
        backup = _resolve_under_root(
            allowed, backup_path, "backup_path", allow_absolute=True
        )
        target = _resolve_under_root(
            allowed, target_path, "target_path", allow_absolute=True
        )
    except F6Error as exc:
        if exc.code == "BACKUP_PATH_ESCAPE":
            raise F6Error(403, "RESTORE_FORBIDDEN", "Path restore di luar root terisolasi") from exc
        raise
    if target == operational or (
        target.exists() or target.is_symlink()
    ) and _same_file(target, operational):
        raise F6Error(403, "RESTORE_FORBIDDEN", "Restore ke database operasional tidak diizinkan")
    if target.suffix != ".sqlite":
        raise F6Error(400, "INVALID_PARAMETER", "Target harus berakhiran .sqlite")
    if target.is_dir() or target.is_symlink():
        raise F6Error(400, "INVALID_PARAMETER", "Target harus berupa file SQLite")
    if target == backup or target == backup.with_suffix(".manifest.json"):
        raise F6Error(400, "INVALID_PARAMETER", "Target tidak boleh berupa file backup atau manifest")
    if target.exists() or target.is_symlink():
        if not overwrite_target:
            raise F6Error(409, "TARGET_EXISTS", "Target restore sudah ada; pilih target baru")
    target.parent.mkdir(parents=True, exist_ok=True)
    result = _verify_backup_full(backup)
    manifest = result["manifest"]
    if target.parent == backup:
        if result["photos_dir"] == target.parent / "photos" or result["product_dir"] == target.parent / "product_photos":
            raise F6Error(409, "RESTORE_CONFLICT", "Target berbenturan dengan media backup sumber")
    stage_root = allowed.resolve() / f".restore-{uuid.uuid4().hex}"
    stage_db = stage_root / "db"
    stage_photos = stage_root / "photos"
    stage_product = stage_root / "product_photos"
    rollback_root = stage_root / "rollback"
    try:
        stage_root.mkdir(parents=True, exist_ok=False)
        shutil.copy2(backup, stage_db)
        _copy_media_entries(result["photos_dir"], stage_photos, "photos")
        _copy_media_entries(result["product_dir"], stage_product, "product_photos")
        _verify_stage(stage_db, stage_photos, stage_product, manifest)
        _replace_target(stage_root, target, overwrite=overwrite_target)
        _verify_stage(target, target.parent / "photos", target.parent / "product_photos", manifest)
        restored = _verify_sqlite(target)
        qr_refs, product_refs = _db_media_refs(target)
        qr_count = len(qr_refs)
        product_count = len(product_refs)
        return {
            "ok": True,
            "target_path": str(target),
            "backup_path": str(backup),
            "schema_version": restored["schema_version"],
            "counts": restored["counts"],
            "integrity_check": restored["integrity_check"],
            "foreign_key_check": "ok",
            "photos_copied": len(result["manifest"].get("photos_files", [])),
            "product_photos_copied": len(
                result["manifest"].get("product_photos_files", [])
            ),
            "photos_verified": qr_count,
            "product_photos_verified": product_count,
            "rollback_path": str(rollback_root) if overwrite_target else None,
            "smoke_ok": True,
        }
    except Exception as exc:
        rollback_ready = (
            overwrite_target
            and rollback_root.exists()
            and (rollback_root / "snapshot" / "complete").exists()
        )
        if rollback_ready:
            try:
                _restore_rollback(target, rollback_root)
            except Exception as rollback_exc:
                logger.exception(
                    "Restore rollback gagal; salinan rollback dipertahankan di %s",
                    rollback_root,
                )
                raise F6Error(
                    500,
                    "RESTORE_ROLLBACK_FAILED",
                    f"Restore gagal dan rollback juga gagal; salinan disimpan di {rollback_root} (rollback gagal: {rollback_exc})",
                ) from rollback_exc
            raise F6Error(
                500,
                "RESTORE_FAILED",
                f"Restore gagal; target dipulihkan dari rollback {rollback_root}",
            ) from exc
        if not overwrite_target:
            for candidate in (
                target,
                target.parent / "photos",
                target.parent / "product_photos",
            ):
                try:
                    if candidate.is_dir() and not candidate.is_symlink():
                        shutil.rmtree(candidate)
                    else:
                        candidate.unlink(missing_ok=True)
                except OSError as cleanup_exc:
                    logger.warning(
                        "Bersihan target partial gagal di %s: %s",
                        candidate,
                        cleanup_exc,
                    )
        raise
    finally:
        if not overwrite_target or not rollback_root.exists():
            shutil.rmtree(stage_root, ignore_errors=True)


def _same_file(left: Path, right: Path) -> bool:
    try:
        return os.path.samefile(left, right)
    except OSError:
        return False


def backup_action(db_path: str, ctx: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    if ctx["role"] != "owner":
        raise PermissionError("Akses ditolak; hanya owner yang berwenang")
    action = _clean_text(body.get("action"), max_length=32) or "create"
    backup_dir = str(Path(db_path).parent / "backup")
    if action == "create":
        return {"ok": True, "backup": backup_database(db_path, backup_dir, ctx["user"])}
    if action == "list":
        directory = Path(backup_dir).resolve()
        items = []
        if directory.is_dir():
            for manifest in sorted(directory.glob("*.manifest.json"), reverse=True)[:100]:
                try:
                    data = json.loads(manifest.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if isinstance(data, dict):
                    # The manifest stores media paths relative to the backup DB so
                    # the archive remains relocatable. List responses expose the
                    # resolved paths, matching the create/verify responses.
                    for key in ("backup_path", "photos_path", "product_photos_path"):
                        value = data.get(key)
                        if isinstance(value, str) and not Path(value).is_absolute():
                            data[key] = str(directory / value)
                    data["manifest_path"] = str(manifest)
                items.append(data)
        return {"ok": True, "items": items, "total": len(items)}
    if action == "verify":
        backup_path = _clean_text(body.get("backup_path"), max_length=512)
        if not backup_path:
            raise F6Error(400, "INVALID_PARAMETER", "backup_path wajib diisi")
        return verify_backup(backup_path, backup_dir)
    if action == "restore":
        backup_path = _clean_text(body.get("backup_path"), max_length=512)
        if not backup_path:
            raise F6Error(400, "INVALID_PARAMETER", "backup_path wajib diisi")
        target = _clean_text(body.get("target_path"), max_length=1024)
        if target is None:
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
            target = str(Path(backup_dir) / f"restore-{stamp}.sqlite")
        overwrite = body.get("overwrite_target") is True or str(
            body.get("overwrite_target", "")
        ).lower() in {"1", "true", "yes"}
        return restore_backup(
            backup_path,
            target,
            db_path,
            backup_dir,
            overwrite_target=overwrite,
        )
    raise F6Error(400, "INVALID_PARAMETER", "action harus create, list, verify, atau restore")
