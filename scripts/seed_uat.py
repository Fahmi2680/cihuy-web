#!/usr/bin/env python3
"""Seed an isolated UAT database for final user acceptance testing.

The database path MUST live under ``.local/uat/``. The operational Android
database and any production database are explicitly refused. This script only
creates synthetic accounts, catalog, stock, delivery, sales, product photos,
QRIS evidence and a pending stock discrepancy.

Usage:
    python3 scripts/seed_uat.py --db .local/uat/uat-final.sqlite
    python3 scripts/seed_uat.py --db .local/uat/uat-final.sqlite --force
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sqlite3
import sys
import uuid
from contextlib import closing
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError as exc:  # pragma: no cover
    raise SystemExit("Pillow wajib terpasang untuk membuat foto produk UAT.") from exc

ROOT = Path(__file__).resolve().parents[1]
UAT_ROOT = (ROOT / ".local" / "uat").resolve()
sys.path.insert(0, str(ROOT))


def _resolve_uat_db(raw: str) -> Path:
    resolved = Path(raw).resolve()
    root = str(UAT_ROOT).lower()
    if not str(resolved).lower().startswith(root + os.sep):
        raise SystemExit(
            f"Path database UAT harus berada di bawah {UAT_ROOT}. Ditolak: {resolved}"
        )
    return resolved


def _png(path: Path, label: str, color: tuple[int, int, int]) -> None:
    img = Image.new("RGB", (240, 180), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 239, 179), outline=(255, 255, 255), width=4)
    draw.text((18, 70), label, fill=(255, 255, 255))
    img.save(path, format="PNG")


def _jpg(path: Path, label: str, color: tuple[int, int, int]) -> None:
    img = Image.new("RGB", (240, 180), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 239, 179), outline=(255, 255, 255), width=4)
    draw.text((18, 70), label, fill=(255, 255, 255))
    img.save(path, format="JPEG", quality=88)


def seed(db: Path) -> None:
    os.environ["CIHUY_DEV_MODE"] = "true"

    from backend import schema
    from backend.database import connect_validated

    schema.initialize_database(db, schema_version=7)

    photos_dir = db.parent / "product_photos"
    qris_dir = db.parent / "photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    qris_dir.mkdir(parents=True, exist_ok=True)

    # Deterministic synthetic image file names (safe regex for product photo).
    photo_files = {
        0: photos_dir / "uat-dimsum-mentai.png",
        6: photos_dir / "uat-es-teh-manis.png",
        7: photos_dir / "uat-dimsum-ayam.png",
    }
    _png(photo_files[0], "Dimsum Mentai", (180, 60, 40))
    _png(photo_files[6], "Es Teh Manis", (40, 120, 160))
    _png(photo_files[7], "Dimsum Ayam", (80, 130, 60))

    qris_file = qris_dir / "uat-qris-sale-002.jpg"
    _jpg(qris_file, "QRIS UAT", (90, 60, 140))
    qris_bytes = qris_file.read_bytes()
    qris_sha = hashlib.sha256(qris_bytes).hexdigest()

    with closing(connect_validated(db)) as d, d:
        d.execute(
            "insert or ignore into branch(id,name,is_active) values('PLAJU','Dimsum Mentai Cihuy Plaju',1)"
        )
        d.execute("insert or ignore into site(branch_id) values('PLAJU')")

        for category_name in ("Dimsum", "Minuman", "Lainnya"):
            d.execute(
                "insert or ignore into product_category(name,is_active) values(?,1)",
                (category_name,),
            )
        categories = {
            row["name"]: int(row["id"])
            for row in d.execute("select id,name from product_category")
        }

        products = [
            (0, "Dimsum Mentai", 20000, "paket", "pcs", "shared_pool", 0, categories["Dimsum"]),
            (1, "Dimsum Mentai Keju", 25000, "paket", "pcs", "shared_pool", 0, categories["Dimsum"]),
            (2, "Dimsum Mentai Mozarella", 28000, "paket", "pcs", "shared_pool", 0, categories["Dimsum"]),
            (3, "Dimsum Mix", 30000, "paket", "pcs", "shared_pool", 0, categories["Dimsum"]),
            (4, "Dimsum Bakar", 20000, "paket", "pcs", "shared_pool", 0, categories["Dimsum"]),
            (5, "Stok Gabungan Dimsum", 0, "paket", "pcs", "independent", 1, categories["Dimsum"]),
            (6, "Es Teh Manis", 5000, "eceran", "gelas", "independent", 0, categories["Minuman"]),
            (7, "Dimsum Ayam", 22000, "eceran", "porsi", "independent", 0, categories["Dimsum"]),
            (8, "Dimsum Udang", 26000, "eceran", "porsi", "independent", 0, categories["Dimsum"]),
            (9, "Paket Hemat 5 pcs", 18000, "paket", "pcs", "shared_pool", 0, categories["Dimsum"]),
        ]
        for product_id, name, price, ptype, unit, mode, internal, category_id in products:
            d.execute(
                "insert or ignore into catalog(id,name,price,branch_id,type,unit,is_active,photo_ref,category_id,stock_mode,is_internal) "
                "values(?,?,?,'PLAJU',?,?,1,NULL,?,?,?)",
                (product_id, name, price, ptype, unit, category_id, mode, internal),
            )
            d.execute(
                "update catalog set name=?,price=?,branch_id='PLAJU',type=?,unit=?,is_active=1,"
                "category_id=?,stock_mode=?,is_internal=?,photo_ref=? where id=?",
                (
                    name,
                    price,
                    ptype,
                    unit,
                    category_id,
                    mode,
                    internal,
                    f"product_photos/{photo_files[product_id].name}"
                    if product_id in photo_files
                    else None,
                    product_id,
                ),
            )

        package_components = {0: 8, 1: 8, 2: 8, 3: 8, 4: 8, 9: 5}
        for package_id, quantity in package_components.items():
            d.execute(
                "insert or ignore into package_composition(package_id,component_id,quantity) values(?,5,?)",
                (package_id, quantity),
            )
            d.execute(
                "update package_composition set quantity=? where package_id=? and component_id=5",
                (quantity, package_id),
            )

        # Synthetic opening stock.
        d.execute(
            "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
            "values('PLAJU',5,'awal',500,'sistem',NULL,'Stok awal sintetis UAT')"
        )
        d.execute(
            "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
            "values('PLAJU',6,'awal',120,'sistem',NULL,'Stok awal sintetis UAT')"
        )
        d.execute(
            "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
            "values('PLAJU',7,'awal',80,'sistem',NULL,'Stok awal sintetis UAT')"
        )
        d.execute(
            "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
            "values('PLAJU',8,'awal',40,'sistem',NULL,'Stok awal sintetis UAT')"
        )

        # Open shift for kasir while seeding delivery and sales.
        cur = d.execute(
            "insert into duty(user,slot,opened,sys_open,phys_open,float_cash,closed,sys_close,phys_close,expenses,deposit,branch_id) "
            "values('kasir','Pagi','2026-12-15 08:00:00',200,200,150000,NULL,NULL,NULL,NULL,NULL,'PLAJU')"
        )
        duty_id = int(cur.lastrowid)

        delivery_ref = "KRM-UAT-001"
        d.execute(
            "insert into delivery(duty_id,ref,receiver,source,received_at,note) "
            "values(?,?,?,?,?,?)",
            (
                duty_id,
                delivery_ref,
                "kasir",
                "Kiriman owner",
                "2026-12-15 09:00:00",
                "Contoh kiriman multi-item UAT",
            ),
        )
        delivery_items = [
            (6, 24, "Es Teh Manis", "gelas"),
            (7, 12, "Dimsum Ayam", "porsi"),
            (8, 10, "Dimsum Udang", "porsi"),
        ]
        for catalog_id, quantity, historical_name, unit_snapshot in delivery_items:
            movement = d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',?,'masuk',?,'kasir',?,?)",
                (catalog_id, quantity, delivery_ref, "Stok masuk kiriman"),
            )
            d.execute(
                "insert into delivery_item(duty_id,ref,catalog_id,quantity,historical_name,unit_snapshot,stock_movement_id) "
                "values(?,?,?,?,?,?,?)",
                (
                    duty_id,
                    delivery_ref,
                    catalog_id,
                    quantity,
                    historical_name,
                    unit_snapshot,
                    int(movement.lastrowid),
                ),
            )

        def insert_sale(
            sale_id: str,
            payment_method: str,
            cash: int,
            qr: int,
            received: int,
            created: str,
            items: list[tuple[int, int, int, str]],
            stock_moves: list[tuple[int, int]],
            qr_photo_ref: str | None = None,
        ) -> None:
            legacy = "QRIS" if payment_method == "QRIS" else "Tunai"
            d.execute(
                "insert into sale(id,duty_id,seller,branch_id,menu,qty,method,received,payment_method,"
                "cash_amount,qr_amount,qr_photo_ref,status,confirmed,created,idempotency_key,fingerprint) "
                "values(?,?,?,'PLAJU',0,?,?,?,?,?,?,?, 'aktif',1,?,?,?)",
                (
                    sale_id,
                    duty_id,
                    "kasir",
                    sum(qty for _, qty, _, _ in items),
                    legacy,
                    received,
                    payment_method,
                    cash,
                    qr,
                    qr_photo_ref,
                    created,
                    sale_id,
                    f"uat-seed:{sale_id}",
                ),
            )
            for catalog_id, qty, price, name in items:
                d.execute(
                    "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal,historical_name) "
                    "values(?,?,?,?,?,?)",
                    (sale_id, catalog_id, qty, price, price * qty, name),
                )
            for holder_id, quantity in stock_moves:
                d.execute(
                    "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                    "values('PLAJU',?,'keluar',?,'kasir',?,?)",
                    (
                        holder_id,
                        quantity,
                        sale_id,
                        "Penjualan paket" if holder_id == 5 else "Penjualan eceran",
                    ),
                )

        insert_sale(
            "UAT-SALE-001",
            "Tunai",
            20000,
            0,
            25000,
            "2026-12-15 10:00:00",
            [(0, 1, 20000, "Dimsum Mentai")],
            [(5, 8)],
        )
        insert_sale(
            "UAT-SALE-002",
            "QRIS",
            0,
            10000,
            10000,
            "2026-12-15 11:00:00",
            [(6, 2, 5000, "Es Teh Manis")],
            [(6, 2)],
            qr_photo_ref="photos/uat-qris-sale-002.jpg",
        )
        insert_sale(
            "UAT-SALE-003",
            "Kombinasi",
            12000,
            18000,
            30000,
            "2026-12-15 12:00:00",
            [(1, 1, 25000, "Dimsum Mentai Keju"), (6, 1, 5000, "Es Teh Manis")],
            [(5, 8), (6, 1)],
        )

        d.execute(
            "insert into qr_payment_evidence(sale_id,photo_ref,original_name,content_type,size_bytes,sha256,"
            "uploaded_by,uploaded_at,review_status) values(?,?,?,?,?,?,?,?,?)",
            (
                "UAT-SALE-002",
                "photos/uat-qris-sale-002.jpg",
                "uat-qris-sale-002.jpg",
                "image/jpeg",
                len(qris_bytes),
                qris_sha,
                "kasir",
                "2026-12-15 11:05:00",
                "menunggu",
            ),
        )

        # Close the seeded shift after sales have been inserted.
        d.execute(
            "update duty set closed='2026-12-15 17:00:00',sys_close=200,phys_close=200,expenses=5000,deposit=0 where id=?",
            (duty_id,),
        )

        # Pending stock discrepancy for catalog 8 (independent stock).
        # Opening 40 + delivery 10 = 50; physical count 48 -> -2.
        d.execute(
            "insert into stock_discrepancy(duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,reporter,"
            "reported_at,check_status,catalog_id,anchor_physical,anchor_book_stock,case_version) "
            "values(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                duty_id,
                50,
                48,
                -2,
                "Selisih hitung stok sintetis UAT",
                "kasir",
                "2026-12-15 16:30:00",
                "pending",
                8,
                48,
                50,
                1,
            ),
        )

        d.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed isolated UAT database")
    parser.add_argument("--db", required=True, help="Path under .local/uat/")
    parser.add_argument("--force", action="store_true", help="Replace an existing UAT database")
    args = parser.parse_args()

    db = _resolve_uat_db(args.db)
    if db.exists():
        if not args.force:
            raise SystemExit(f"Database UAT sudah ada: {db}. Gunakan --force untuk membuat ulang.")
        db.unlink()
    db.parent.mkdir(parents=True, exist_ok=True)
    seed(db)
    print(f"UAT database siap: {db}")
    print("Akun demo: owner / owner_pass_test_fixture_2026")
    print("Akun demo: kasir / kasir_pass_test_fixture_2026")


if __name__ == "__main__":
    main()
