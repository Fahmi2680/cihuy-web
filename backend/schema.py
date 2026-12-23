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

REPO_ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = REPO_ROOT / "backend" / "schema_assets"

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
# Revisi F4 v4.2: metadata penolakan definitif dan kolom idempotency pada sale.
F4_REJECTED_REVISION = 1
F4_SCHEMA_VERSION = 6
# F5 tetap pada versi teknis 6: tabel/marker F5 ditambahkan aditif, sehingga
# versi database F4 tidak diubah dan migrasi v6->v6 idempoten.
F5_SCHEMA_REVISION = 1
# F6 additions stay inside the technical v6 schema (same-version additive
# marker) so F4/F5 databases upgrade without a version jump; the F6 marker
# is stamped only after the F6 objects and invariants validate.
F6_SCHEMA_REVISION = 1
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
_INVENTORY_BALANCE_SQL = (
    "create view if not exists inventory_balance as "
    "select c.id as catalog_id, "
    "coalesce(sum(case m.type when 'awal' then m.quantity when 'masuk' then m.quantity "
    "else -m.quantity end),0) as system_quantity "
    "from catalog c left join stock_movement m "
    "on m.catalog_id=c.id and m.branch_id='PLAJU' "
    "where c.stock_mode='independent' group by c.id"
)
_SUMMARY_VIEW_SQL = (
    "CREATE VIEW summary AS SELECT v.*,float_cash+cash_sales-coalesce(expenses,0) expected FROM ("
    "SELECT d.*,"
    "coalesce(sum(CASE WHEN s.id IS NULL THEN 0 ELSE "
    "coalesce((select sum(i.subtotal) from sale_item i where i.sale_id=s.id), "
    "s.cash_amount+s.qr_amount) - s.qr_amount END),0) cash_sales,"
    "coalesce(sum(CASE WHEN s.id IS NULL THEN 0 ELSE s.qr_amount END),0) qr_sales "
    "FROM duty d LEFT JOIN sale s ON s.duty_id=d.id AND s.status='aktif' "
    "GROUP BY d.id) v"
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


def _finish_v5(d, target_version):
    """Validate v5, then apply F4/F5 and optionally F6 additive extensions."""
    _validate_v5(d)
    if target_version >= 7:
        _apply_f4_v6(d)
        _validate_v6(d)
        d.execute("pragma user_version=6")
        _apply_f6_extension(d)
        _validate_f6(d)
        d.execute("pragma user_version=7")
    elif target_version == 6:
        _apply_f4_v6(d)
        _validate_v6(d)
        d.execute("pragma user_version=6")
    else:
        d.execute("pragma user_version=5")


def upgrade(d, assets, target_version=5, *, production=False):
    """Run the schema upgrade through the requested technical version.

    target_version 5 preserves the F3 baseline; 6 applies F4/F5; 7 adds F6
    QRIS reconciliation/evidence. All work is transactional; a failure rolls
    back the whole upgrade, including marker stamping.
    """
    if target_version not in (5, 6, 7):
        raise MigrationError("Unsupported target schema version")
    with d:
        d.execute("BEGIN IMMEDIATE")
        version = scalar(d, "pragma user_version")
        if production:
            if target_version != 7:
                raise MigrationError("Production requires v7")
            if version == 7:
                _apply_initial_inventory_extension(d)
                _validate_f6(d)
                return
            if version != 0:
                raise MigrationError(f"Production database already initialized (version {version})")
            if scalar(d, "select count(*) from sqlite_master"):
                raise MigrationError("Production initialization refused: non-pristine schema")
        # Preflight F3-EXT: satu titik bersama ketiga jalur, sebelum dispatch
        # dan sebelum _apply_* mana pun mengubah schema/data (plan §5 langkah 0).
        _preflight_f3_ext(d)
        if version == 7:
            # Existing F6 databases are validated idempotently on startup.
            _apply_f6_extension(d)
            _validate_f6(d)
            return
        if version > 7:
            raise MigrationError(f"Unsupported central schema version {version}")
        if version == 6:
            # Existing F4/F5 v6 databases receive additive F5/F6 extensions on
            # startup when requested; technical version remains 6 until F6.
            _apply_f5_extension(d)
            _validate_v6(d)
            if target_version >= 7:
                _apply_f6_extension(d)
                _validate_f6(d)
                d.execute("pragma user_version=7")
            return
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
            if _f3_ext_marker_revision(d) is None:
                # F3-EXT belum diterapkan: migrasi atomik penuh (plan §5).
                _apply_f3_ext(d)
            _finish_v5(d, target_version)
            return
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
            _apply_f3_ext(d)
            _finish_v5(d, target_version)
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
        _apply_f3_ext(d)
        _finish_v5(d, target_version)
        if production:
            # Satu transaksi dengan pemeriksaan basis kosong dan migrasi v7.
            _production_defaults(d)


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
    d.execute(_SUMMARY_VIEW_SQL)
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


def _apply_f3_ext(d):
    """Aktivasi F3-EXT penuh (implementation plan §5 langkah 2-10) dalam
    transaksi BEGIN IMMEDIATE pemanggil. Fail-closed: kegagalan langkah apa
    pun me-rollback seluruh migrasi termasuk marker. Marker revision 1 hanya
    distempel pada langkah 9 setelah validasi langkah 8 bersih, lalu
    validator EXT penuh (langkah 10) berjalan dalam transaksi yang sama.
    """
    tables = {r[0] for r in d.execute("select name from sqlite_master where type='table'")}
    if _f3_ext_marker_revision(d) is not None:
        raise MigrationError("F3-EXT marker revision 1 sudah ada; _apply_f3_ext tidak boleh dipanggil ulang")
    stray = {"product_category", "duty_inventory_count", "delivery_item", "delivery_new", "delivery_legacy"} & tables
    if stray:
        raise MigrationError(f"Objek F3-EXT ada tanpa marker revision 1: {sorted(stray)}")
    if "delivery" not in tables:
        raise MigrationError("Tabel delivery lama tidak ditemukan untuk migrasi F3-EXT")
    cat5 = d.execute("select name,unit from catalog where id=5").fetchone()
    if cat5 is None:
        raise MigrationError("Katalog internal id 5 tidak ditemukan untuk backfill F3-EXT")
    # Langkah 3: tabel baru (marker dibuat KOSONG; stempel hanya langkah 9).
    d.execute(
        """create table product_category(
            id integer primary key,
            name text not null unique,
            is_active integer not null default 1,
            created_at text not null default current_timestamp
        )"""
    )
    # Kategori awal aktif agar produk baru dapat memilih kategori sejak
    # aktivasi; Owner dapat menambah/menonaktifkan lewat EP-NEW-008.
    d.execute("insert into product_category(name,is_active) values('Dimsum',1)")
    d.execute("insert into product_category(name,is_active) values('Lainnya',1)")
    d.execute(
        """create table duty_inventory_count(
            id integer primary key,
            duty_id integer not null references duty(id),
            catalog_id integer not null references catalog(id),
            stage text not null check(stage in ('open','close')),
            system_quantity integer not null,
            physical_quantity integer not null,
            difference integer not null,
            reason text,
            counted_by text not null references cashier(user),
            counted_at text not null default current_timestamp,
            unique(duty_id, catalog_id, stage)
        )"""
    )
    d.execute(
        """create table delivery_new(
            duty_id integer not null references duty(id),
            ref text not null collate nocase,
            receiver text not null references cashier(user),
            source text,
            received_at text not null,
            operation_id text references delivery_reference_allocation(operation_id) unique,
            payload_fingerprint text,
            note text,
            primary key(duty_id, ref)
        )"""
    )
    d.execute(
        """create table delivery_item(
            duty_id integer not null,
            ref text not null,
            catalog_id integer not null references catalog(id),
            quantity integer not null check(quantity > 0),
            historical_name text not null,
            unit_snapshot text not null,
            stock_movement_id integer references stock_movement(id) unique,
            primary key(duty_id, ref, catalog_id),
            foreign key(duty_id, ref) references delivery_new(duty_id, ref)
        )"""
    )
    d.execute("create table if not exists f3_ext_marker(revision integer primary key check(revision=1))")
    # Langkah 2: kolom baru (R1: stock_mode nullable fisik; tanpa rebuild).
    catalog_cols = {r[1] for r in d.execute("pragma table_info(catalog)")}
    if "category_id" not in catalog_cols:
        d.execute("alter table catalog add column category_id integer references product_category(id)")
    if "stock_mode" not in catalog_cols:
        d.execute("alter table catalog add column stock_mode text")
    if "is_internal" not in catalog_cols:
        d.execute("alter table catalog add column is_internal integer not null default 0")
    disc_cols = {r[1] for r in d.execute("pragma table_info(stock_discrepancy)")}
    for name, ddl in (
        ("catalog_id", "alter table stock_discrepancy add column catalog_id integer references catalog(id)"),
        ("inventory_count_id", "alter table stock_discrepancy add column inventory_count_id integer references duty_inventory_count(id)"),
        ("anchor_physical", "alter table stock_discrepancy add column anchor_physical integer"),
        ("anchor_book_stock", "alter table stock_discrepancy add column anchor_book_stock integer"),
        ("case_version", "alter table stock_discrepancy add column case_version integer not null default 1"),
        ("resolved_by", "alter table stock_discrepancy add column resolved_by text"),
        ("resolved_at", "alter table stock_discrepancy add column resolved_at text"),
        ("resolution_reason", "alter table stock_discrepancy add column resolution_reason text"),
        ("superseded_by_id", "alter table stock_discrepancy add column superseded_by_id integer references stock_discrepancy(id)"),
    ):
        if name not in disc_cols:
            d.execute(ddl)
    # Langkah 4b-4c: arsip delivery lama; trigger ikut pindah lalu dilepas.
    d.execute("alter table delivery rename to delivery_legacy")
    d.execute("drop trigger if exists delivery_guard")
    # Langkah 4d: backfill header+detail dengan mutual-uniqueness (§3.3 B).
    legacy_rows = d.execute(
        "select duty_id,receiver,ref,qty,source,received_at from delivery_legacy order by duty_id,ref"
    ).fetchall()
    krm_reasons = DELIVERY_REASONS[1:]
    candidates = {}
    movement_use_count = defaultdict(int)
    for duty_id, receiver, ref, qty, _src, _ts in legacy_rows:
        if ref == "@open":
            rows = d.execute(
                "select id from stock_movement where branch_id='PLAJU' and catalog_id=5 and type='masuk' "
                "and quantity=? and actor=? and reference_id=? and reason=? order by id",
                (qty, receiver, ref, DELIVERY_REASONS[0]),
            ).fetchall()
        else:
            placeholders = ",".join("?" * len(krm_reasons))
            rows = d.execute(
                "select id from stock_movement where branch_id='PLAJU' and catalog_id=5 and type='masuk' "
                f"and quantity=? and actor=? and reference_id=? and reason in ({placeholders}) order by id",
                (qty, receiver, ref, *krm_reasons),
            ).fetchall()
        ids = [r[0] for r in rows]
        candidates[(duty_id, ref)] = ids
        for mid in ids:
            movement_use_count[mid] += 1
    for duty_id, receiver, ref, qty, source, received_at in legacy_rows:
        alloc = d.execute(
            "select operation_id from delivery_reference_allocation where consumed_at is not null "
            "and reference=? and operator=? and shift_id=?",
            (ref, receiver, duty_id),
        ).fetchall()
        operation_id = alloc[0][0] if len(alloc) == 1 else None
        d.execute(
            "insert into delivery_new(duty_id,ref,receiver,source,received_at,operation_id,payload_fingerprint,note) "
            "values(?,?,?,?,?,?,null,null)",
            (duty_id, ref, receiver, source, received_at, operation_id),
        )
        cands = candidates[(duty_id, ref)]
        linked = cands[0] if len(cands) == 1 and movement_use_count[cands[0]] == 1 else None
        d.execute(
            "insert into delivery_item(duty_id,ref,catalog_id,quantity,historical_name,unit_snapshot,stock_movement_id) "
            "values(?,?,5,?,?,?,?)",
            (duty_id, ref, qty, cat5[0], cat5[1], linked),
        )
    # Langkah 4e-4f: swap nama; pasang penjaga baru pada header baru.
    d.execute("alter table delivery_new rename to delivery")
    d.execute(_DELIVERY_GUARD_SQL)
    # Langkah 5 (bagian): observasi audit historis id 5 dari snapshot duty.
    for r in d.execute(
        "select id,user,sys_open,phys_open,sys_close,phys_close,opened,closed from duty order by id"
    ).fetchall():
        duty_id, user, sys_open, phys_open, sys_close, phys_close, opened, closed = r
        if sys_open is not None and phys_open is not None:
            d.execute(
                "insert into duty_inventory_count(duty_id,catalog_id,stage,system_quantity,physical_quantity,difference,counted_by,counted_at) "
                "values(?,5,'open',?,?,?,?,?)",
                (duty_id, sys_open, phys_open, phys_open - sys_open, user, opened),
            )
        if sys_close is not None and phys_close is not None:
            d.execute(
                "insert into duty_inventory_count(duty_id,catalog_id,stage,system_quantity,physical_quantity,difference,counted_by,counted_at) "
                "values(?,5,'close',?,?,?,?,?)",
                (duty_id, sys_close, phys_close, phys_close - sys_close, user, closed or opened),
            )
    # Langkah 5-6: discrepancy — verifikasi seluruh pending, lalu dedupe (§6).
    d.execute("update stock_discrepancy set catalog_id=5 where catalog_id is null")
    duty_snap = {
        r[0]: r
        for r in d.execute(
            "select id,sys_open,phys_open,sys_close,phys_close from duty"
        ).fetchall()
    }

    def _stage_of(row):
        snap = duty_snap.get(row[1])
        if snap is None:
            return None
        if row[2] == snap[1] and row[3] == snap[2]:
            return "open"
        if snap[3] is not None and snap[4] is not None and row[2] == snap[3] and row[3] == snap[4]:
            return "close"
        return None

    disc_rows = d.execute(
        "select id,duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reported_at,check_status from stock_discrepancy order by id"
    ).fetchall()
    for row in disc_rows:
        if row[6] == "pending" and _stage_of(row) is None:
            raise MigrationError(f"pending discrepancy #{row[0]} tidak dapat diverifikasi terhadap snapshot duty")
    migration_time = scalar(d, "select current_timestamp")
    pendings = [r for r in disc_rows if r[6] == "pending"]
    folded = 0
    if pendings:
        latest = max(r[5] for r in pendings)
        winners = [r for r in pendings if r[5] == latest]
        if len(winners) != 1:
            raise MigrationError("reported_at pending terbaru seri; kasus aktif ambigu")
        winner = winners[0]
        for row in pendings:
            if row[0] == winner[0]:
                continue
            d.execute(
                "update stock_discrepancy set check_status='superseded', superseded_by_id=?, resolved_by='migrasi-f3-ext', "
                "resolved_at=?, resolution_reason=? where id=?",
                (winner[0], migration_time, f"Digabung ke kasus aktif #{winner[0]} oleh migrasi F3-EXT", row[0]),
            )
            folded += 1
        d.execute(
            "update stock_discrepancy set anchor_physical=?, anchor_book_stock=?, case_version=? where id=?",
            (winner[3], winner[2], 1 + folded, winner[0]),
        )
    # Pemetaan inventory_count_id bila tahap padanan teridentifikasi pasti.
    count_ids = {
        (r[0], r[1]): r[2]
        for r in d.execute("select duty_id,stage,id from duty_inventory_count where catalog_id=5").fetchall()
    }
    for row in disc_rows:
        snap = duty_snap.get(row[1])
        if snap is None:
            continue
        stages = []
        if row[2] == snap[1] and row[3] == snap[2] and (row[1], "open") in count_ids:
            stages.append("open")
        if (
            snap[3] is not None
            and snap[4] is not None
            and row[2] == snap[3]
            and row[3] == snap[4]
            and (row[1], "close") in count_ids
        ):
            stages.append("close")
        if len(stages) == 1:
            d.execute(
                "update stock_discrepancy set inventory_count_id=? where id=?",
                (count_ids[(row[1], stages[0])], row[0]),
            )
    # Langkah 6 (lanjutan): index aktif hanya setelah dedupe berhasil.
    d.execute(
        "create unique index if not exists one_active_discrepancy_per_catalog "
        "on stock_discrepancy(catalog_id) where check_status in ('pending','recount_required')"
    )
    # Langkah 7: klasifikasi eksplisit (§6) — stock_mode tetap nullable fisik.
    d.execute(
        "update catalog set stock_mode=case when id between 0 and 4 then 'shared_pool' "
        "when id=5 then 'independent' else 'untracked' end"
    )
    d.execute("update catalog set is_internal=case when id=5 then 1 else 0 end")
    d.execute(_INVENTORY_BALANCE_SQL)
    # Langkah 8: validasi hasil migrasi TANPA syarat marker (marker masih kosong).
    _validate_ext(d, require_marker=False)
    # Langkah 9: stempel marker — perubahan schema terakhir di dalam transaksi.
    d.execute("insert into f3_ext_marker values(1)")
    # Langkah 10: validator EXT penuh termasuk marker, masih satu transaksi.
    _validate_ext(d, require_marker=True)


def _validate_ext(d, require_marker=True):
    """Validator startup F3-EXT (plan §3.3 C, §5 langkah 8/10, §6).

    Read-only. Memeriksa struktur, linkage delivery<->movement, lifecycle
    discrepancy per status, klasifikasi katalog, dan marker<->schema.
    Tidak ada auto-repair; pelanggaran -> MigrationError.
    """
    if require_marker and _f3_ext_marker_revision(d) != F3_EXT_REVISION:
        raise MigrationError("Validator EXT: f3_ext_marker revision 1 tidak ditemukan")
    tables = {r[0] for r in d.execute("select name from sqlite_master where type='table'")}
    required_tables = {
        "branch", "catalog", "cashier", "session", "duty", "sale", "sale_item",
        "stock_movement", "delivery", "delivery_item", "delivery_legacy",
        "product_category", "duty_inventory_count", "stock_discrepancy",
        "central_migration_v4", "delivery_reference_counter",
        "delivery_reference_allocation", "delivery_reference_marker", "f3_ext_marker",
    }
    missing = sorted(required_tables - tables)
    if missing:
        raise MigrationError(f"Required EXT tables missing: {missing}")

    def _cols(table):
        return {r[1]: r for r in d.execute(f"pragma table_info({table})")}

    delivery_cols = _cols("delivery")
    if set(delivery_cols) != {"duty_id", "ref", "receiver", "source", "received_at", "operation_id", "payload_fingerprint", "note"}:
        raise MigrationError("delivery columns do not match F3-EXT header contract")
    if {name: c[5] for name, c in delivery_cols.items() if c[5]} != {"duty_id": 1, "ref": 2}:
        raise MigrationError("delivery primary key must be (duty_id, ref)")
    item_cols = _cols("delivery_item")
    if set(item_cols) != {"duty_id", "ref", "catalog_id", "quantity", "historical_name", "unit_snapshot", "stock_movement_id"}:
        raise MigrationError("delivery_item columns do not match F3-EXT contract")
    if {name: c[5] for name, c in item_cols.items() if c[5]} != {"duty_id": 1, "ref": 2, "catalog_id": 3}:
        raise MigrationError("delivery_item primary key must be (duty_id, ref, catalog_id)")
    if set(_cols("delivery_legacy")) != {"duty_id", "receiver", "ref", "qty", "source", "received_at"}:
        raise MigrationError("delivery_legacy columns do not match legacy contract")
    if set(_cols("product_category")) != {"id", "name", "is_active", "created_at"}:
        raise MigrationError("product_category columns do not match F3-EXT contract")
    if set(_cols("duty_inventory_count")) != {"id", "duty_id", "catalog_id", "stage", "system_quantity", "physical_quantity", "difference", "reason", "counted_by", "counted_at"}:
        raise MigrationError("duty_inventory_count columns do not match F3-EXT contract")
    if scalar(d, "select count(*) from duty_inventory_count where difference != physical_quantity-system_quantity"):
        raise MigrationError("duty_inventory_count difference invariant violated")
    if scalar(
        d,
        "select count(*) from duty_inventory_count c join catalog k on k.id=c.catalog_id where k.stock_mode is not 'independent'",
    ):
        raise MigrationError("duty_inventory_count catalog must be independent")
    catalog_cols = _cols("catalog")
    for col in ("branch_id", "type", "unit", "is_active", "photo_ref", "category_id", "stock_mode", "is_internal"):
        if col not in catalog_cols:
            raise MigrationError(f"catalog.{col} missing")
    if catalog_cols["stock_mode"][3] != 0:
        raise MigrationError("catalog.stock_mode must remain physically nullable (R1)")
    if catalog_cols["is_internal"][3] != 1 or "0" not in str(catalog_cols["is_internal"][4] or ""):
        raise MigrationError("catalog.is_internal must be INTEGER NOT NULL DEFAULT 0")
    if scalar(d, "select count(*) from catalog where stock_mode is not null and stock_mode not in ('independent','shared_pool','untracked')"):
        raise MigrationError("catalog.stock_mode illegal value")
    if scalar(d, "select count(*) from catalog where is_active=1 and stock_mode is null"):
        raise MigrationError("active catalog without valid stock_mode")
    if scalar(d, "select count(*) from catalog where is_internal not in (0,1)"):
        raise MigrationError("catalog.is_internal domain violated")
    if scalar(d, "select count(*) from catalog where is_internal=1 and id<>5"):
        raise MigrationError("catalog.is_internal=1 hanya untuk id 5")
    cat5 = d.execute("select stock_mode,is_internal from catalog where id=5").fetchone()
    if cat5 is None or cat5[0] != "independent" or cat5[1] != 1:
        raise MigrationError("catalog id 5 must be independent internal")
    disc_cols = _cols("stock_discrepancy")
    required_disc = {
        "id", "duty_id", "sys_stock_at_audit", "phys_stock_at_audit", "diff",
        "reason", "reporter", "reported_at", "check_status", "checker",
        "checked_at", "decision_reason", "correction_ref_id", "idempotency_key",
        "catalog_id", "inventory_count_id", "anchor_physical", "anchor_book_stock",
        "case_version", "resolved_by", "resolved_at", "resolution_reason", "superseded_by_id",
    }
    if set(disc_cols) != required_disc:
        raise MigrationError("stock_discrepancy columns do not match F3-EXT contract")
    if scalar(d, "select count(*) from stock_discrepancy where diff != phys_stock_at_audit - sys_stock_at_audit"):
        raise MigrationError("stock_discrepancy diff invariant violated")
    if scalar(d, "select count(*) from stock_discrepancy where check_status not in ('pending','approved','rejected','recount_required','reconciled_without_adjustment','superseded')"):
        raise MigrationError("stock_discrepancy check_status outside EXT lifecycle domain")
    if scalar(d, "select count(*) from stock_discrepancy where catalog_id is null or case_version<1"):
        raise MigrationError("stock_discrepancy catalog_id/case_version invalid")
    if scalar(d, "select count(*) from stock_discrepancy where check_status in ('pending','recount_required') and (anchor_physical is null or anchor_book_stock is null)"):
        raise MigrationError("active discrepancy requires anchors")
    if scalar(d, "select count(*) from stock_discrepancy where (anchor_physical is null) != (anchor_book_stock is null) and check_status<>'superseded'"):
        raise MigrationError("discrepancy anchors must be both present or both null")
    if scalar(d, "select count(*) from stock_discrepancy where check_status='reconciled_without_adjustment' and anchor_physical<>anchor_book_stock"):
        raise MigrationError("reconciled discrepancy anchor must be rebased to book stock")
    if scalar(d, "select count(*) from stock_discrepancy where check_status='superseded' and (superseded_by_id is null or superseded_by_id=id)"):
        raise MigrationError("superseded discrepancy requires valid superseded_by_id")
    if scalar(d, "select count(*) from stock_discrepancy where check_status<>'superseded' and superseded_by_id is not null"):
        raise MigrationError("superseded_by_id only allowed on superseded rows")
    if scalar(
        d,
        "select count(*) from stock_discrepancy s left join stock_discrepancy t on t.id=s.superseded_by_id "
        "where s.superseded_by_id is not null and (t.id is null or t.catalog_id<>s.catalog_id)",
    ):
        raise MigrationError("superseded_by_id target missing or different catalog")
    for (sid,) in d.execute("select id from stock_discrepancy where superseded_by_id is not null").fetchall():
        seen, cur = set(), sid
        while cur is not None:
            if cur in seen:
                raise MigrationError("superseded_by_id cycle detected")
            seen.add(cur)
            row = d.execute("select superseded_by_id from stock_discrepancy where id=?", (cur,)).fetchone()
            cur = row[0] if row else None
    idx = d.execute(
        "select sql from sqlite_master where type='index' and name='one_active_discrepancy_per_catalog'"
    ).fetchone()
    if idx is None or "unique" not in idx[0].lower():
        raise MigrationError("one_active_discrepancy_per_catalog index missing")
    # Invariant delivery<->movement (§3.3 C).
    if scalar(d, "select count(*) from delivery h where not exists(select 1 from delivery_item i where i.duty_id=h.duty_id and i.ref=h.ref)"):
        raise MigrationError("delivery header without detail")
    bad_link = d.execute(
        """select count(*) from delivery_item i
           join delivery h on h.duty_id=i.duty_id and h.ref=i.ref
           join stock_movement m on m.id=i.stock_movement_id
           where m.catalog_id<>i.catalog_id or m.quantity<>i.quantity or m.quantity<=0
              or m.reference_id<>h.ref or m.type<>'masuk' or m.branch_id<>'PLAJU'
              or m.actor<>h.receiver
              or (h.ref='@open' and m.reason<>'Stok masuk saat buka shift')
              or (h.ref<>'@open' and m.reason not in (?,?,?))""",
        tuple(DELIVERY_REASONS[1:]),
    ).fetchone()[0]
    if bad_link:
        raise MigrationError("delivery_item <-> stock_movement linkage invariant violated")
    if scalar(d, "select count(*) from delivery where ref='@open' and (operation_id is not null or payload_fingerprint is not null)"):
        raise MigrationError("@open headers must have NULL operation_id and fingerprint")
    if scalar(d, "select count(*) from delivery where payload_fingerprint is not null and operation_id is null"):
        raise MigrationError("payload_fingerprint without operation_id is invalid")
    era_new = d.execute(
        "select duty_id,ref from delivery where operation_id is not null and payload_fingerprint is not null"
    ).fetchall()
    for duty_id, ref in era_new:
        details = d.execute(
            "select catalog_id,quantity,stock_movement_id from delivery_item where duty_id=? and ref=?",
            (duty_id, ref),
        ).fetchall()
        linked_ids = []
        for catalog_id, quantity, mid in details:
            if mid is None:
                raise MigrationError("era-baru KRM detail must be linked to a stock movement")
            linked_ids.append(mid)
        # Reverse linkage penuh: SETIAP stock_movement 'masuk' yang
        # mereferensikan ref ini wajib tertaut ke detail header ini, dan
        # tidak ada movement tertaut di luar himpunan itu. Ini menolak
        # movement yatim/tambahan, quantity/catalog/branch/actor/reason
        # yang menyimpang, serta linkage ganda — bukan hanya movement
        # yang kebetulan cocok dengan sebuah detail.
        candidate_ids = [
            r[0] for r in d.execute(
                "select id from stock_movement where reference_id=? and type='masuk'", (ref,)
            ).fetchall()
        ]
        if sorted(candidate_ids) != sorted(linked_ids):
            raise MigrationError("era-baru KRM has unlinked delivery movement (reverse linkage)")
    # Keberadaan header untuk alokasi terkonsumsi tetap ditegakkan (legacy v5).
    if scalar(
        d,
        """select count(*) from delivery_reference_allocation a
           where a.consumed_at is not null and not exists(
               select 1 from delivery dl where dl.duty_id = a.shift_id
               and dl.receiver = a.operator and dl.ref = a.reference)""",
    ):
        raise MigrationError("consumed delivery allocation without delivery record")
    if _f3_r02_marker_revision(d) != F3_R02_REVISION:
        raise MigrationError("duty_f3_r02_marker revision missing or unknown")
    if _delivery_reference_marker_revision(d) != F3_ENH01_REVISION:
        raise MigrationError("delivery_reference_marker revision missing or unknown")
    views = {r[0] for r in d.execute("select name from sqlite_master where type='view'")}
    if not {"stock", "receipt", "summary", "inventory_balance"} <= views:
        raise MigrationError("Required EXT views missing")
    view_row = d.execute(
        "select sql from sqlite_master where type='view' and name='inventory_balance'"
    ).fetchone()
    if view_row is None or _normalize_sql(view_row[0]).replace(
        "create view if not exists", "create view", 1
    ) != _normalize_sql(_INVENTORY_BALANCE_SQL).replace("create view if not exists", "create view", 1):
        raise MigrationError("inventory_balance view definition does not match F3-EXT contract")
    triggers = {r[0] for r in d.execute("select name from sqlite_master where type='trigger'")}
    if not {"check_stock_non_negative", "check_sale_item_active"} <= triggers:
        raise MigrationError("Required triggers missing")
    for name, expected in (("one_open", _ONE_OPEN_SQL), ("delivery_guard", _DELIVERY_GUARD_SQL)):
        row = d.execute(
            "select sql from sqlite_master where type='trigger' and name=?", (name,)
        ).fetchone()
        if row is None or _normalize_sql(row[0]) != _normalize_sql(expected):
            raise MigrationError(f"Required trigger {name} missing or invalid")
    if d.execute("pragma foreign_key_check").fetchone():
        raise MigrationError("Foreign key violations detected")
    if scalar(d, "pragma integrity_check") != "ok":
        raise MigrationError("Database integrity verification failed")


def _add_sale_column_if_missing(d, name: str, declaration: str) -> None:
    cols = {r[1] for r in d.execute("pragma table_info(sale)")}
    if name not in cols:
        d.execute(f"alter table sale add column {name} {declaration}")


def _apply_f5_extension(d):
    """F5 schema extension inside technical version 6 (additive/idempotent).

    F5 preserves the v6 marker: discrepancy lifecycle columns already exist
    from F3-EXT. This adds the decision-event ledger, the correction header
    extension, correction line items, and the F5 marker. Existing correction
    rows (if any) keep their historical columns and get NULL F5-only fields.
    """
    tables = {r[0] for r in d.execute("select name from sqlite_master where type='table'")}
    if "correction" not in tables:
        d.execute(
            """create table correction(
                id integer primary key,
                reference_type text not null check(reference_type in ('sale','stock_movement')),
                reference_id text not null,
                reason text not null,
                actor text not null,
                time text not null default current_timestamp
            )"""
        )
    corr_cols = {r[1] for r in d.execute("pragma table_info(correction)")}
    for name, decl in (
        ("operation_id", "TEXT"),
        ("act_koreksi", "TEXT"),
        ("refund_method", "TEXT"),
        ("refund_amount", "INTEGER NOT NULL DEFAULT 0"),
        ("payload_fingerprint", "TEXT"),
    ):
        if name not in corr_cols:
            d.execute(f"alter table correction add column {name} {decl}")
    d.execute(
        """create unique index if not exists correction_operation_id
           on correction(operation_id) where operation_id is not null"""
    )
    d.execute(
        """create table if not exists correction_item(
            id integer primary key,
            correction_id integer not null references correction(id) on delete cascade,
            sale_id text references sale(id),
            catalog_id integer not null references catalog(id),
            qty integer not null check(qty > 0),
            refund_method text check(refund_method in ('Tunai','Penyesuaian stok')),
            refund_amount integer not null default 0 check(refund_amount >= 0),
            stock_movement_id integer unique references stock_movement(id),
            direction text check(direction in ('masuk','keluar')),
            created_at text not null default current_timestamp,
            check(sale_id is not null or direction is not null)
        )"""
    )
    d.execute(
        "create index if not exists correction_item_sale_catalog "
        "on correction_item(sale_id,catalog_id)"
    )
    d.execute(
        "create index if not exists correction_item_catalog on correction_item(catalog_id)"
    )
    d.execute(
        """create table if not exists stock_discrepancy_event(
            id integer primary key,
            discrepancy_id integer not null references stock_discrepancy(id),
            event text not null check(event in (
                'approve','reject','recount_pending','recount_reconciled'
            )),
            actor text not null,
            event_at text not null default current_timestamp,
            case_version integer,
            book_snapshot integer,
            projected_snapshot integer,
            pending_delta integer,
            physical_snapshot integer,
            note text,
            correction_ref_id text
        )"""
    )
    d.execute(
        "create index if not exists stock_discrepancy_event_case "
        "on stock_discrepancy_event(discrepancy_id,event_at,id)"
    )
    d.execute(
        "create table if not exists f5_schema_marker(revision integer primary key check(revision=1))"
    )
    d.execute("insert or ignore into f5_schema_marker values(1)")


def _apply_f4_v6(d):
    """v4.2/v6: idempotency columns on sale and rejected_uuid tombstone.

    Additive and idempotent. Historical sales keep NULL idempotency/fingerprint
    and confirmed=0; no historical row is rewritten. The tombstone is separate
    from replay because replay has an FK to sale(id).
    """
    _add_sale_column_if_missing(d, "idempotency_key", "TEXT")
    _add_sale_column_if_missing(d, "fingerprint", "TEXT")
    _add_sale_column_if_missing(d, "confirmed", "INTEGER NOT NULL DEFAULT 0")
    d.execute(
        """create table if not exists rejected_uuid(
            idempotency_key TEXT PRIMARY KEY,
            fingerprint TEXT NOT NULL,
            owner TEXT NOT NULL,
            rejection_status TEXT NOT NULL,
            error_code TEXT NOT NULL,
            rejected_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    d.execute(
        "create table if not exists f4_rejected_marker(revision integer primary key check(revision=1))"
    )
    d.execute("insert or ignore into f4_rejected_marker values(1)")
    _apply_f5_extension(d)


def _apply_f6_extension(d):
    """F6 schema extension inside technical v6 (additive/idempotent).

    F6 adds QRIS reconciliation, its audit trail, and QRIS payment evidence.
    The F6 marker is inserted last; if any validation fails the whole upgrade
    transaction rolls back, so a half-applied schema cannot survive.
    """
    tables = {r[0] for r in d.execute("select name from sqlite_master where type='table'")}
    if "qr_reconciliation" not in tables:
        d.execute(
            """create table if not exists qr_reconciliation(
                id integer primary key,
                branch_id text not null default 'PLAJU',
                period text not null,
                pos_qr_total integer not null default 0 check(pos_qr_total >= 0),
                merchant_qr_total integer not null default 0 check(merchant_qr_total >= 0),
                difference integer not null,
                note text,
                created_by text not null,
                created_at text not null default current_timestamp,
                updated_by text not null,
                updated_at text not null default current_timestamp,
                unique(branch_id, period)
            )"""
        )
    if "qr_reconciliation_event" not in tables:
        d.execute(
            """create table if not exists qr_reconciliation_event(
                id integer primary key,
                reconciliation_id integer not null references qr_reconciliation(id) on delete cascade,
                action text not null check(action in ('add','update')),
                actor text not null,
                event_at text not null default current_timestamp,
                pos_qr_total integer not null,
                merchant_qr_total integer not null,
                difference integer not null,
                note text
            )"""
        )
    d.execute(
        "create index if not exists qr_reconciliation_event_reconciliation "
        "on qr_reconciliation_event(reconciliation_id,event_at,id)"
    )
    if "qr_payment_evidence" not in tables:
        d.execute(
            """create table if not exists qr_payment_evidence(
                sale_id text primary key references sale(id) on delete cascade,
                photo_ref text not null unique,
                original_name text not null,
                content_type text not null,
                size_bytes integer not null check(size_bytes > 0),
                sha256 text not null,
                uploaded_by text not null,
                uploaded_at text not null default current_timestamp,
                review_status text not null default 'menunggu'
                    check(review_status in ('menunggu','disetujui','ditolak')),
                reviewed_by text,
                reviewed_at text
            )"""
        )
    d.execute(
        "create index if not exists qr_payment_evidence_uploaded_by "
        "on qr_payment_evidence(uploaded_by,uploaded_at)"
    )
    # mvp.sql may pre-create qr_reconciliation with the legacy column set.
    # Add audit columns additively and backfill legacy rows before validation.
    recon_cols = {r[1] for r in d.execute("pragma table_info(qr_reconciliation)")}
    for name, decl in (
        ("created_by", "TEXT"),
        ("updated_by", "TEXT"),
        ("updated_at", "TEXT"),
    ):
        if name not in recon_cols:
            d.execute(f"alter table qr_reconciliation add column {name} {decl}")
    d.execute(
        "update qr_reconciliation set "
        "created_by=coalesce(nullif(trim(created_by),''),'sistem'), "
        "updated_by=coalesce(nullif(trim(updated_by),''),'sistem'), "
        "updated_at=coalesce(nullif(trim(updated_at),''),created_at) "
        "where created_by is null or trim(created_by)='' "
        "or updated_by is null or trim(updated_by)='' "
        "or updated_at is null or trim(updated_at)=''"
    )
    # Keep the summary view aligned with authoritative sale_item totals.
    d.execute("drop view if exists summary")
    d.execute(_SUMMARY_VIEW_SQL)
    _apply_initial_inventory_extension(d)
    d.execute(
        "create table if not exists f6_schema_marker(revision integer primary key check(revision=1))"
    )
    d.execute("insert or ignore into f6_schema_marker values(?)", (F6_SCHEMA_REVISION,))


def _apply_initial_inventory_extension(d):
    """Tabel aditif v7 untuk saldo awal production dan penanda asal.

    Technical version tetap 7. Tabel production_origin_marker hanya diisi oleh
    jalur initialisasi production baru; database legacy tidak pernah mendapat
    baris origin sehingga tidak dapat memakai saldo awal.
    """
    d.execute(
        """create table if not exists production_origin_marker(
            branch_id text primary key,
            initialized_at text not null default current_timestamp
        )"""
    )
    d.execute(
        """create table if not exists initial_inventory_balance(
            branch_id text primary key,
            operation_id text not null unique,
            payload_fingerprint text not null,
            initialized_at text not null default current_timestamp,
            initialized_by text not null references cashier(user),
            reason text not null check(length(trim(reason)) > 0),
            item_count integer not null check(item_count > 0),
            total_quantity integer not null check(total_quantity >= 0)
        )"""
    )


def _validate_initial_inventory(d):
    tables = {r[0] for r in d.execute("select name from sqlite_master where type='table'")}
    required = {"production_origin_marker", "initial_inventory_balance"}
    if not required <= tables:
        raise MigrationError("Initial inventory tables missing")
    if scalar(d, "select count(*) from production_origin_marker where branch_id<>'PLAJU'") or scalar(
        d, "select count(*) from production_origin_marker"
    ) > 1:
        raise MigrationError("production_origin_marker branch invariant violated")
    if scalar(d, "select count(*) from initial_inventory_balance where branch_id<>'PLAJU'"):
        raise MigrationError("initial_inventory_balance branch invariant violated")
    if scalar(
        d,
        "select count(*) from initial_inventory_balance where trim(operation_id)='' "
        "or trim(payload_fingerprint)='' or trim(initialized_by)='' "
        "or trim(reason)='' or item_count<=0 or total_quantity<0",
    ):
        raise MigrationError("initial_inventory_balance metadata invariant violated")


def _validate_f6(d):
    """Validate F5 invariants plus F6 reconciliation/evidence objects."""
    _validate_v6(d)
    _validate_initial_inventory(d)
    marker = scalar(d, "select revision from f6_schema_marker")
    if marker != F6_SCHEMA_REVISION:
        raise MigrationError("f6_schema_marker revision missing or unknown")
    recon_cols = {r[1] for r in d.execute("pragma table_info(qr_reconciliation)")}
    required_recon = {
        "id", "branch_id", "period", "pos_qr_total", "merchant_qr_total",
        "difference", "note", "created_by", "created_at", "updated_by",
        "updated_at",
    }
    if not required_recon <= recon_cols:
        raise MigrationError("qr_reconciliation columns missing")
    event_cols = {r[1] for r in d.execute("pragma table_info(qr_reconciliation_event)")}
    required_event = {
        "id", "reconciliation_id", "action", "actor", "event_at",
        "pos_qr_total", "merchant_qr_total", "difference", "note",
    }
    if not required_event <= event_cols:
        raise MigrationError("qr_reconciliation_event columns missing")
    evidence_cols = {r[1] for r in d.execute("pragma table_info(qr_payment_evidence)")}
    required_evidence = {
        "sale_id", "photo_ref", "original_name", "content_type", "size_bytes",
        "sha256", "uploaded_by", "uploaded_at", "review_status", "reviewed_by",
        "reviewed_at",
    }
    if not required_evidence <= evidence_cols:
        raise MigrationError("qr_payment_evidence columns missing")
    if d.execute(
        "select count(*) from qr_reconciliation "
        "where difference != pos_qr_total - merchant_qr_total"
    ).fetchone()[0]:
        raise MigrationError("qr_reconciliation difference invariant violated")
    if d.execute(
        "select count(*) from qr_reconciliation "
        "where period is null or length(period) != 7 "
        "or substr(period,5,1) != '-'"
    ).fetchone()[0]:
        raise MigrationError("qr_reconciliation period invariant violated")
    if d.execute(
        "select count(*) from qr_payment_evidence "
        "where photo_ref is null or trim(photo_ref)='' "
        "or sha256 is null or length(sha256) != 64 "
        "or sha256 glob '*[^0-9a-fA-F]*' "
        "or size_bytes is null or size_bytes <= 0 "
        "or content_type is null "
        "or content_type not in ('image/jpeg','image/png','application/pdf')"
    ).fetchone()[0]:
        raise MigrationError("qr_payment_evidence metadata invariant violated")
    if d.execute("pragma foreign_key_check").fetchone():
        raise MigrationError("Foreign key violations detected")
    if scalar(d, "pragma integrity_check") != "ok":
        raise MigrationError("Database integrity verification failed")


def _validate_v6(d):
    """Validate F4 v4.2/v6 schema and invariants after v5 validation."""
    _validate_v5(d)
    marker = scalar(d, "select revision from f4_rejected_marker")
    if marker != F4_REJECTED_REVISION:
        raise MigrationError("f4_rejected_marker revision missing or unknown")
    sale_cols = {r[1] for r in d.execute("pragma table_info(sale)")}
    if not {"idempotency_key", "fingerprint", "confirmed"} <= sale_cols:
        raise MigrationError("sale idempotency columns missing")
    rej_cols = {r[1] for r in d.execute("pragma table_info(rejected_uuid)")}
    required_rej = {
        "idempotency_key",
        "fingerprint",
        "owner",
        "rejection_status",
        "error_code",
        "rejected_at",
    }
    if rej_cols != required_rej:
        raise MigrationError("rejected_uuid columns do not match v4.2 contract")
    if d.execute(
        "select count(*) from rejected_uuid "
        "where trim(idempotency_key)='' or trim(fingerprint)='' "
        "or trim(owner)='' or trim(rejection_status)='' or trim(error_code)=''"
    ).fetchone()[0]:
        raise MigrationError("rejected_uuid metadata invariant violated")
    f5_marker = scalar(d, "select revision from f5_schema_marker")
    if f5_marker != F5_SCHEMA_REVISION:
        raise MigrationError("f5_schema_marker revision missing or unknown")
    corr_cols = {r[1] for r in d.execute("pragma table_info(correction)")}
    required_corr = {
        "id", "reference_type", "reference_id", "reason", "actor", "time",
        "operation_id", "act_koreksi", "refund_method", "refund_amount",
        "payload_fingerprint",
    }
    if not required_corr <= corr_cols:
        raise MigrationError("correction F5 columns missing")
    item_cols = {r[1] for r in d.execute("pragma table_info(correction_item)")}
    required_item = {
        "id", "correction_id", "sale_id", "catalog_id", "qty", "refund_method",
        "refund_amount", "stock_movement_id", "direction", "created_at",
    }
    if not required_item <= item_cols:
        raise MigrationError("correction_item columns missing")
    event_cols = {r[1] for r in d.execute("pragma table_info(stock_discrepancy_event)")}
    required_event = {
        "id", "discrepancy_id", "event", "actor", "event_at", "case_version",
        "book_snapshot", "projected_snapshot", "pending_delta",
        "physical_snapshot", "note", "correction_ref_id",
    }
    if not required_event <= event_cols:
        raise MigrationError("stock_discrepancy_event columns missing")
    if d.execute(
        "select count(*) from correction "
        "where operation_id is not null and trim(operation_id)=''"
    ).fetchone()[0]:
        raise MigrationError("correction empty operation_id invariant violated")
    if d.execute(
        "select count(*) from correction_item "
        "where refund_method is not null "
        "and refund_method not in ('Tunai','Penyesuaian stok')"
    ).fetchone()[0]:
        raise MigrationError("correction_item refund_method domain violated")
    if d.execute("pragma foreign_key_check").fetchone():
        raise MigrationError("Foreign key violations detected")
    if scalar(d, "pragma integrity_check") != "ok":
        raise MigrationError("Database integrity verification failed")


def _validate_v5(d):
    """Validate required v5 objects and discrepancy invariants (AUD-13).

    Runs even when user_version is already 5 so a malformed/incomplete
    schema is detected instead of silently accepted. Read-only; preserves data.
    """
    # Routing F3-EXT: marker revision 1 -> validator EXT penuh; tanpa marker
    # (tabel absen/kosong) validasi legacy di bawah berjalan persis seperti
    # sebelumnya. Marker invalid melempar error di reader (fail closed).
    if _f3_ext_marker_revision(d) is not None:
        _validate_ext(d)
        return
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
    _SUMMARY_VIEW_SQL,
    """CREATE TRIGGER revoke_inactive_cashier AFTER UPDATE OF is_active ON cashier WHEN NEW.is_active=0
       BEGIN DELETE FROM session WHERE user=NEW.user; END""",
    "DELETE FROM session WHERE user IN (SELECT user FROM cashier WHERE is_active=0)",
)


def initialize_database(
    db_path: str | Path, schema_version: int = 5, production: bool = False
) -> None:
    """Initialize the schema for a database file.

    Creates the schema assets directory from the Android SQL assets (read-only
    copy), then runs the v0→v4 upgrade. Synthetic fixtures (owner + cashier
    accounts) are inserted only in development/test mode — never in production.

    schema_version=5 preserves the F3 baseline; 6 applies the F4 v4.2
    rejected_uuid/idempotency migration. The production server uses v7.

    Production mode (production=True):
    - Requires explicit call from production entrypoint
    - Rejects CIHUY_DEV_MODE/CIHUY_TEST_MODE
    - Only initializes a truly fresh database: version 0 AND pristine empty
      schema (no user tables) under BEGIN IMMEDIATE
    - Applies v7 schema directly with PLAJU branch, Dimsum/Lainnya categories,
      five draft packages (0-4) linked to internal component 5 (qty 8),
      ID5 active internal zero stock, no synthetic activity or accounts
    - Idempotent on restart: no re-initialization on existing v7 database
    - Fails closed on malformed or non-pristine schemas

    Raises:
        MigrationError: If the schema cannot be verified or production
            preconditions are not met.
        ValueError: If the database path is unsafe.
    """
    resolved = resolve_database_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)

    # Copy SQL assets read-only into the backend for local use.
    _copy_schema_assets()

    if production:
        _initialize_production(resolved, schema_version)
    else:
        with closing(connect_validated(resolved)) as d:
            upgrade(d, ASSETS_DIR, schema_version)

        # Insert synthetic test fixtures only in development/test mode.
        # Production mode must not silently create default accounts.
        dev_mode = os.environ.get("CIHUY_DEV_MODE", "false").lower() == "true"
        test_mode = os.environ.get("CIHUY_TEST_MODE", "false").lower() == "true"
        if dev_mode or test_mode:
            _insert_fixtures(resolved)


def _initialize_production(db_path: Path, schema_version: int) -> None:
    """Initialize a fresh production database at schema_version (must be 7).

    Preconditions:
    - CIHUY_DEV_MODE and CIHUY_TEST_MODE must be false
    - Database must be version 0 with no user tables (pristine) for fresh init
    - Existing v7 databases are a no-op (no reinit on restart)
    - Applied under BEGIN IMMEDIATE; fails closed on any anomaly
    """
    if schema_version != 7:
        raise MigrationError("Production initialization requires schema_version=7")

    dev_mode = os.environ.get("CIHUY_DEV_MODE", "false").lower() == "true"
    test_mode = os.environ.get("CIHUY_TEST_MODE", "false").lower() == "true"
    if dev_mode or test_mode:
        raise MigrationError("Production initialization rejected: CIHUY_DEV_MODE/CIHUY_TEST_MODE must be false")

    with closing(connect_validated(db_path)) as d:
        upgrade(d, ASSETS_DIR, 7, production=True)


def _production_defaults(d):
    """Hanya untuk volume kosong; tolak data tak terduga, jangan hapus riwayat."""
    if scalar(d, "select count(*) from cashier") or scalar(d, "select count(*) from stock_movement") != 1:
        raise MigrationError("Unexpected production seed")
    for name in ("Dimsum", "Lainnya"):
        d.execute("insert or ignore into product_category(name, is_active) values(?, 1)", (name,))
    drafts = d.execute("""update catalog set is_active=0, stock_mode='shared_pool',
        category_id=(select id from product_category where name='Dimsum' and is_active=1)
        where id between 0 and 4 and is_internal=0""")
    opening = d.execute("""update stock_movement set quantity=0
        where branch_id='PLAJU' and catalog_id=5 and type='awal' and quantity=75""")
    if drafts.rowcount != 5 or opening.rowcount != 1:
        raise MigrationError("Unexpected production catalog or stock")
    d.execute("insert into production_origin_marker(branch_id) values('PLAJU')")


def _copy_schema_assets() -> None:
    """Copy SQL asset files from the Android repo (read-only reference)."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    android_assets = REPO_ROOT.parent / "cihuy-android" / "app" / "src" / "main" / "assets"
    for name in ("ledger.sql", "shift.sql", "delivery.sql", "mvp.sql"):
        src = android_assets / name
        dst = ASSETS_DIR / name
        if src.exists() and not dst.exists():
            dst.write_bytes(src.read_bytes())


_FIXTURE_CREDENTIALS: dict[str, dict[str, str]] = {}


def _insert_fixtures(db_path: str | Path) -> None:
    """Insert synthetic owner and cashier accounts for testing.

    Each database gets freshly generated passwords. They are kept in memory for
    the test process that owns that database; production mode never calls this
    function and no default password is ever used.
    """
    import hashlib
    import secrets

    resolved = Path(db_path).resolve()
    known = _FIXTURE_CREDENTIALS.get(str(resolved), {})

    with closing(connect_validated(db_path)) as d:
        owner_exists = d.execute(
            "select 1 from cashier where user='owner' and is_active=1 limit 1"
        ).fetchone()
        kasir_exists = d.execute(
            "select 1 from cashier where user='kasir' and is_active=1 limit 1"
        ).fetchone()
        if owner_exists and kasir_exists:
            # Keep the existing accounts and their current passwords. Re-running
            # initialization must not rotate credentials underneath live sessions.
            _FIXTURE_CREDENTIALS[str(resolved)] = known
        else:
            passwords = {
                "owner": secrets.token_urlsafe(32),
                "kasir": secrets.token_urlsafe(32),
            }

            def password_hash(p: str, salt: bytes) -> bytes:
                return hashlib.pbkdf2_hmac("sha256", p.encode(), salt, 600000)

            if not owner_exists:
                owner_salt = secrets.token_bytes(16)
                d.execute(
                    "insert or ignore into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
                    ("owner", owner_salt, password_hash(passwords["owner"], owner_salt), "owner"),
                )
            if not kasir_exists:
                kasir_salt = secrets.token_bytes(16)
                d.execute(
                    "insert or ignore into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
                    ("kasir", kasir_salt, password_hash(passwords["kasir"], kasir_salt), "kasir"),
                )
            _FIXTURE_CREDENTIALS[str(resolved)] = passwords
        d.commit()

    # Each test gets a clean login-failure slate; the limiter is process-global.
    from . import auth

    auth._clear_failures("owner")
    auth._clear_failures("kasir")


def _fixture_password(db_path: str | Path, role: str) -> str:
    """Return the random password generated for a test database and role."""
    creds = _FIXTURE_CREDENTIALS.get(str(Path(db_path).resolve()))
    if not creds or not creds.get(role):
        raise RuntimeError(
            f"Fixture credentials for {Path(db_path).resolve()} / {role} are not initialized"
        )
    return creds[role]
