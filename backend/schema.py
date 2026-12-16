"""Schema initialization for the web development database.

Initializes an isolated SQLite database from the approved SQL asset definitions
(migration_v4.py logic adapted for the web backend). Only schema preparation
required for F1 authentication and session management is applied:

* catalog, cashier, session, duty, sale, sale_item, stock_movement,
  delivery, replay, rejected_uuid, correction, qr_reconciliation,
  central_migration_v4, central_migration_sale,
  delivery_reference_counter, delivery_reference_allocation,
  delivery_reference_marker
* Views: stock, receipt, summary
* Triggers: one_open, check_stock_non_negative, check_sale_item_active,
  revoke_inactive_cashier, snapshot_sale_item_name
* Schema version marker: user_version=5 (v4.1 stock_discrepancy + revisi F3/R02
  duty.cash_diff_reason bertanda duty_f3_r02_marker revision 1 + revisi
  F3-ENH01 nomor kiriman otomatis bertanda delivery_reference_marker revision 1)

Migrasi penolakan definitif (v4.2) dicadangkan sebagai versi teknis 6 untuk
F4 dan TIDAK diterapkan di sini; user_version tetap 5 selama F3.

Synthetic fixtures only — no operational data is copied.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections import defaultdict, deque
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .database import connect_validated, resolve_database_path

ASSETS_DIR = Path(__file__).resolve().parents[1] / "backend" / "schema_assets"

# Revisi F3 (R02) di dalam user_version 5: kolom alasan selisih kas pada duty.
# Marker eksplisit membedakan v5 lama (pra-R02, tanpa kolom) dari v5 kini,
# sehingga migrasi aditif dapat idempoten tanpa menyamarkan perubahan sebagai
# Versi teknis 6 tetap dicadangkan untuk rejected_uuid F4 (v4.2).
F3_R02_REVISION = 1
# Revisi F3-ENH01 di dalam user_version 5: alokasi nomor kiriman otomatis.
# Marker eksplisit membedakan v5 tanpa alokasi dari v5 kini. Versi 6 tetap F4.
F3_ENH01_REVISION = 1
# Revisi F3-EXT di dalam user_version 5: fondasi migrasi EXT (infrastructure
# saja pada tahap ini; belum ada migrasi yang diaktifkan). Marker eksplisit
# membedakan database yang sudah bermigrasi EXT dari yang belum. Versi 6 F4.
F3_EXT_REVISION = 1
_ONE_OPEN_SQL = (
    "CREATE TRIGGER one_open BEFORE INSERT ON duty "
    "WHEN EXISTS(SELECT 1 FROM duty WHERE closed IS NULL) "
    "BEGIN SELECT RAISE(ABORT,'Masih ada shift aktif'); END"
)
_DELIVERY_GUARD_SQL = (
    "CREATE TRIGGER delivery_guard BEFORE INSERT ON delivery "
    "WHEN NOT EXISTS (SELECT 1 FROM duty WHERE id=NEW.duty_id AND user=NEW.receiver AND closed IS NULL) "
    "BEGIN SELECT RAISE(ABORT,'Shift kasir tidak aktif'); END"
)


def _normalize_sql(sql):
    return " ".join((sql or "").strip().rstrip(";").lower().split())


def _f3_r02_marker_revision(d):
    """None bila marker F3 belum ada; selain itu revision tersimpan."""
    exists = scalar(
        d,
        "select count(*) from sqlite_master where type='table' and name='duty_f3_r02_marker'",
    )
    if not exists:
        return None
    rows = d.execute("select revision from duty_f3_r02_marker").fetchall()
    if len(rows) != 1:
        raise MigrationError("duty_f3_r02_marker revision tidak valid")
    return rows[0][0]


def _delivery_reference_marker_revision(d):
    """None bila marker ENH01 belum ada; selain itu revision tersimpan."""
    exists = scalar(
        d,
        "select count(*) from sqlite_master where type='table' and name='delivery_reference_marker'",
    )
    if not exists:
        return None
    rows = d.execute("select revision from delivery_reference_marker").fetchall()
    if len(rows) != 1:
        raise MigrationError("delivery_reference_marker revision tidak valid")
    return rows[0][0]


def _f3_ext_marker_revision(d):
    """Revision f3_ext_marker, atau None bila EXT belum diterapkan.

    Lifecycle empat kondisi (implementation plan §3/§3.2): tabel absen ATAU
    tabel ada-tapi-kosong berarti EXT belum diterapkan (None); tepat satu
    baris revision=1 berarti EXT telah diterapkan (1); revision tak dikenal
    atau jumlah baris bukan 0/1 -> MigrationError (fail closed). Berbeda dari
    pembaca marker R02/ENH01 di atas, tabel kosong di sini diterjemahkan
    sebagai None (belum diterapkan), bukan error. Read-only: tidak membuat tabel,
    tidak memperbaiki marker, tidak menulis apa pun.
    """
    exists = scalar(
        d,
        "select count(*) from sqlite_master where type='table' and name='f3_ext_marker'",
    )
    if not exists:
        return None
    rows = d.execute("select revision from f3_ext_marker").fetchall()
    if len(rows) == 0:
        return None
    if len(rows) != 1:
        raise MigrationError("f3_ext_marker revision tidak valid")
    if rows[0][0] != F3_EXT_REVISION:
        raise MigrationError("Unknown F3 EXT marker revision")
    return rows[0][0]


def _preflight_f3_ext(d):
    """Pre-migration validation F3-EXT (implementation plan §5 langkah 0).

    Read-only. Bila marker EXT revision 1 sudah ada, pemeriksaan legacy
    dilewati (validator EXT menangani). Bila tabel stock_discrepancy belum
    ada, lulus vakum. Bila tabel ada, setiap check_status harus legacy
    (pending/approved/rejected); status EXT atau ilegal lain tanpa marker
    revision 1 -> MigrationError sebelum perubahan schema/data apa pun.
    """
    if _f3_ext_marker_revision(d) is not None:
        return
    exists = scalar(
        d,
        "select count(*) from sqlite_master where type='table' and name='stock_discrepancy'",
    )
    if not exists:
        return
    cols = {r[1] for r in d.execute("pragma table_info(stock_discrepancy)")}
    if "check_status" not in cols:
        raise MigrationError("stock_discrepancy check_status missing (preflight F3-EXT)")
    bad = d.execute(
        "select count(*) from stock_discrepancy "
        "where check_status not in ('pending','approved','rejected')"
    ).fetchone()[0]
    if bad:
        raise MigrationError(
            "F3-EXT preflight: status discrepancy non-legacy tanpa f3_ext_marker revision 1"
        )

CENTRAL = (
    "CREATE TABLE session(digest TEXT PRIMARY KEY,user TEXT NOT NULL REFERENCES cashier(user),expires INTEGER NOT NULL)",
    "CREATE TABLE replay(id TEXT PRIMARY KEY REFERENCES sale(id),fingerprint TEXT NOT NULL,result TEXT NOT NULL)",
    "CREATE TABLE site(branch_id TEXT PRIMARY KEY)",
    "INSERT INTO site VALUES('PLAJU')",
)

DELIVERY_REASONS = (
    "Stok masuk saat buka shift",
    "Stok masuk kiriman",
    "Stok masuk kiriman (migrasi v2->v3)",
    "Stok masuk kiriman (migrasi v2→v3)",
)
SALE_REASONS = (
    "Penjualan paket",
    "Penjualan paket (migrasi v2->v3)",
    "Penjualan paket (migrasi v2→v3)",
)


def asset(d, assets, name, skip=lambda stmt: False):
    """Execute SQL statements from an asset file, split on '-- #' delimiters.

    Trigger bodies are never split on ';' — they are delimited by '-- #'.
    """
    for chunk in (assets / (name + ".sql")).read_text(encoding="utf8").split("-- #"):
        stmt = "\n".join(
            line for line in chunk.splitlines() if not line.lstrip().startswith("--")
        ).strip()
        if stmt and not skip(stmt):
            d.execute(stmt)


def scalar(d, sql, args=()):
    return d.execute(sql, args).fetchone()[0]


def stock(d):
    rows = d.execute("select remaining from stock").fetchall()
    if len(rows) != 1 or type(rows[0][0]) != int:
        raise MigrationError("Unexpected stock view")
    return rows[0][0]


class MigrationError(ValueError):
    """Cutover blocked; no part of the upgrade has been committed."""


def legacy_layers(d, assets, version):
    """Apply legacy schema layers v0-v2 from SQL assets."""
    if version == 0:
        asset(d, assets, "ledger")
        asset(
            d,
            assets,
            "shift",
            lambda s: s.startswith(
                (
                    "ALTER TABLE sale ADD COLUMN payment_method",
                    "ALTER TABLE sale ADD COLUMN cash_amount",
                    "ALTER TABLE sale ADD COLUMN qr_amount",
                    "ALTER TABLE sale ADD COLUMN status",
                    "CREATE VIEW summary",
                )
            ),
        )
        for stmt in CENTRAL:
            d.execute(stmt)
    if version <= 1:
        asset(d, assets, "delivery")
    initial_balance = stock(d)
    asset(d, assets, "mvp", lambda s: s.startswith("PRAGMA user_version"))
    return initial_balance


def upgrade(d, assets):
    """Run the full schema upgrade to version 4 inside a transaction.

    Transactional: all changes commit together or roll back together.
    Foreign keys enforced. Integrity verified before stamping user_version=4.
    """
    with d:
        d.execute("BEGIN IMMEDIATE")
        version = scalar(d, "pragma user_version")
        # Preflight F3-EXT: satu titik bersama ketiga jalur, sebelum dispatch
        # dan sebelum _apply_* mana pun mengubah schema/data (plan §5 langkah 0).
        _preflight_f3_ext(d)
        if version == 5:
            revision = _f3_r02_marker_revision(d)
            if revision is None:
                # v5 lama pra-R02: terapkan revisi F3 secara aditif + atomik.
                _apply_f3_r02(d)
            elif revision != F3_R02_REVISION:
                raise MigrationError("Unknown F3 R02 marker revision")
            enh01_revision = _delivery_reference_marker_revision(d)
            if enh01_revision is None:
                # v5 pra-ENH01: terapkan revisi nomor kiriman secara aditif + atomik.
                _apply_f3_enh01(d)
            elif enh01_revision != F3_ENH01_REVISION:
                raise MigrationError("Unknown F3 ENH01 marker revision")
            _validate_v5(d)
            return  # user_version tetap 5; F4 berikutnya memakai versi 6.
        if version not in range(5):
            raise MigrationError(f"Unsupported central schema version {version}")
        if version == 4 and scalar(
            d, "select count(*) from sqlite_master where type='table' and name='central_migration_v4'"
        ):
            if d.execute("select revision from central_migration_v4").fetchall()[0][0] != 1:
                raise MigrationError("Unknown central migration revision")
            try:
                d.execute("alter table catalog add column photo_ref text")
            except sqlite3.OperationalError as exc:
                msg = str(exc).lower()
                if "duplicate column" not in msg and "already exists" not in msg:
                    raise
            # v4.1 — stok selisih (discrepancy), disiapkan sebelum F3.
            # Tidak merusak data historis; hanya menambahkan tabel pencatatan.
            _apply_v41(d)
            _apply_f3_r02(d)
            _apply_f3_enh01(d)
            _validate_v5(d)
            d.execute("pragma user_version=5")
            return
        expected = legacy_layers(d, assets, version) if version <= 2 else None
        opening = d.execute(
            "select quantity from stock_movement where type='awal' and branch_id='PLAJU' and catalog_id=5"
        ).fetchall()
        if [r[0] for r in opening] != [75]:
            raise MigrationError("Opening stock cannot be verified")
        d.execute("drop trigger if exists check_stock_non_negative")
        d.execute("drop trigger if exists check_sale_item_active")
        d.execute(
            """create table central_migration_sale(sale_id text primary key references sale(id),price_source text not null,
                     raw_method text,raw_cash integer,raw_qr integer,raw_price integer,raw_subtotal integer,raw_out_quantity integer)"""
        )
        deliveries(d)
        for s in d.execute("select * from sale order by rowid").fetchall():
            sale(d, s)
        for stmt in OBJECTS:
            d.execute(stmt)
        remaining = stock(d)
        if remaining < 0 or (expected is not None and expected != remaining):
            raise MigrationError(
                f"Stock verification failed: expected {expected}, found {remaining}"
            )
        if scalar(d, "select count(*) from receipt") != scalar(
            d, "select count(*) from sale"
        ):
            raise MigrationError("Receipt count mismatch")
        if d.execute("pragma foreign_key_check").fetchone() or scalar(
            d, "pragma integrity_check"
        ) != "ok":
            raise MigrationError("Database integrity verification failed")
        try:
            d.execute("alter table catalog add column photo_ref text")
        except sqlite3.OperationalError:
            pass
        d.execute("create table central_migration_v4(revision integer primary key, source_version integer not null)")
        d.execute("insert into central_migration_v4 values(1,?)", (version,))
        # v4.1 — stok selisih (discrepancy), disiapkan sebelum F3.
        _apply_v41(d)
        _apply_f3_r02(d)
        _apply_f3_enh01(d)
        _validate_v5(d)
        d.execute("pragma user_version=5")


def _apply_f3_r02(d):
    """Revisi F3/R02 (di dalam v5): alasan selisih kas pada duty.

    Aditif dan idempoten: menambah duty.cash_diff_reason TEXT nullable bila
    belum ada (nilai historis tetap NULL), menormalkan trigger penjaga shift
    one_open/delivery_guard ke bentuk kanonis, membuat ulang view summary
    agar kolom baru terproyeksi, lalu mencatat marker revision 1. Tidak
    mengubah data duty/sale/stok yang sudah ada. Transaksional oleh pemanggil
    (upgrade memakai BEGIN IMMEDIATE), jadi kegagalan di tengah rollback utuh.
    Versi teknis tetap 5; F4 (rejected_uuid/v4.2) berikutnya naik ke 6.
    """
    duty_cols = {r[1] for r in d.execute("pragma table_info(duty)")}
    if "cash_diff_reason" not in duty_cols:
        d.execute("alter table duty add column cash_diff_reason text")
    d.execute("drop trigger if exists one_open")
    d.execute(_ONE_OPEN_SQL)
    d.execute("drop trigger if exists delivery_guard")
    d.execute(_DELIVERY_GUARD_SQL)
    d.execute("drop view if exists summary")
    d.execute(
        """CREATE VIEW summary AS SELECT v.*,float_cash+cash_sales-coalesce(expenses,0) expected FROM (
           SELECT d.*,coalesce(sum(s.cash_amount),0) cash_sales,coalesce(sum(s.qr_amount),0) qr_sales
           FROM duty d LEFT JOIN sale s ON s.duty_id=d.id AND s.status='aktif' GROUP BY d.id) v"""
    )
    d.execute(
        "create table if not exists duty_f3_r02_marker(revision integer primary key check(revision=1))"
    )
    d.execute("insert or ignore into duty_f3_r02_marker values(1)")


def _apply_f3_enh01(d):
    """Revisi F3-ENH01 (di dalam v5): alokasi nomor kiriman otomatis.

    Aditif dan idempoten: membuat counter dan tabel alokasi nomor kiriman
    KRM-DDMMYYYY-NN per branch/tanggal bisnis, lalu mencatat marker revision 1.
    Record kiriman manual historis dan referensi internal @open tidak diubah
    dan tidak diikutkan dalam penomoran KRM. Transaksional oleh pemanggil
    (upgrade memakai BEGIN IMMEDIATE). Versi teknis tetap 5; F4 memakai 6.
    """
    d.execute(
        """create table if not exists delivery_reference_counter(
            branch_id text not null,
            business_date text not null,
            next_seq integer not null check(next_seq >= 1),
            primary key(branch_id, business_date)
        )"""
    )
    d.execute(
        """create table if not exists delivery_reference_allocation(
            operation_id text primary key,
            branch_id text not null,
            business_date text not null,
            seq integer not null check(seq >= 1),
            reference text not null unique,
            operator text not null references cashier(user),
            shift_id integer not null references duty(id),
            created_at text not null default current_timestamp,
            consumed_at text,
            unique(branch_id, business_date, seq)
        )"""
    )
    d.execute(
        "create table if not exists delivery_reference_marker(revision integer primary key check(revision=1))"
    )
    d.execute("insert or ignore into delivery_reference_marker values(1)")


def _validate_v5(d):
    """Validate required v5 objects and discrepancy invariants (AUD-13).

    Runs even when user_version is already 5 so a malformed/incomplete
    schema is detected instead of silently accepted. Read-only; preserves data.
    """
    # Routing F3-EXT (migration infrastructure): tanpa marker revision 1
    # (tabel absen/kosong) validasi legacy di bawah berjalan persis seperti
    # sebelumnya. Marker revision 1 tidak pernah dianggap valid pada tahap
    # ini: validator EXT penuh belum tersedia -> fail closed, tanpa fallback
    # diam-diam ke validasi legacy. Marker invalid melempar error di reader.
    if _f3_ext_marker_revision(d) is not None:
        raise MigrationError(
            "F3-EXT marker revision 1 terdeteksi tetapi validator EXT belum "
            "tersedia; aktivasi migrasi F3-EXT belum diizinkan pada tahap ini"
        )
    tables = {r[0] for r in d.execute("select name from sqlite_master where type='table'")}
    required_tables = {
        "branch", "catalog", "cashier", "session", "duty", "sale", "sale_item",
        "stock_movement", "delivery", "package_composition", "stock_discrepancy",
        "central_migration_v4", "delivery_reference_counter",
        "delivery_reference_allocation", "delivery_reference_marker",
    }
    missing = sorted(required_tables - tables)
    if missing:
        raise MigrationError(f"Required tables missing: {missing}")
    disc_cols = {r[1] for r in d.execute("pragma table_info(stock_discrepancy)")}
    required_disc = {
        "id", "duty_id", "sys_stock_at_audit", "phys_stock_at_audit", "diff",
        "reason", "reporter", "reported_at", "check_status", "checker",
        "checked_at", "decision_reason", "correction_ref_id", "idempotency_key",
    }
    if disc_cols != required_disc:
        raise MigrationError("stock_discrepancy columns do not match v5 contract")
    catalog_cols = {r[1] for r in d.execute("pragma table_info(catalog)")}
    if not {"branch_id", "type", "unit", "is_active", "photo_ref"} <= catalog_cols:
        raise MigrationError("catalog columns incomplete")
    views = {r[0] for r in d.execute("select name from sqlite_master where type='view'")}
    if not {"stock", "receipt", "summary"} <= views:
        raise MigrationError("Required views missing")
    triggers = {r[0] for r in d.execute("select name from sqlite_master where type='trigger'")}
    if not {"check_stock_non_negative", "check_sale_item_active"} <= triggers:
        raise MigrationError("Required triggers missing")
    for name, expected in (("one_open", _ONE_OPEN_SQL), ("delivery_guard", _DELIVERY_GUARD_SQL)):
        row = d.execute(
            "select sql from sqlite_master where type='trigger' and name=?", (name,)
        ).fetchone()
        if row is None or _normalize_sql(row[0]) != _normalize_sql(expected):
            raise MigrationError(f"Required trigger {name} missing or invalid")
    duty_cols = {r[1]: r for r in d.execute("pragma table_info(duty)")}
    if "cash_diff_reason" not in duty_cols:
        raise MigrationError("duty.cash_diff_reason missing")
    cash_col = duty_cols["cash_diff_reason"]
    if cash_col[2].upper() != "TEXT" or cash_col[3] != 0:
        raise MigrationError("duty.cash_diff_reason must be nullable TEXT")
    if scalar(
        d,
        "select count(*) from duty where cash_diff_reason is not null and trim(cash_diff_reason)=''",
    ):
        raise MigrationError("duty.cash_diff_reason must not be blank")
    if _f3_r02_marker_revision(d) != F3_R02_REVISION:
        raise MigrationError("duty_f3_r02_marker revision missing or unknown")
    if _delivery_reference_marker_revision(d) != F3_ENH01_REVISION:
        raise MigrationError("delivery_reference_marker revision missing or unknown")
    alloc_cols = {r[1] for r in d.execute("pragma table_info(delivery_reference_allocation)")}
    required_alloc = {
        "operation_id", "branch_id", "business_date", "seq", "reference",
        "operator", "shift_id", "created_at", "consumed_at",
    }
    if alloc_cols != required_alloc:
        raise MigrationError("delivery_reference_allocation columns do not match v5 ENH01 contract")
    counter_cols = {r[1] for r in d.execute("pragma table_info(delivery_reference_counter)")}
    if counter_cols != {"branch_id", "business_date", "next_seq"}:
        raise MigrationError("delivery_reference_counter columns do not match v5 ENH01 contract")
    if d.execute(
        "select count(*) from (select reference from delivery_reference_allocation "
        "group by reference having count(*) > 1)"
    ).fetchone()[0]:
        raise MigrationError("duplicate delivery reference allocation")
    if d.execute(
        "select count(*) from (select branch_id, business_date, seq from delivery_reference_allocation "
        "group by branch_id, business_date, seq having count(*) > 1)"
    ).fetchone()[0]:
        raise MigrationError("duplicate delivery reference sequence")
    if d.execute(
        """select count(*) from delivery_reference_counter c
           where c.next_seq < coalesce((select max(seq) from delivery_reference_allocation a
               where a.branch_id = c.branch_id and a.business_date = c.business_date), 0)"""
    ).fetchone()[0]:
        raise MigrationError("delivery reference counter behind allocations")
    if d.execute(
        """select count(*) from delivery_reference_allocation a
           where a.consumed_at is not null and not exists(
               select 1 from delivery dl where dl.duty_id = a.shift_id
               and dl.receiver = a.operator and dl.ref = a.reference)"""
    ).fetchone()[0]:
        raise MigrationError("consumed delivery allocation without delivery record")
    summary_cols = {r[1] for r in d.execute("pragma table_info(summary)")}
    if "cash_diff_reason" not in summary_cols:
        raise MigrationError("summary.cash_diff_reason missing")
    if d.execute("pragma foreign_key_check").fetchone():
        raise MigrationError("Foreign key violations detected")
    if scalar(d, "pragma integrity_check") != "ok":
        raise MigrationError("Database integrity verification failed")
    bad_diff = d.execute(
        "select count(*) from stock_discrepancy where diff != phys_stock_at_audit - sys_stock_at_audit"
    ).fetchone()[0]
    if bad_diff:
        raise MigrationError("stock_discrepancy diff invariant violated")
    bad_status = d.execute(
        "select count(*) from stock_discrepancy where check_status not in ('pending','approved','rejected')"
    ).fetchone()[0]
    if bad_status:
        raise MigrationError("stock_discrepancy check_status invariant violated")


def _apply_v41(d):
    """v4.1 — tabel pencatatan stok selisih (BUG-10), disiapkan sebelum F3.

    Tabel hanya mencatat selisih; sistem stok tidak ditimpa secara otomatis.
    Persetujuan dan penyesuaian stok tetap ditangguhkan ke F5. Idempotensi
    melalui CREATE TABLE IF NOT EXISTS dan idempotency_key UNIQUE.
    """
    d.execute(
        """create table if not exists stock_discrepancy(
            id integer primary key,
            duty_id integer not null references duty(id),
            sys_stock_at_audit integer not null,
            phys_stock_at_audit integer not null,
            diff integer not null,
            reason text,
            reporter text not null,
            reported_at text not null,
            check_status text not null default 'pending',
            checker text,
            checked_at text,
            decision_reason text,
            correction_ref_id text,
            idempotency_key text unique
        )"""
    )


def deliveries(d):
    pending = defaultdict(deque)
    for m in d.execute(
        "select * from stock_movement where branch_id='PLAJU' and catalog_id=5 and type='masuk' order by id"
    ):
        if m["reason"] in DELIVERY_REASONS:
            pending[(m["receiver"] if "receiver" in m.keys() else m["actor"], m["reference_id"], m["quantity"])].append(
                m["id"]
            )
    for r in d.execute("select * from delivery order by duty_id,ref"):
        signature = r["receiver"], r["ref"], r["qty"]
        if pending[signature]:
            pending[signature].popleft()
        else:
            d.execute(
                """insert into stock_movement(branch_id,catalog_id,type,quantity,time,actor,reference_id,reason)
                         values('PLAJU',5,'masuk',?,?,?,?,?)""",
                (r["qty"], r["received_at"], r["receiver"], r["ref"], DELIVERY_REASONS[1]),
            )
    if any(pending.values()):
        raise MigrationError("Delivery movements disagree with source deliveries")


def replay_total(s, row, method):
    if row is None:
        return None
    try:
        f, r = json.loads(row["fingerprint"]), json.loads(row["result"])
        if (
            not isinstance(f, list)
            or len(f) not in (6, 7)
            or f[:5] != [s["seller"], s["duty_id"], method, s["menu"], s["qty"]]
            or not isinstance(r, dict)
            or r.get("key") != s["id"]
        ):
            raise ValueError
        if method != "Kombinasi" and (len(f) != 6 or f[5] != s["received"]):
            raise ValueError
        if method == "Kombinasi" and len(f) == 7 and (
            f[6] != s["qr_amount"] or f[5] + f[6] != s["received"]
        ):
            raise ValueError
        total = r.get("total")
        if total is None and method == "Tunai" and type(r.get("change_due")) == int:
            total = s["received"] - r["change_due"]
        if type(total) != int or total < 0 or total % s["qty"]:
            raise ValueError
        if method == "Tunai" and r.get("change_due") != s["received"] - total:
            raise ValueError
        return total
    except (ValueError, TypeError, KeyError) as exc:
        raise MigrationError(f"{s['id']}: conflicting or incomplete replay evidence") from exc


def sale(d, s):
    key = s["id"]

    def block(message):
        raise MigrationError(f"{key}: {message}")

    if s["branch_id"] != "PLAJU" or s["menu"] not in range(5):
        block("unrecognized legacy sale")
    items = d.execute("select * from sale_item where sale_id=?", (key,)).fetchall()
    if len(items) > 1 or (items and (items[0]["catalog_id"], items[0]["quantity"]) != (s["menu"], s["qty"])):
        block("sale and sale_item disagree")
    moves = d.execute(
        """select * from stock_movement where reference_id=? and branch_id='PLAJU'
                         and catalog_id=5 and type='keluar'""",
        (key,),
    ).fetchall()
    if len(moves) > 1 or (moves and moves[0]["reason"] not in SALE_REASONS):
        block("ambiguous outbound movement")
    method = s["payment_method"]
    if s["method"] == "QRIS":
        method = "QRIS"
    elif s["cash_amount"] and s["qr_amount"]:
        method = "Kombinasi"
    replay = d.execute("select fingerprint,result from replay where id=?", (key,)).fetchone()
    total = replay_total(s, replay, method)
    source = "replay"
    item = items[0] if items else None
    copied = bool(moves and moves[0]["reason"] in SALE_REASONS[1:])
    if total is None:
        if not item or copied:
            block("historical price unknown; supply an independently verified record before retry")
        source, total = "sale_item", item["subtotal"]
    if type(total) != int or total < 0 or total % s["qty"]:
        block("invalid historical subtotal")
    price = total // s["qty"]
    if item and not copied and (item["subtotal"] != total or item["historical_price"] not in (0, price)):
        block("sale_item and historical total disagree")
    if total <= 0:
        block("historical total must be positive; zero is not evidence")
    if method == "QRIS":
        if s["received"] != total or s["qr_amount"] not in (0, total):
            block("QR tender not verified against historical bill")
        cash, qr = 0, total
    elif method == "Tunai":
        if s["received"] < total or s["qr_amount"]:
            block("cash tender conflicts with historical bill")
        cash, qr = total, 0
    else:
        qr = s["qr_amount"]
        if not 0 < qr < total or s["received"] < total or s["cash_amount"] not in (total - qr, s["received"] - qr):
            block("split tender conflicts with historical bill")
        cash = total - qr
    if not item:
        d.execute(
            "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) values(?,?,?,?,?)",
            (key, s["menu"], s["qty"], price, total),
        )
    elif (item["historical_price"], item["subtotal"]) != (price, total):
        d.execute(
            "update sale_item set historical_price=?,subtotal=? where sale_id=? and catalog_id=?",
            (price, total, key, s["menu"]),
        )
    if (method, cash, qr) != (s["payment_method"], s["cash_amount"], s["qr_amount"]):
        d.execute(
            "update sale set payment_method=?,cash_amount=?,qr_amount=? where id=?",
            (method, cash, qr, key),
        )
    cat_type = scalar(d, "select type from catalog where id=?", (s["menu"],))
    needed = s["qty"] * (8 if cat_type == "paket" else 1)
    if not moves:
        d.execute(
            """insert into stock_movement(branch_id,catalog_id,type,quantity,time,actor,reference_id,reason)
                     values('PLAJU',5,'keluar',?,?,?,?,?)""",
            (needed, s["created"], s["seller"] or "migrasi", key, SALE_REASONS[0]),
        )
    elif moves[0]["quantity"] != needed:
        d.execute("update stock_movement set quantity=? where id=?", (needed, moves[0]["id"]))
    d.execute(
        "insert into central_migration_sale values(?,?,?,?,?,?,?,?)",
        (
            key,
            source,
            s["payment_method"],
            s["cash_amount"],
            s["qr_amount"],
            item["historical_price"] if item else None,
            item["subtotal"] if item else None,
            moves[0]["quantity"] if moves else None,
        ),
    )


OBJECTS = (
    "DROP VIEW IF EXISTS summary",
    "DROP VIEW receipt",
    "DROP VIEW stock",
    """CREATE VIEW stock AS SELECT coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity
           else -quantity end),0) remaining from stock_movement where branch_id='PLAJU' and catalog_id=5""",
    """CREATE TRIGGER check_stock_non_negative BEFORE INSERT ON stock_movement
       WHEN NEW.type='keluar' AND NEW.branch_id='PLAJU' AND NEW.catalog_id=5
         AND NEW.quantity>(SELECT remaining FROM stock)
       BEGIN SELECT RAISE(ABORT,'Stok tidak cukup'); END""",
    """CREATE TRIGGER check_sale_item_active BEFORE INSERT ON sale_item
       WHEN NOT EXISTS(SELECT 1 FROM catalog WHERE id=NEW.catalog_id AND is_active=1)
       BEGIN SELECT RAISE(ABORT,'Produk tidak tersedia atau tidak aktif'); END""",
    "ALTER TABLE sale_item ADD COLUMN historical_name TEXT",
    """CREATE TRIGGER snapshot_sale_item_name AFTER INSERT ON sale_item WHEN NEW.historical_name IS NULL
       BEGIN UPDATE sale_item SET historical_name=(SELECT name FROM catalog WHERE id=NEW.catalog_id)
       WHERE sale_id=NEW.sale_id AND catalog_id=NEW.catalog_id; END""",
    """CREATE VIEW receipt AS SELECT s.rowid seq,s.id,i.historical_name name,s.qty,s.payment_method method,s.created,
       i.total,CASE WHEN s.payment_method='QRIS' THEN 0 ELSE s.received-i.total END change_due,
       s.status,s.cash_amount,s.qr_amount FROM sale s JOIN
       (SELECT sale_id,MIN(historical_name) historical_name,SUM(subtotal) total FROM sale_item GROUP BY sale_id) i
       ON s.id=i.sale_id""",
    """CREATE VIEW summary AS SELECT v.*,float_cash+cash_sales-coalesce(expenses,0) expected FROM (
       SELECT d.*,coalesce(sum(s.cash_amount),0) cash_sales,coalesce(sum(s.qr_amount),0) qr_sales
       FROM duty d LEFT JOIN sale s ON s.duty_id=d.id AND s.status='aktif' GROUP BY d.id) v""",
    """CREATE TRIGGER revoke_inactive_cashier AFTER UPDATE OF is_active ON cashier WHEN NEW.is_active=0
       BEGIN DELETE FROM session WHERE user=NEW.user; END""",
    "DELETE FROM session WHERE user IN (SELECT user FROM cashier WHERE is_active=0)",
)


def initialize_database(db_path: str | Path) -> None:
    """Initialize the schema for a database file.

    Creates the schema assets directory from the Android SQL assets (read-only
    copy), then runs the v0→v4 upgrade. Synthetic fixtures (owner + cashier
    accounts) are inserted only in development/test mode — never in production.

    Raises:
        MigrationError: If the schema cannot be verified.
        ValueError: If the database path is unsafe.
    """
    resolved = resolve_database_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)

    # Copy SQL assets read-only into the backend for local use.
    _copy_schema_assets()

    with closing(connect_validated(resolved)) as d:
        upgrade(d, ASSETS_DIR)

    # Insert synthetic test fixtures only in development/test mode.
    # Production mode must not silently create default accounts.
    dev_mode = os.environ.get("CIHUY_DEV_MODE", "false").lower() == "true"
    test_mode = os.environ.get("CIHUY_TEST_MODE", "false").lower() == "true"
    if dev_mode or test_mode:
        _insert_fixtures(resolved)


def _copy_schema_assets() -> None:
    """Copy SQL asset files from the Android repo (read-only reference)."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    android_assets = Path("C:/capstone/cihuy-android/app/src/main/assets")
    for name in ("ledger.sql", "shift.sql", "delivery.sql", "mvp.sql"):
        src = android_assets / name
        dst = ASSETS_DIR / name
        if src.exists() and not dst.exists():
            dst.write_bytes(src.read_bytes())


def _insert_fixtures(db_path: str | Path) -> None:
    """Insert synthetic owner and cashier accounts for testing.

    Passwords are synthetic test fixtures only — never production credentials.
    """
    import hashlib
    import secrets

    def password_hash(p: str, salt: bytes) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", p.encode(), salt, 600000)

    with closing(connect_validated(db_path)) as d:
        # Owner account
        owner_salt = secrets.token_bytes(16)
        d.execute(
            "insert or ignore into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
            ("owner", owner_salt, password_hash("owner_pass_test_fixture_2026", owner_salt), "owner"),
        )
        # Kasir account
        kasir_salt = secrets.token_bytes(16)
        d.execute(
            "insert or ignore into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
            ("kasir", kasir_salt, password_hash("kasir_pass_test_fixture_2026", kasir_salt), "kasir"),
        )
        d.commit()
