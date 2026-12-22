#!/usr/bin/env python3
"""Generate a reproducible full-year 2026 synthetic manual-testing database.

Target: .local/testing/cihuy-testing-2026.sqlite (schema v7, isolated from
demo, UAT, automated test, and operational databases). All data is synthetic.
Dates after the current date are future simulations.

Usage:
    python3 scripts/seed_testing_2026.py
    python3 scripts/seed_testing_2026.py --force
    python3 scripts/seed_testing_2026.py --reset-passwords
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import secrets
import shutil
import sqlite3
import subprocess
import sys
import uuid
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError as exc:  # pragma: no cover
    raise SystemExit("Pillow wajib terpasang untuk membuat foto testing.") from exc

ROOT = Path(__file__).resolve().parents[1]
TESTING_ROOT = (ROOT / ".local" / "testing").resolve()
sys.path.insert(0, str(ROOT))

JAKARTA = timezone(timedelta(hours=7))
YEAR = 2026
RANDOM_SEED = 20260101

PRODUCTS = [
    # id, name, base_price, type, unit, stock_mode, is_internal, category, photo_label, color
    (0, "Dimsum Mentai", 20000, "paket", "pcs", "shared_pool", 0, "Dimsum", "Dimsum Mentai", (176, 58, 46)),
    (1, "Dimsum Mentai Keju", 25000, "paket", "pcs", "shared_pool", 0, "Dimsum", "Dimsum Keju", (196, 132, 48)),
    (2, "Dimsum Mentai Mozarella", 28000, "paket", "pcs", "shared_pool", 0, "Dimsum", "Mozarella", (201, 99, 42)),
    (3, "Dimsum Mix", 30000, "paket", "pcs", "shared_pool", 0, "Dimsum", "Dimsum Mix", (144, 72, 48)),
    (4, "Dimsum Bakar", 20000, "paket", "pcs", "shared_pool", 0, "Dimsum", "Dimsum Bakar", (130, 54, 38)),
    (5, "Stok Gabungan Dimsum", 0, "paket", "pcs", "independent", 1, "Dimsum", "Stok", (90, 90, 90)),
    (6, "Es Teh Manis", 5000, "eceran", "gelas", "independent", 0, "Minuman", "Es Teh Manis", (36, 116, 156)),
    (7, "Dimsum Ayam", 22000, "eceran", "porsi", "independent", 0, "Dimsum", "Dimsum Ayam", (78, 128, 62)),
    (8, "Dimsum Udang", 26000, "eceran", "porsi", "independent", 0, "Dimsum", "Dimsum Udang", (60, 112, 140)),
    (9, "Paket Hemat 8 pcs", 18000, "paket", "pcs", "shared_pool", 0, "Dimsum", "Paket Hemat", (150, 102, 48)),
    (10, "Paket Keluarga 16 pcs", 34000, "paket", "pcs", "shared_pool", 0, "Dimsum", "Paket Keluarga", (116, 54, 100)),
    (11, "Kerupuk", 3000, "eceran", "bungkus", "untracked", 0, "Lainnya", "Kerupuk", (176, 146, 56)),
    (12, "Sambal Sachet", 2000, "eceran", "sachet", "untracked", 0, "Lainnya", "Sambal", (150, 34, 34)),
    (13, "Air Mineral", 4000, "eceran", "botol", "untracked", 0, "Minuman", "Air Mineral", (40, 136, 170)),
    (14, "Dimsum Keju Lumer", 24000, "eceran", "porsi", "independent", 0, "Dimsum", "Keju Lumer", (180, 120, 40)),
]
PRODUCT_BY_ID = {p[0]: p for p in PRODUCTS}
SELLABLE_IDS = [p[0] for p in PRODUCTS if p[6] == 0]
SHARED_PACKAGE_IDS = [p[0] for p in PRODUCTS if p[5] == "shared_pool"]
PACKAGE_COMPONENT = 5
PACKAGE_QTY = 8
INDEPENDENT_IDS = [5, 6, 7, 8, 14]
TRACKED_IDS = [5, 6, 7, 8, 14]
UNTRACKED_IDS = [11, 12, 13]

PRODUCT_WEIGHTS = {
    0: 16, 1: 13, 2: 11, 3: 11, 4: 10, 9: 8, 10: 5,
    6: 12, 7: 10, 8: 9, 14: 8,
    11: 5, 12: 4, 13: 4,
}

INITIAL_STOCK = {5: 1200, 6: 240, 7: 160, 8: 140, 14: 100}
TARGET_STOCK = {5: 1200, 6: 240, 7: 160, 8: 140, 14: 100}

def _required_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"{name} environment variable is required")
    return value


def _resolve_password(db: Path) -> str:
    """Resolve a test password without hardcoding it in the repository.

    Precedence: CIHUY_TEST_PASSWORD, otherwise a fresh random password written
    to <db>/seed-credentials.txt (local, ignored by git).
    """
    value = os.environ.get("CIHUY_TEST_PASSWORD")
    if not value:
        value = secrets.token_urlsafe(24)
    creds = db.parent / "seed-credentials.txt"
    creds.write_text(f"owner={value}\nkasir={value}\n", encoding="utf-8")
    print(f"Kredensial testing disimpan di: {creds}")
    return value


def iso(dt: datetime) -> str:
    return dt.astimezone(JAKARTA).isoformat(timespec="seconds")


def local_dt(d: date, h: int = 0, m: int = 0, s: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, h, m, s, tzinfo=JAKARTA)


def price_for(product_id: int, d: date) -> int:
    base = PRODUCT_BY_ID[product_id][2]
    if product_id == 5:
        return 0
    if d >= date(2026, 7, 1):
        return int(round(base * 1.10 / 500.0)) * 500
    return base


def _resolve_testing_db(raw: str) -> Path:
    resolved = Path(raw).resolve()
    root = str(TESTING_ROOT).lower()
    if not str(resolved).lower().startswith(root + os.sep):
        raise SystemExit(
            f"Path database testing harus berada di bawah {TESTING_ROOT}. Ditolak: {resolved}"
        )
    if not resolved.name.endswith(".sqlite"):
        raise SystemExit("Nama database testing harus berakhiran .sqlite")
    return resolved


def _remove_path(path: Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    is_junction = getattr(path, "is_junction", lambda: False)()
    if is_junction or path.is_symlink():
        os.rmdir(path) if path.is_dir() else path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def _prepare_dirs(db: Path, force: bool) -> None:
    for name in ("product_photos", "photos", "backups", "backup"):
        target = db.parent / name
        if force:
            _remove_path(target)
        target.mkdir(parents=True, exist_ok=True)
    (db.parent / "evidence").mkdir(parents=True, exist_ok=True)


def _make_png(path: Path, label: str, color: tuple[int, int, int]) -> None:
    img = Image.new("RGB", (320, 240), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle((6, 6, 313, 233), outline=(255, 255, 255), width=5)
    draw.text((24, 92), label, fill=(255, 255, 255))
    draw.text((24, 120), "TESTING 2026", fill=(255, 255, 255))
    img.save(path, format="PNG")


def _make_jpg(path: Path, label: str, amount: int, when: str, color: tuple[int, int, int]) -> None:
    img = Image.new("RGB", (360, 240), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle((6, 6, 353, 233), outline=(255, 255, 255), width=5)
    draw.text((22, 50), "BUKTI QRIS (SINTETIS)", fill=(255, 255, 255))
    draw.text((22, 86), label, fill=(255, 255, 255))
    draw.text((22, 116), f"Rp{amount:,}".replace(",", "."), fill=(255, 255, 255))
    draw.text((22, 150), when, fill=(255, 255, 255))
    img.save(path, format="JPEG", quality=82)


def _account_insert(d: sqlite3.Connection, rng: random.Random, user: str, role: str, password: str) -> None:
    salt = rng.randbytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
    d.execute(
        "insert into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
        (user, salt, digest, role),
    )


def _reset_passwords(db: Path, password: str) -> None:
    """Rotate owner/kasir passwords without deleting testing data."""
    from backend.database import connect_validated

    with closing(connect_validated(db)) as d, d:
        rows = [
            row for row in d.execute(
                "select user, role from cashier "
                "where user in ('owner','kasir') and is_active=1"
            ).fetchall()
            if str(row["user"]) in ("owner", "kasir")
        ]
        if len(rows) < 2:
            raise SystemExit(
                f"Owner/kasir aktif tidak ditemukan di {db}; "
                "gunakan --force untuk membuat ulang database."
            )
        for row in rows:
            user = str(row["user"])
            if user not in ("owner", "kasir"):
                continue
            salt = secrets.token_bytes(16)
            digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
            d.execute(
                "update cashier set salt=?, hash=? where user=?",
                (salt, digest, user),
            )
    creds = db.parent / "seed-credentials.txt"
    creds.write_text(f"owner={password}\nkasir={password}\n", encoding="utf-8")
    print(f"Kredensial testing diperbarui di: {creds}")


def _insert_catalog(d: sqlite3.Connection, rng: random.Random, categories: dict[str, int], photos_dir: Path) -> dict[int, str]:
    photo_refs: dict[int, str] = {}
    for pid, name, base, ptype, unit, mode, internal, category_name, label, color in PRODUCTS:
        current_price = price_for(pid, date(2026, 12, 31))
        photo_ref = None
        if internal == 0:
            filename = f"testing-prod-{pid:02d}.png"
            path = photos_dir / filename
            _make_png(path, label, color)
            photo_ref = f"product_photos/{filename}"
            photo_refs[pid] = photo_ref
        d.execute(
            "insert or ignore into catalog(id,name,price,branch_id,type,unit,is_active,photo_ref,category_id,stock_mode,is_internal) "
            "values(?,?,?,'PLAJU',?,?,1,?,?,?,?)",
            (pid, name, current_price, ptype, unit, photo_ref, categories[category_name], mode, internal),
        )
        d.execute(
            "update catalog set name=?,price=?,branch_id='PLAJU',type=?,unit=?,is_active=1,photo_ref=?,"
            "category_id=?,stock_mode=?,is_internal=? where id=?",
            (
                name,
                current_price,
                ptype,
                unit,
                photo_ref,
                categories[category_name],
                mode,
                internal,
                pid,
            ),
        )
    for pid in [0, 1, 2, 3, 4, 9, 10]:
        d.execute(
            "insert or ignore into package_composition(package_id,component_id,quantity) values(?,?,?)",
            (pid, PACKAGE_COMPONENT, PACKAGE_QTY),
        )
        d.execute(
            "update package_composition set quantity=? where package_id=? and component_id=?",
            (PACKAGE_QTY, pid, PACKAGE_COMPONENT),
        )
    return photo_refs


def _insert_stock_movement(d, catalog_id, kind, qty, when, actor, reference_id, reason):
    cur = d.execute(
        "insert into stock_movement(branch_id,catalog_id,type,quantity,time,actor,reference_id,reason) "
        "values('PLAJU',?,?,?,?,?,?,?)",
        (catalog_id, kind, qty, when, actor, reference_id, reason),
    )
    return int(cur.lastrowid)


def _record_delivery(d, duty_id, receiver, day: date, when, items, stock):
    ref = f"KRM-{day:%d%m%Y}-01"
    operation_id = f"KRM-OP-{day:%Y%m%d}-01"
    source = "Kiriman owner"
    note = "Kiriman rutin testing 2026"
    try:
        from backend.server import _delivery_fingerprint

        payload_fp = _delivery_fingerprint(
            "PLAJU",
            duty_id,
            receiver,
            ref,
            source,
            note,
            [{"catalog_id": cid, "quantity": qty} for cid, qty in items],
        )
    except Exception:
        payload_fp = hashlib.sha256(
            f"{duty_id}|{receiver}|{ref}|{source}|{note}|{sorted(items)}".encode()
        ).hexdigest()
    d.execute(
        "insert or ignore into delivery_reference_counter(branch_id,business_date,next_seq) "
        "values('PLAJU',?,1)",
        (day.isoformat(),),
    )
    d.execute(
        "insert into delivery_reference_allocation(operation_id,branch_id,business_date,seq,reference,"
        "operator,shift_id,created_at,consumed_at) values(?,?,?,?,?,?,?,?,?)",
        (operation_id, "PLAJU", day.isoformat(), 1, ref, receiver, duty_id, when, when),
    )
    d.execute(
        "insert into delivery(duty_id,ref,receiver,source,received_at,operation_id,payload_fingerprint,note) "
        "values(?,?,?,?,?,?,?,?)",
        (duty_id, ref, receiver, source, when, operation_id, payload_fp, note),
    )
    for catalog_id, qty in items:
        mov = _insert_stock_movement(
            d, catalog_id, "masuk", qty, when, receiver, ref, "Stok masuk kiriman"
        )
        _, name, _, _, unit, *_ = PRODUCT_BY_ID[catalog_id]
        d.execute(
            "insert into delivery_item(duty_id,ref,catalog_id,quantity,historical_name,unit_snapshot,stock_movement_id) "
            "values(?,?,?,?,?,?,?)",
            (duty_id, ref, catalog_id, qty, name, unit, mov),
        )
        stock[catalog_id] += qty
    return ref


def _select_delivery_items(rng: random.Random, stock: dict[int, int], day: date, delivery_index: int):
    items: list[tuple[int, int]] = []
    # Always replenish shared stock 5 with an adaptive quantity.
    qty5 = max(80, TARGET_STOCK[5] - stock[5])
    qty5 = min(560, qty5 + rng.randint(0, 80))
    if qty5 % PACKAGE_QTY:
        qty5 += PACKAGE_QTY - (qty5 % PACKAGE_QTY)
    items.append((5, qty5))
    others = [6, 7, 8, 14]
    rng.shuffle(others)
    for cid in others[: rng.randint(2, 3)]:
        base = max(12, TARGET_STOCK[cid] - stock[cid])
        base = min(72, base + rng.randint(0, 16))
        items.append((cid, base))
    return items


def _discrepancy_status_plan(rng: random.Random):
    statuses = ["approved"] * 18 + ["reconciled_without_adjustment"] * 10
    rng.shuffle(statuses)
    return statuses


def _insert_discrepancy_event(
    d,
    discrepancy_id: int,
    event: str,
    actor: str,
    event_at: str,
    case_version: int,
    book_snapshot: int,
    projected_snapshot: int,
    pending_delta: int,
    physical_snapshot: int,
    note: str | None,
    correction_ref_id: str | None = None,
) -> None:
    d.execute(
        "insert into stock_discrepancy_event(discrepancy_id,event,actor,event_at,case_version,"
        "book_snapshot,projected_snapshot,pending_delta,physical_snapshot,note,correction_ref_id) "
        "values(?,?,?,?,?,?,?,?,?,?,?)",
        (
            discrepancy_id,
            event,
            actor,
            event_at,
            case_version,
            book_snapshot,
            projected_snapshot,
            pending_delta,
            physical_snapshot,
            note,
            correction_ref_id,
        ),
    )


def _create_discrepancy(
    d,
    rng: random.Random,
    *,
    duty_id: int,
    catalog_id: int,
    sys_stock: int,
    status: str,
    when: datetime,
    reporter: str,
    sequence: int,
    stock: dict[int, int],
) -> int:
    # Every case starts from a physical count that differs from book stock.
    diff = rng.choice([-3, -2, -1, 1, 2])
    if sys_stock + diff < 0:
        diff = abs(diff)
    phys_stock = sys_stock + diff
    if phys_stock < 0:
        phys_stock = 0
        diff = phys_stock - sys_stock
    reason = "Selisih hitung fisik testing"
    reported_at = iso(when)
    idem = f"TEST-DISC-{sequence:04d}"
    anchor_physical = phys_stock
    anchor_book = sys_stock
    case_version = 1
    resolved_by = None
    resolved_at = None
    resolution_reason = None
    checked_at = iso(when + timedelta(minutes=20))
    if status == "approved":
        resolved_by = "owner"
        resolved_at = checked_at
        resolution_reason = "Disetujui owner (testing)"
    elif status == "recount_required":
        resolved_by = "owner"
        resolved_at = checked_at
        resolution_reason = "Ditolak; perlu hitung ulang (testing)"
    elif status == "reconciled_without_adjustment":
        # Reject -> recount; recount matches book stock, so anchors converge.
        anchor_physical = sys_stock
        anchor_book = sys_stock
        case_version = 2
        resolved_by = "owner"
        resolved_at = iso(when + timedelta(minutes=40))
        resolution_reason = "Recount sesuai stok buku (testing)"
    cur = d.execute(
        "insert into stock_discrepancy(duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,reporter,"
        "reported_at,check_status,checker,checked_at,decision_reason,correction_ref_id,idempotency_key,"
        "catalog_id,inventory_count_id,anchor_physical,anchor_book_stock,case_version,resolved_by,resolved_at,"
        "resolution_reason,superseded_by_id) values(?,?,?,?,?,?,?,?,NULL,NULL,NULL,NULL,?,?,NULL,?,?,?,?,?,?,NULL)",
        (
            duty_id,
            sys_stock,
            phys_stock,
            diff,
            reason,
            reporter,
            reported_at,
            status,
            idem,
            catalog_id,
            anchor_physical,
            anchor_book,
            case_version,
            resolved_by,
            resolved_at,
            resolution_reason,
        ),
    )
    discrepancy_id = int(cur.lastrowid)
    movement_id = None
    if status == "approved" and diff != 0:
        if diff < 0:
            movement_type = "penyesuaian"
            movement_qty = -diff
        else:
            movement_type = "masuk"
            movement_qty = diff
        movement_id = _insert_stock_movement(
            d,
            catalog_id,
            movement_type,
            movement_qty,
            iso(when + timedelta(minutes=20)),
            "owner",
            str(discrepancy_id),
            f"Penyesuaian selisih stok (discrepancy #{discrepancy_id})",
        )
        stock[catalog_id] += diff
        d.execute(
            "update stock_discrepancy set correction_ref_id=? where id=?",
            (str(movement_id), discrepancy_id),
        )
    if status == "approved":
        _insert_discrepancy_event(
            d,
            discrepancy_id,
            "approve",
            "owner",
            iso(when + timedelta(minutes=20)),
            case_version,
            sys_stock + diff,
            sys_stock + diff,
            0,
            anchor_physical,
            resolution_reason,
            str(movement_id) if movement_id else None,
        )
    elif status == "reconciled_without_adjustment":
        _insert_discrepancy_event(
            d,
            discrepancy_id,
            "reject",
            "owner",
            iso(when + timedelta(minutes=20)),
            1,
            sys_stock,
            phys_stock,
            diff,
            phys_stock,
            "Ditolak; perlu recount (testing)",
        )
        _insert_discrepancy_event(
            d,
            discrepancy_id,
            "recount_reconciled",
            "owner",
            iso(when + timedelta(minutes=40)),
            2,
            sys_stock,
            sys_stock,
            0,
            sys_stock,
            resolution_reason,
        )
    elif status == "recount_required":
        _insert_discrepancy_event(
            d,
            discrepancy_id,
            "reject",
            "owner",
            iso(when + timedelta(minutes=20)),
            1,
            sys_stock,
            phys_stock,
            diff,
            phys_stock,
            resolution_reason,
        )
    return discrepancy_id


def _insert_sale(
    d,
    rng: random.Random,
    *,
    sale_id: str,
    duty_id: int,
    seller: str,
    when: datetime,
    items: list[dict],
    payment_method: str,
    total: int,
    stock: dict[int, int],
    replay_insert: bool,
) -> dict:
    # Payment fields follow the POS/API contract: cash_amount is the cash
    # tender and received is the total handed over; change = received - total.
    if payment_method == "Tunai":
        change = rng.choice([0, 0, 0, 1000, 2000, 5000, 10000])
        received = total + change
        cash_amount = received
        qr_amount = 0
        legacy_method = "Tunai"
    elif payment_method == "QRIS":
        cash_amount = 0
        qr_amount = total
        received = total
        legacy_method = "QRIS"
    else:
        qr_amount = int(round(total * rng.uniform(0.30, 0.60) / 500.0)) * 500
        qr_amount = max(500, min(total - 500, qr_amount))
        change = rng.choice([0, 0, 0, 1000, 2000, 5000])
        received = total + change
        cash_amount = received - qr_amount
        legacy_method = "Tunai"
    created = iso(when)
    fingerprint = _testing_fingerprint(duty_id, items, payment_method, cash_amount, qr_amount, received, seller)
    d.execute(
        "insert into sale(id,duty_id,seller,branch_id,menu,qty,method,received,created,payment_method,"
        "cash_amount,qr_amount,qr_photo_ref,status,confirmed,idempotency_key,fingerprint) "
        "values(?,?,?,'PLAJU',0,?,?,?,?,?,?,?,NULL,'aktif',1,?,?)",
        (
            sale_id,
            duty_id,
            seller,
            sum(i["qty"] for i in items),
            legacy_method,
            received,
            created,
            payment_method,
            cash_amount,
            qr_amount,
            sale_id,
            fingerprint,
        ),
    )
    for item in items:
        d.execute(
            "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal,historical_name) "
            "values(?,?,?,?,?,?)",
            (
                sale_id,
                item["catalog_id"],
                item["qty"],
                item["price"],
                item["subtotal"],
                item["name"],
            ),
        )
        pid = item["catalog_id"]
        mode = PRODUCT_BY_ID[pid][5]
        if mode == "shared_pool":
            qty = item["qty"] * PACKAGE_QTY
            _insert_stock_movement(
                d, PACKAGE_COMPONENT, "keluar", qty, created, seller, sale_id, "Penjualan paket"
            )
            stock[PACKAGE_COMPONENT] -= qty
        elif mode == "independent":
            _insert_stock_movement(
                d, pid, "keluar", item["qty"], created, seller, sale_id, "Penjualan eceran"
            )
            stock[pid] -= item["qty"]
    result = {
        "sale": {
            "id": sale_id,
            "shift_id": duty_id,
            "seller": seller,
            "created": created,
            "payment_method": payment_method,
            "cash_amount": cash_amount,
            "qr_amount": qr_amount,
            "received": received,
            "change_due": received - total,
            "subtotal": total,
            "total": total,
            "status": "aktif",
            "items": [
                {
                    "catalog_id": i["catalog_id"],
                    "name": i["name"],
                    "unit": i["unit"],
                    "stock_mode": i["stock_mode"],
                    "quantity": i["qty"],
                    "unit_price": i["price"],
                    "subtotal": i["subtotal"],
                }
                for i in items
            ],
        }
    }
    if replay_insert:
        d.execute(
            "insert into replay(id,fingerprint,result) values(?,?,?)",
            (sale_id, fingerprint, json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":"))),
        )
    return {
        "id": sale_id,
        "duty_id": duty_id,
        "created": when,
        "seller": seller,
        "payment_method": payment_method,
        "cash_amount": cash_amount,
        "qr_amount": qr_amount,
        "received": received,
        "total": total,
        "items": items,
        "fingerprint": fingerprint,
    }


def _testing_fingerprint(duty_id, items, method, cash, qr, received, seller):
    try:
        from backend.server import _sale_fingerprint

        normalized = [{"catalog_id": i["catalog_id"], "qty": i["qty"]} for i in items]
        return _sale_fingerprint(duty_id, normalized, method, cash, qr, received, True, seller, None)
    except Exception:
        payload = {
            "shift": duty_id,
            "seller": seller,
            "items": sorted((i["catalog_id"], i["qty"]) for i in items),
            "payment_method": method,
            "cash_amount": cash,
            "qr_amount": qr,
            "received": received,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _make_corrections(d, rng: random.Random, candidates: list[dict], stock: dict[int, int], count: int) -> int:
    if len(candidates) < count:
        raise SystemExit(f"Kandidat koreksi tidak cukup untuk target {count} retur/refund.")
    # Spread choices across the year.
    ordered = sorted(candidates, key=lambda s: s["created"])
    step = max(1, len(ordered) // count)
    chosen = [ordered[i * step] for i in range(count)]
    # Interleave full cancellation (batal) and partial return (retur).
    created_count = 0
    for idx, sale in enumerate(chosen):
        created_dt = sale["created"]
        ctime = created_dt + timedelta(hours=rng.randint(1, 72), minutes=rng.randint(0, 59))
        if ctime > local_dt(date(2026, 12, 31), 23, 59, 59):
            ctime = local_dt(date(2026, 12, 31), 23, 50, 0)
        act = "batal" if idx % 3 == 0 else "retur"
        items = sale["items"]
        selected: list[tuple[dict, int]] = []
        if act == "batal":
            for item in items:
                selected.append((item, item["qty"]))
            reason = "Pembatalan transaksi (testing)"
        else:
            # Partial return: choose one item, return 1 qty.
            item = items[rng.randrange(len(items))]
            if item["qty"] < 1:
                continue
            selected.append((item, 1))
            reason = "Retur pelanggan (testing)"
        refund_total = sum(item["price"] * qty for item, qty in selected)
        operation_id = f"TEST-CORR-{idx + 1:04d}"
        payload_fp = hashlib.sha256(
            f"{operation_id}|{sale['id']}|{act}|{reason}|{refund_total}".encode()
        ).hexdigest()
        cur = d.execute(
            "insert into correction(operation_id,reference_type,reference_id,reason,actor,time,"
            "act_koreksi,refund_method,refund_amount,payload_fingerprint) "
            "values(?,?,?,?,?,?,?,?,?,?)",
            (
                operation_id,
                "sale",
                sale["id"],
                reason,
                "owner",
                iso(ctime),
                act,
                "Tunai",
                refund_total,
                payload_fp,
            ),
        )
        correction_id = int(cur.lastrowid)
        for item, qty in selected:
            pid = item["catalog_id"]
            mode = PRODUCT_BY_ID[pid][5]
            movement_id = None
            if mode == "independent":
                movement_id = _insert_stock_movement(
                    d,
                    pid,
                    "masuk",
                    qty,
                    iso(ctime),
                    "owner",
                    str(correction_id),
                    f"Koreksi stok (correction #{correction_id})",
                )
                stock[pid] += qty
            refund_amount = item["price"] * qty
            d.execute(
                "insert into correction_item(correction_id,sale_id,catalog_id,qty,refund_method,"
                "refund_amount,stock_movement_id,direction,created_at) values(?,?,?,?,?,?,?,?,?)",
                (
                    correction_id,
                    sale["id"],
                    pid,
                    qty,
                    "Tunai",
                    refund_amount,
                    movement_id,
                    None,
                    iso(ctime),
                ),
            )
        if act == "batal":
            d.execute("update sale set status='batal' where id=?", (sale["id"],))
        created_count += 1
    return created_count


def _create_qris_evidence(d, rng: random.Random, qris_sales: list[dict], photos_dir: Path) -> int:
    if not qris_sales:
        return 0
    ordered = sorted(qris_sales, key=lambda s: s["created"])
    target = min(80, len(ordered))
    step = max(1, len(ordered) // target)
    selected = [ordered[i * step] for i in range(target)]
    count = 0
    for sale in selected:
        filename = f"testing-qris-{sale['id']}.jpg"
        path = photos_dir / filename
        color = (60 + (count * 7) % 100, 40 + (count * 11) % 100, 90 + (count * 13) % 100)
        _make_jpg(path, sale["id"], sale["total"], sale["created"].strftime("%Y-%m-%d %H:%M"), color)
        data = path.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        photo_ref = f"photo/{filename}"
        uploaded = sale["created"] + timedelta(minutes=5)
        review = rng.choices(["menunggu", "disetujui", "ditolak"], weights=[50, 30, 20])[0]
        reviewed_by = None
        reviewed_at = None
        if review in ("disetujui", "ditolak"):
            reviewed_by = "owner"
            reviewed_at = iso(uploaded + timedelta(hours=2))
        d.execute(
            "insert into qr_payment_evidence(sale_id,photo_ref,original_name,content_type,size_bytes,"
            "sha256,uploaded_by,uploaded_at,review_status,reviewed_by,reviewed_at) "
            "values(?,?,?,?,?,?,?,?,?,?,?)",
            (
                sale["id"],
                photo_ref,
                filename,
                "image/jpeg",
                len(data),
                sha,
                sale["seller"],
                iso(uploaded),
                review,
                reviewed_by,
                reviewed_at,
            ),
        )
        d.execute("update sale set qr_photo_ref=? where id=?", (photo_ref, sale["id"]))
        # Update replay fingerprint with qr_photo_ref included.
        try:
            from backend.server import _sale_fingerprint

            fp = _sale_fingerprint(
                sale["duty_id"],
                [{"catalog_id": i["catalog_id"], "qty": i["qty"]} for i in sale["items"]],
                sale["payment_method"],
                sale["cash_amount"] if "cash_amount" in sale else (0 if sale["payment_method"] == "QRIS" else sale["total"]),
                sale["qr_amount"] if "qr_amount" in sale else (sale["total"] if sale["payment_method"] == "QRIS" else 0),
                sale["received"] if "received" in sale else sale["total"],
                True,
                sale["seller"],
                photo_ref,
            )
            d.execute("update replay set fingerprint=? where id=?", (fp, sale["id"]))
            d.execute("update sale set fingerprint=? where id=?", (fp, sale["id"]))
        except Exception:
            pass
        count += 1
    return count


def _create_qris_reconciliations(d, rng: random.Random) -> tuple[int, int]:
    """Create one header per month (F6 contract) and 10 audit events per month."""
    headers = 0
    events = 0
    for month in range(1, 13):
        month_start = date(2026, month, 1)
        next_month = date(2027, 1, 1) if month == 12 else date(2026, month + 1, 1)
        last_day = (next_month - timedelta(days=1)).day
        start_utc = local_dt(month_start, 0, 0, 0).astimezone(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
        event_days = [3, 6, 9, 12, 15, 18, 21, 24, 27, last_day]
        final_diff = 0 if month % 2 == 1 else rng.choice([-5000, -2000, -1000, 1000, 2000, 5000])
        month_events = []
        for j, day in enumerate(event_days):
            when = local_dt(date(2026, month, day), 20, 0, 0)
            end_utc = local_dt(date(2026, month, day) + timedelta(days=1), 0, 0, 0).astimezone(
                timezone.utc
            ).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
            pos_total = int(
                d.execute(
                    "select coalesce(sum(qr_amount),0) from sale "
                    "where julianday(created) >= julianday(?) and julianday(created) < julianday(?)",
                    (start_utc, end_utc),
                ).fetchone()[0]
            )
            difference = final_diff if j == len(event_days) - 1 else rng.choice(
                [0, 0, 0, 1000, -1000, 2000, -2000, 5000, -5000]
            )
            merchant = max(0, pos_total - difference)
            actual_diff = pos_total - merchant
            month_events.append(
                {
                    "when": when,
                    "pos": pos_total,
                    "merchant": merchant,
                    "diff": actual_diff,
                    "note": f"Rekonsiliasi testing {j + 1}/10",
                }
            )
        first = month_events[0]
        last = month_events[-1]
        cur = d.execute(
            "insert into qr_reconciliation(branch_id,period,pos_qr_total,merchant_qr_total,difference,"
            "note,created_by,created_at,updated_by,updated_at) values('PLAJU',?,?,?,?,?,?,?,?,?)",
            (
                f"2026-{month:02d}",
                last["pos"],
                last["merchant"],
                last["diff"],
                f"Rekonsiliasi bulanan testing {month:02d}",
                "owner",
                iso(first["when"]),
                "owner",
                iso(last["when"]),
            ),
        )
        rid = int(cur.lastrowid)
        headers += 1
        for j, event in enumerate(month_events):
            d.execute(
                "insert into qr_reconciliation_event(reconciliation_id,action,actor,event_at,"
                "pos_qr_total,merchant_qr_total,difference,note) values(?,?,?,?,?,?,?,?)",
                (
                    rid,
                    "add" if j == 0 else "update",
                    "owner",
                    iso(event["when"]),
                    event["pos"],
                    event["merchant"],
                    event["diff"],
                    event["note"],
                ),
            )
            events += 1
    return headers, events


def _create_rejected_attempts(d, rng: random.Random) -> int:
    count = 0
    for i in range(12):
        when = local_dt(date(2026, 1 + (i % 12), 10 + i), 12, 30, 0)
        key = f"TEST-REJECT-{i + 1:04d}"
        fingerprint = hashlib.sha256(key.encode()).hexdigest()
        d.execute(
            "insert into rejected_uuid(idempotency_key,fingerprint,owner,rejection_status,error_code,rejected_at) "
            "values(?,?,?,?,?,?)",
            (
                key,
                fingerprint,
                "kasir",
                "definitive_rejection",
                rng.choice(["INSUFFICIENT_STOCK", "INVALID_SHIFT", "PRICE_CHANGED"]),
                iso(when),
            ),
        )
        count += 1
    return count


def _create_backup_link(db: Path) -> str:
    backups = db.parent / "backups"
    link = db.parent / "backup"
    try:
        _remove_path(link) if link.exists() or link.is_symlink() else None
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(backups)],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            return "junction"
        # Fallback: copy snapshots into backup directory.
        link.mkdir(parents=True, exist_ok=True)
        for item in backups.iterdir():
            if item.is_file():
                shutil.copy2(item, link / item.name)
            elif item.is_dir():
                target = link / item.name
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(item, target)
        return "copy"
    except Exception:
        return "failed"


def seed(db: Path, rng: random.Random, force: bool, password: str, *, correction_count: int = 48) -> dict:
    if correction_count < 1:
        raise ValueError("Jumlah koreksi harus positif.")
    os.environ["CIHUY_DEV_MODE"] = "false"
    os.environ["CIHUY_TEST_MODE"] = "false"

    from backend import f6, schema
    from backend.database import connect_validated

    _prepare_dirs(db, force)
    photos_dir = db.parent / "product_photos"
    qris_dir = db.parent / "photos"

    schema.initialize_database(db, schema_version=7)
    with closing(connect_validated(db)) as d, d:

        d.execute(
            "insert or ignore into branch(id,name,is_active) values('PLAJU','Dimsum Mentai Cihuy Plaju',1)"
        )
        d.execute("insert or ignore into site(branch_id) values('PLAJU')")
        for category in ("Dimsum", "Minuman", "Lainnya"):
            d.execute(
                "insert or ignore into product_category(name,is_active) values(?,1)", (category,)
            )
        categories = {
            row["name"]: int(row["id"])
            for row in d.execute("select id,name from product_category")
        }
        _account_insert(d, rng, "owner", "owner", password)
        _account_insert(d, rng, "kasir", "kasir", password)
        _insert_catalog(d, rng, categories, photos_dir)

        stock = dict(INITIAL_STOCK)
        opening_time = "2026-01-01T00:00:00+07:00"
        for cid, qty in INITIAL_STOCK.items():
            _insert_stock_movement(d, cid, "awal", qty, opening_time, "sistem", None, "Stok awal testing 2026")

        # Precompute resolved discrepancy schedule.
        resolved_statuses = _discrepancy_status_plan(rng)
        resolved_days = {}
        for idx, status in enumerate(resolved_statuses):
            day_index = 14 + idx * 12  # Jan 15 .. Dec 5
            day = date(2026, 1, 1) + timedelta(days=day_index)
            resolved_days[(day, "Pagi")] = status
        active_schedule = {
            (date(2026, 12, 31), "Sore"): [
                ("pending", 6),
                ("pending", 7),
                ("recount_required", 8),
                ("pending", 14),
            ]
        }

        deliveries_count = 0
        shifts_count = 0
        sales_count = 0
        sale_counter = 0
        correction_candidates: list[dict] = []
        qris_sales: list[dict] = []
        active_discrepancies: dict[int, int] = {}
        discrepancy_sequence = 0
        total_days = 365
        builder = "2026 open"

        for day_index in range(total_days):
            day = date(2026, 1, 1) + timedelta(days=day_index)
            is_weekend = day.weekday() >= 4
            delivery_today = (day_index % 2 == 0)
            for slot in ("Pagi", "Sore"):
                shifts_count += 1
                user = "kasir"
                start_time = local_dt(day, 8, 0, 0) if slot == "Pagi" else local_dt(day, 15, 0, 0)
                end_time = local_dt(day, 14, 45, 0) if slot == "Pagi" else local_dt(day, 21, 0, 0)
                shared_open = stock[PACKAGE_COMPONENT]
                float_cash = rng.choice([150000, 200000, 250000])
                cur = d.execute(
                    "insert into duty(user,slot,opened,sys_open,phys_open,float_cash,closed,sys_close,phys_close,"
                    "expenses,deposit,branch_id,cash_diff_reason) values(?,?,?,?,?,?,NULL,NULL,NULL,NULL,NULL,'PLAJU',NULL)",
                    (user, slot, iso(start_time), shared_open, shared_open, float_cash),
                )
                duty_id = int(cur.lastrowid)
                for cid in TRACKED_IDS:
                    d.execute(
                        "insert into duty_inventory_count(duty_id,catalog_id,stage,system_quantity,"
                        "physical_quantity,difference,counted_by,counted_at) values(?,?,'open',?,?,0,?,?)",
                        (duty_id, cid, stock[cid], stock[cid], user, iso(start_time)),
                    )

                if delivery_today and slot == "Pagi":
                    delivery_index = day_index // 2 + 1
                    delivery_time = start_time + timedelta(minutes=15)
                    items = _select_delivery_items(rng, stock, day, delivery_index)
                    _record_delivery(d, duty_id, user, day, iso(delivery_time), items, stock)
                    deliveries_count += 1

                n_sales = rng.randint(4, 7) if not is_weekend else rng.randint(5, 8)
                if slot == "Sore":
                    n_sales = max(2, n_sales - rng.randint(0, 1))
                sale_times = sorted(
                    start_time + timedelta(minutes=rng.randint(35, 330))
                    for _ in range(n_sales)
                )
                shift_cash_sales = 0
                for sale_time in sale_times:
                    # Build available product pool.
                    available: list[int] = []
                    for pid in SELLABLE_IDS:
                        mode = PRODUCT_BY_ID[pid][5]
                        if mode == "shared_pool":
                            units = stock[PACKAGE_COMPONENT] // PACKAGE_QTY
                            if units >= 1:
                                available.append(pid)
                        elif mode == "independent":
                            delta = active_discrepancies.get(pid, 0)
                            units = max(0, stock[pid] + min(0, delta))
                            if units >= 1:
                                available.append(pid)
                        else:
                            available.append(pid)
                    if not available:
                        continue
                    chosen_ids: list[int] = []
                    attempts = 0
                    wanted = rng.randint(1, 3)
                    while len(chosen_ids) < wanted and attempts < 12:
                        attempts += 1
                        weighted = [(pid, PRODUCT_WEIGHTS.get(pid, 1)) for pid in available if pid not in chosen_ids]
                        if not weighted:
                            break
                        total_w = sum(w for _, w in weighted)
                        pick = rng.uniform(0, total_w)
                        acc = 0.0
                        selected_pid = weighted[-1][0]
                        for pid, w in weighted:
                            acc += w
                            if pick <= acc:
                                selected_pid = pid
                                break
                        chosen_ids.append(selected_pid)
                    items = []
                    for pid in chosen_ids:
                        mode = PRODUCT_BY_ID[pid][5]
                        if mode == "shared_pool":
                            units = stock[PACKAGE_COMPONENT] // PACKAGE_QTY
                            max_qty = min(2, units)
                        elif mode == "independent":
                            delta = active_discrepancies.get(pid, 0)
                            max_qty = min(3, max(0, stock[pid] + min(0, delta)))
                        else:
                            max_qty = 3
                        if max_qty < 1:
                            continue
                        qty = rng.randint(1, max_qty)
                        price = price_for(pid, day)
                        _, name, _, _, unit, _, _, _, _, _ = PRODUCT_BY_ID[pid]
                        items.append(
                            {
                                "catalog_id": pid,
                                "qty": qty,
                                "price": price,
                                "subtotal": price * qty,
                                "name": name,
                                "unit": unit,
                                "stock_mode": mode,
                            }
                        )
                    if not items:
                        continue
                    total = sum(i["subtotal"] for i in items)
                    payment_method = rng.choices(
                        ["Tunai", "QRIS", "Kombinasi"], weights=[48, 34, 18]
                    )[0]
                    sale_counter += 1
                    sale_id = f"TEST-{sale_time.strftime('%Y%m%d')}-{sale_counter:05d}"
                    sale = _insert_sale(
                        d,
                        rng,
                        sale_id=sale_id,
                        duty_id=duty_id,
                        seller=user,
                        when=sale_time,
                        items=items,
                        payment_method=payment_method,
                        total=total,
                        stock=stock,
                        replay_insert=True,
                    )
                    sales_count += 1
                    shift_cash_sales += int(sale["total"]) - int(sale["qr_amount"])
                    if payment_method == "QRIS":
                        qris_sales.append(sale)
                    if payment_method == "Tunai" and all(
                        PRODUCT_BY_ID[i["catalog_id"]][5] in ("independent", "untracked")
                        for i in items
                    ):
                        correction_candidates.append(
                            {
                                "id": sale_id,
                                "created": sale_time,
                                "items": items,
                                "total": total,
                            }
                        )

                # Close audit counts for every independent stock holder (PRD AC-EXT-09).
                close_system = {cid: stock[cid] for cid in TRACKED_IDS}
                close_count_ids: dict[int, int] = {}
                for cid in TRACKED_IDS:
                    count_cur = d.execute(
                        "insert into duty_inventory_count(duty_id,catalog_id,stage,system_quantity,"
                        "physical_quantity,difference,counted_by,counted_at) values(?,?,'close',?,?,0,?,?)",
                        (duty_id, cid, close_system[cid], close_system[cid], user, iso(end_time)),
                    )
                    close_count_ids[cid] = int(count_cur.lastrowid)

                # Discrepancy handling (actual F5 lifecycle and audit events).
                created_discrepancies: list[tuple[int, int, int, int, int]] = []

                def _make_case(catalog_id: int, status: str) -> None:
                    nonlocal discrepancy_sequence
                    discrepancy_sequence += 1
                    disc_id = _create_discrepancy(
                        d,
                        rng,
                        duty_id=duty_id,
                        catalog_id=catalog_id,
                        sys_stock=close_system[catalog_id],
                        status=status,
                        when=end_time,
                        reporter=user,
                        sequence=discrepancy_sequence,
                        stock=stock,
                    )
                    row = d.execute(
                        "select catalog_id,sys_stock_at_audit,phys_stock_at_audit,diff "
                        "from stock_discrepancy where id=?",
                        (disc_id,),
                    ).fetchone()
                    cid_row = int(row[0])
                    sys_s, phys_s, diff = int(row[1]), int(row[2]), int(row[3])
                    created_discrepancies.append((disc_id, cid_row, sys_s, phys_s, diff))
                    count_id = close_count_ids[cid_row]
                    d.execute(
                        "update duty_inventory_count set system_quantity=?,physical_quantity=?,difference=? where id=?",
                        (sys_s, phys_s, diff, count_id),
                    )
                    d.execute(
                        "update stock_discrepancy set inventory_count_id=? where id=?",
                        (count_id, disc_id),
                    )

                if (day, slot) in resolved_days:
                    chosen_catalog = rng.choice([5, 6, 7, 8, 14])
                    if stock[chosen_catalog] >= 5:
                        _make_case(chosen_catalog, resolved_days[(day, slot)])
                for active_status, active_catalog in active_schedule.get((day, slot), []):
                    _make_case(int(active_catalog), active_status)

                sys_close_shared = close_system[PACKAGE_COMPONENT]
                phys_close_shared = close_system[PACKAGE_COMPONENT]
                for _disc_id, cid, _sys_s, _phys_s, diff in created_discrepancies:
                    if cid == PACKAGE_COMPONENT:
                        phys_close_shared = sys_close_shared + diff

                expenses = rng.choice([0, 0, 0, 5000, 10000, 15000, 20000])
                expected_cash = float_cash + shift_cash_sales - expenses
                d.execute(
                    "update duty set closed=?,sys_close=?,phys_close=?,expenses=?,deposit=? "
                    "where id=? and closed is null",
                    (
                        iso(end_time),
                        sys_close_shared,
                        phys_close_shared,
                        expenses,
                        expected_cash,
                        duty_id,
                    ),
                )

        corrections_count = _make_corrections(d, rng, correction_candidates, stock, correction_count)
        qris_evidence_count = _create_qris_evidence(d, rng, qris_sales, qris_dir)
        recon_headers, recon_events = _create_qris_reconciliations(d, rng)
        rejected_count = _create_rejected_attempts(d, rng)

        d.commit()

    # Re-run schema validation after all inserts.
    schema.initialize_database(db, schema_version=7)

    # Create 3 real backup snapshots in backups/ (validated by f6.backup_database).
    backups_dir = db.parent / "backups"
    backups = []
    for _ in range(3):
        backups.append(f6.backup_database(str(db), str(backups_dir), "owner"))
    link_mode = _create_backup_link(db)

    return {
        "db": str(db),
        "shifts": shifts_count,
        "sales": sales_count,
        "deliveries": deliveries_count,
        "corrections": corrections_count,
        "discrepancies": discrepancy_sequence,
        "qris_evidence": qris_evidence_count,
        "qris_reconciliations": recon_headers,
        "qris_reconciliation_events": recon_events,
        "rejected_uuid": rejected_count,
        "backups": [
            {
                "backup_path": b["backup_path"],
                "manifest_path": b["manifest_path"],
                "integrity_check": b["integrity_check"],
                "foreign_key_check": b["foreign_key_check"],
                "photos_copied": b["photos_copied"],
                "product_photos_copied": b["product_photos_copied"],
            }
            for b in backups
        ],
        "backup_link": link_mode,
        "ending_stock": stock,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed full-year 2026 manual-testing database")
    parser.add_argument("--db", default=str(TESTING_ROOT / "cihuy-testing-2026.sqlite"))
    parser.add_argument("--seed", type=int, default=RANDOM_SEED)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--reset-passwords", action="store_true")
    args = parser.parse_args()

    db = _resolve_testing_db(args.db)
    if args.reset_passwords:
        if args.force:
            raise SystemExit("--reset-passwords tidak boleh digabung dengan --force.")
        if not db.exists():
            raise SystemExit(f"Database testing tidak ada: {db}. Jalankan seeding dulu.")
        password = _resolve_password(db)
        _reset_passwords(db, password)
        print("Password owner/kasir diuji diperbarui; data database tidak dihapus.")
        return
    if db.exists() and not args.force:
        raise SystemExit(
            f"Database testing sudah ada: {db}. Gunakan --force untuk membuat ulang."
        )
    if db.exists() and args.force:
        # Remove DB and WAL sidecars only; photo/backup dirs are rebuilt by seed.
        for suffix in ("", "-wal", "-shm", "-journal"):
            p = Path(str(db) + suffix)
            if p.exists():
                p.unlink()
    db.parent.mkdir(parents=True, exist_ok=True)
    password = _resolve_password(db)
    rng = random.Random(args.seed)
    summary = seed(db, rng, args.force, password)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
