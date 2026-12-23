"""Eksplisit menandai origin production pada database v7 yang dibuat sebelum fitur saldo awal.

Tidak melakukan reset, reseed, menghapus, atau mengubah akun/katalog/stok.
Hanya menambahkan baris production_origin_marker setelah bukti database
production baru terverifikasi dan konfirmasi operator diberikan (--confirm).
Database yang sudah memiliki aktivitas operasional atau bukan default
production ditolak forever (fail-closed).
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from contextlib import closing
from typing import Any

from backend import initial_inventory, schema
from backend.bootstrap_owner import _check_production_env
from backend.database import connect_validated

BRANCH = "PLAJU"
EXPECTED_REASON = "Stok awal gabungan dimsum"


class OriginMigrationError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _scalar(d: sqlite3.Connection, sql: str, args: tuple[Any, ...] = ()) -> Any:
    row = d.execute(sql, args).fetchone()
    return row[0] if row else None


def _evidence(d: sqlite3.Connection) -> dict[str, Any]:
    """Kembalikan bukti terverifikasi; raise bila database tidak aman."""
    if _scalar(d, "select count(*) from production_origin_marker where branch_id=?", (BRANCH,)):
        return {"already": True}
    if _scalar(d, "select count(*) from initial_inventory_balance"):
        raise OriginMigrationError(
            "UNSAFE_STATE",
            "Saldo awal sudah tercatat tetapi marker origin tidak ada; perbaikan manual ditolak",
        )
    activities = initial_inventory._activity_counts(d)
    active = {name: value for name, value in activities.items() if value}
    if active:
        raise OriginMigrationError(
            "OPERATIONAL_ACTIVITY",
            "Database sudah memiliki aktivitas operasional: " + ", ".join(sorted(active)),
        )
    movements = d.execute(
        "select branch_id,catalog_id,type,quantity,actor,reference_id,reason "
        "from stock_movement order by id"
    ).fetchall()
    if len(movements) != 1:
        raise OriginMigrationError("UNSAFE_MOVEMENTS", "Riwayat mutasi bukan default production baru")
    row = movements[0]
    if (row[0], row[1], row[2], row[3], row[4], row[5], row[6]) != (
        BRANCH, 5, "awal", 0, "sistem", None, EXPECTED_REASON,
    ):
        raise OriginMigrationError("UNSAFE_MOVEMENTS", "Mutasi awal tidak sesuai default production")
    if _scalar(d, "select count(*) from catalog where branch_id=? and id between 0 and 4 "
                  "and is_internal=0 and stock_mode='shared_pool'", (BRANCH,)) != 5:
        raise OriginMigrationError("UNSAFE_CATALOG", "Lima paket default production tidak sesuai")
    if _scalar(d, "select count(*) from catalog where id=5 and branch_id=? "
                  "and is_internal=1 and is_active=1 and stock_mode='independent'", (BRANCH,)) != 1:
        raise OriginMigrationError("UNSAFE_CATALOG", "Produk internal ID 5 tidak sesuai default production")
    if _scalar(d, "select count(*) from product_category where name='Dimsum' and is_active=1") != 1 or \
       _scalar(d, "select count(*) from product_category where name='Lainnya' and is_active=1") != 1:
        raise OriginMigrationError("UNSAFE_CATEGORY", "Kategori default production tidak tersedia")
    if _scalar(d, "select count(*) from catalog where branch_id=? and id between 0 and 4 "
                  "and category_id=(select id from product_category where name='Dimsum' and is_active=1)",
               (BRANCH,)) != 5:
        raise OriginMigrationError("UNSAFE_CATEGORY", "Paket default tidak terhubung ke kategori Dimsum")
    if _scalar(d, "select count(*) from package_composition where component_id=5 "
                  "and package_id between 0 and 4 and quantity=8") != 5:
        raise OriginMigrationError("UNSAFE_COMPOSITION", "Komposisi default 8 buah tidak sesuai")
    if _scalar(d, "select count(*) from branch where id=?", (BRANCH,)) != 1:
        raise OriginMigrationError("UNSAFE_BRANCH", "Cabang pilot PLAJU tidak ditemukan")
    return {"already": False, "movements": 1, "activity_tables_checked": len(activities)}


def migrate(db_path) -> dict[str, Any]:
    """Migrasi eksplisit: menambah origin marker saja, atomik, tanpa data lain."""
    # Additive extension untuk DB v7 pre-fitur; tidak mengisi marker/default.
    schema.initialize_database(db_path, schema_version=7, production=True)
    with closing(connect_validated(db_path)) as d:
        d.execute("BEGIN IMMEDIATE")
        try:
            evidence = _evidence(d)
            if evidence.get("already"):
                d.rollback()
                return {"ok": True, "migrated": False, "already": True}
            d.execute(
                "insert into production_origin_marker(branch_id, initialized_at) "
                "values(?, current_timestamp)",
                (BRANCH,),
            )
            d.commit()
        except Exception:
            d.rollback()
            raise
    return {"ok": True, "migrated": True, "already": False, "evidence": evidence}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Wajib: konfirmasi operator untuk menandai origin production",
    )
    args = parser.parse_args(argv)
    if not args.confirm:
        print("Gunakan --confirm setelah memverifikasi bukti database production.", file=sys.stderr)
        return 2
    try:
        _data_root, db_path = _check_production_env()
    except SystemExit as exc:
        print(f"Migrasi ditolak: {exc}", file=sys.stderr)
        return 1
    try:
        result = migrate(db_path)
    except OriginMigrationError as exc:
        print(f"Migrasi ditolak ({exc.code}): {exc.message}", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, sqlite3.Error, schema.MigrationError) as exc:
        print("Migrasi ditolak: database production v7 tidak dapat diverifikasi.", file=sys.stderr)
        return 1
    if result.get("already"):
        print("Marker origin production sudah ada; tidak ada perubahan.")
    else:
        print("Marker origin production berhasil ditambahkan; data lain tidak diubah.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
