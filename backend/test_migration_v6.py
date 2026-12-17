"""F4 schema v6 migration tests: fresh v6, v5->v6 additive upgrade, and
historical sale preservation. All databases are isolated fixtures.
"""

from __future__ import annotations

import sqlite3
import unittest
from contextlib import closing

from backend import schema
from backend.database import connect_validated
from backend.test_f3_ext_migration import _ExtBase, _mode


class MigrationV6Tests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db, schema_version=5)

    def _add_catalog(self, catalog_id: int, name: str) -> None:
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into catalog(id,name,price,type,unit,stock_mode,is_internal,is_active) "
                "values(?,?,1000,'eceran','pcs','independent',0,1)",
                (catalog_id, name),
            )

    def _insert_historical_sale(self, key: str) -> None:
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into duty(id,user,slot,opened,sys_open,phys_open,float_cash,closed) "
                "values(999,'kasir','Pagi','2026-12-17 08:00:00','2026-12-17 08:00:00',"
                "'2026-12-17 08:00:00',0,NULL)"
            )
            d.execute(
                "insert into sale(id,duty_id,seller,branch_id,menu,qty,method,received,created) "
                "values(?,999,'kasir','PLAJU',0,1,'Tunai',10000,'2026-12-17 09:00:00')",
                (key,),
            )
            d.execute(
                "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal,historical_name) "
                "values(?,6,1,10000,10000,'Bahan Lama')",
                (key,),
            )

    def test_fresh_v6_schema(self):
        path = str(self.db) + ".fresh"
        schema.initialize_database(path, schema_version=6)
        try:
            with closing(connect_validated(path)) as d:
                self.assertEqual(d.execute("pragma user_version").fetchone()[0], 6)
                sale_cols = {r[1] for r in d.execute("pragma table_info(sale)")}
                self.assertTrue({"idempotency_key", "fingerprint", "confirmed"} <= sale_cols)
                rejected_cols = {r[1] for r in d.execute("pragma table_info(rejected_uuid)")}
                self.assertTrue(
                    {"idempotency_key", "fingerprint", "owner", "rejection_status", "error_code", "rejected_at"}
                    <= rejected_cols
                )
                self.assertEqual(
                    d.execute("select revision from f4_rejected_marker").fetchone()[0],
                    schema.F4_REJECTED_REVISION,
                )
                self.assertEqual(d.execute("pragma integrity_check").fetchone()[0], "ok")
        finally:
            try:
                sqlite3.connect(path).close()
            except OSError:
                pass

    def test_v5_to_v6_additive_and_preserves_history(self):
        self._add_catalog(6, "Bahan Lama")
        self._insert_historical_sale("old-key")
        before_sale = self._q("select catalog_id,quantity,historical_price,subtotal,historical_name from sale_item where sale_id='old-key'")
        before_stock = self._q("select count(*) from stock_movement")
        with closing(connect_validated(self.db)) as d:
            schema.upgrade(d, schema.ASSETS_DIR, 6)
            version = d.execute("pragma user_version").fetchone()[0]
        self.assertEqual(version, 6)
        after_sale = self._q("select catalog_id,quantity,historical_price,subtotal,historical_name from sale_item where sale_id='old-key'")
        self.assertEqual(before_sale, after_sale)
        self.assertEqual(self._q("select count(*) from stock_movement")[0][0], before_stock[0][0])
        row = self._q("select idempotency_key,fingerprint,confirmed from sale where id='old-key'")[0]
        self.assertIsNone(row[0])
        self.assertIsNone(row[1])
        self.assertEqual(row[2], 0)
        rejected = self._q("select count(*) from rejected_uuid")[0][0]
        self.assertEqual(rejected, 0)
        self.assertEqual(
            self._q("select revision from f4_rejected_marker")[0][0],
            schema.F4_REJECTED_REVISION,
        )

    def test_default_is_still_v5(self):
        path = str(self.db) + ".default"
        schema.initialize_database(path)
        with closing(connect_validated(path)) as d:
            self.assertEqual(d.execute("pragma user_version").fetchone()[0], 5)
            tables = {r[0] for r in d.execute("select name from sqlite_master where type='table'")}
            self.assertNotIn("rejected_uuid", tables)


if __name__ == "__main__":
    unittest.main()