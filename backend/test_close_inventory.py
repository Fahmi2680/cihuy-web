"""Regression tests for complete per-holder close-shift inventory audit (P0)."""

from __future__ import annotations

from contextlib import closing

from backend import schema
from backend.database import connect_validated
from backend.test_f3_ext_migration import _ExtBase, _mode, _site


class CloseInventoryTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db, schema_version=7)
        with closing(connect_validated(self.db)) as d, d:
            # Ensure the standard internal holder plus one extra independent product exist.
            d.execute(
                "insert or ignore into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(5,'Stok Gabungan Dimsum',0,'PLAJU','paket','pcs',1,'independent',1)"
            )
            d.execute(
                "insert or ignore into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(400,'Produk Holder Uji',10000,'PLAJU','eceran','porsi',1,'independent',0)"
            )
            if not d.execute("select 1 from stock_movement where catalog_id=5 and type='awal'").fetchone():
                d.execute(
                    "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                    "values('PLAJU',5,'awal',75,'sistem',NULL,'Stok awal uji')"
                )
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',400,'awal',50,'sistem',NULL,'Stok awal uji')"
            )

    def test_preview_and_close_record_all_independent_holders(self):
        with _site(self.db) as httpd:
            self._httpd = httpd
            kasir = self._login(httpd, "kasir")
            status, body, _ = self._call(
                kasir,
                "open",
                {
                    "slot": "Pagi",
                    "incoming": 0,
                    "inventory_counts": [
                        {"catalog_id": 5, "physical_quantity": 75},
                        {"catalog_id": 400, "physical_quantity": 50},
                    ],
                    "float_cash": 0,
                },
            )
            self.assertEqual(status, 200, body)
            duty_id = int(self._q("select max(id) from duty")[0][0])

            status, preview, _ = self._call(kasir, "preview-close", {"shift": duty_id})
            self.assertEqual(status, 200, preview)
            inventory = {row["catalog_id"]: row for row in preview["inventory"]}
            self.assertEqual(set(inventory), {5, 400})
            self.assertEqual(inventory[5]["system_quantity"], 75)
            self.assertEqual(inventory[400]["system_quantity"], 50)
            self.assertEqual(inventory[400]["unit"], "porsi")

            status, closed, _ = self._call(
                kasir,
                "close",
                {
                    "shift": duty_id,
                    "expenses": 0,
                    "deposit": 0,
                    "idempotency_key": "close-multi-holder",
                    "reason": "Selisih holder uji",
                    "preview_expected": preview["expected"],
                    "preview_stock": preview["stock"],
                    "inventory_counts": [
                        {"catalog_id": 5, "physical_quantity": 75},
                        {"catalog_id": 400, "physical_quantity": 45},
                    ],
                    "preview_inventory": [
                        {"catalog_id": row["catalog_id"], "system_quantity": row["system_quantity"]}
                        for row in preview["inventory"]
                    ],
                },
            )
            self.assertEqual(status, 200, closed)
            self.assertEqual(closed["phys_diff"], 0)
            with closing(connect_validated(self.db)) as d:
                rows = d.execute(
                    "select catalog_id,system_quantity,physical_quantity,difference "
                    "from duty_inventory_count where duty_id=? and stage='close' order by catalog_id",
                    (duty_id,),
                ).fetchall()
                self.assertEqual(
                    [tuple(r) for r in rows],
                    [(5, 75, 75, 0), (400, 50, 45, -5)],
                )
                disc = d.execute(
                    "select catalog_id,sys_stock_at_audit,phys_stock_at_audit,diff,check_status,"
                    "inventory_count_id from stock_discrepancy where duty_id=?",
                    (duty_id,),
                ).fetchone()
                self.assertIsNotNone(disc)
                self.assertEqual(disc[0], 400)
                self.assertEqual((disc[1], disc[2], disc[3], disc[4]), (50, 45, -5, "pending"))
                count_row = d.execute(
                    "select stage,catalog_id from duty_inventory_count where id=?",
                    (disc[5],),
                ).fetchone()
                self.assertEqual(tuple(count_row), ("close", 400))
