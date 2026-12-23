"""Uji migrasi origin production eksplisit untuk database v7 pre-fitur."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
import secrets
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import initial_inventory, migrate_production_origin as migration, schema
from backend.bootstrap_owner import create_owner
from backend.database import DEFAULT_TEST_DIR, connect_validated


class OriginMigrationTests(unittest.TestCase):
    def setUp(self):
        DEFAULT_TEST_DIR.mkdir(parents=True, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix="origin-migration-", dir=DEFAULT_TEST_DIR))
        self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))
        self.db = self.root / "production.sqlite"
        self.enterContext(patch.dict(os.environ, {
            "CIHUY_DATA_ROOT": str(self.root),
            "CIHUY_DB_PATH": str(self.db),
            "CIHUY_DEV_MODE": "false",
            "CIHUY_TEST_MODE": "false",
        }))
        schema.initialize_database(self.db, 7, production=True)
        self.owner_pw = secrets.token_urlsafe(24)
        self.assertTrue(create_owner("owner", self.owner_pw)["ok"])

    def drop_origin_tables(self):
        with closing(connect_validated(self.db)) as d, d:
            d.execute("drop table initial_inventory_balance")
            d.execute("drop table production_origin_marker")

    def delete_origin(self):
        with closing(connect_validated(self.db)) as d, d:
            d.execute("delete from production_origin_marker")

    def snapshot(self):
        tables = (
            "branch", "cashier", "catalog", "product_category",
            "package_composition", "stock_movement",
            "session", "duty", "sale", "delivery", "correction", "stock_discrepancy",
        )
        with closing(connect_validated(self.db)) as d:
            existing = {r[0] for r in d.execute("select name from sqlite_master where type='table'")}
            data = {
                table: [list(row) for row in d.execute(f"select * from {table} order by rowid")]
                for table in tables if table in existing
            }
        payload = json.dumps(data, sort_keys=True, ensure_ascii=False, default=lambda value: value.hex() if isinstance(value, bytes) else str(value))
        return hashlib.sha256(payload.encode()).hexdigest()

    def test_old_v7_without_new_tables_migrates_preserving_all_data(self):
        self.drop_origin_tables()
        before = self.snapshot()
        result = migration.migrate(self.db)
        self.assertTrue(result["ok"])
        self.assertTrue(result["migrated"])
        self.assertFalse(result["already"])
        self.assertEqual(before, self.snapshot())
        with closing(connect_validated(self.db)) as d:
            self.assertEqual(d.execute("select count(*) from production_origin_marker").fetchone()[0], 1)
            self.assertEqual(d.execute("select count(*) from initial_inventory_balance").fetchone()[0], 0)
            cb = initial_inventory.status(d)
            self.assertTrue(cb["origin_initialized"])
            self.assertTrue(cb["eligible"])
        status, payload = initial_inventory.record(str(self.db), {"user": "owner", "role": "owner"}, {
            "action": "record", "operation_id": "migration-record-01",
            "items": [{"catalog_id": 5, "quantity": 100}],
        })
        self.assertEqual(status, 200, payload)
        self.assertEqual(initial_inventory.status(connect_validated(self.db))["total_quantity"], 100)

    def test_existing_origin_is_idempotent_and_does_not_change_timestamp(self):
        with closing(connect_validated(self.db)) as d:
            stamp = d.execute("select initialized_at from production_origin_marker").fetchone()[0]
        result = migration.migrate(self.db)
        self.assertTrue(result["ok"])
        self.assertFalse(result["migrated"])
        self.assertTrue(result["already"])
        with closing(connect_validated(self.db)) as d:
            self.assertEqual(d.execute("select initialized_at from production_origin_marker").fetchone()[0], stamp)
            self.assertEqual(d.execute("select count(*) from production_origin_marker").fetchone()[0], 1)

    def test_legacy_dev_database_rejected_without_changing_history(self):
        legacy = self.root / "legacy.sqlite"
        with patch.dict(os.environ, {"CIHUY_DEV_MODE": "true", "CIHUY_TEST_MODE": "true"}):
            schema.initialize_database(legacy, 7)
        with closing(connect_validated(legacy)) as d:
            before = [list(r) for r in d.execute("select * from stock_movement order by id")]
        with self.assertRaises(migration.OriginMigrationError) as ctx:
            migration.migrate(legacy)
        self.assertIn(ctx.exception.code, {"UNSAFE_MOVEMENTS", "UNSAFE_CATALOG"})
        with closing(connect_validated(legacy)) as d:
            after = [list(r) for r in d.execute("select * from stock_movement order by id")]
            self.assertEqual(before, after)
            self.assertEqual(d.execute("select count(*) from production_origin_marker").fetchone()[0], 0)

    def test_operational_activity_rejected(self):
        self.delete_origin()
        with closing(connect_validated(self.db)) as d, d:
            d.execute("insert into duty(user,slot,sys_open,phys_open,float_cash) "
                      "values('owner','Pagi',0,0,0)")
        before = self.snapshot()
        with self.assertRaises(migration.OriginMigrationError) as ctx:
            migration.migrate(self.db)
        self.assertEqual(ctx.exception.code, "OPERATIONAL_ACTIVITY")
        self.assertEqual(before, self.snapshot())
        with closing(connect_validated(self.db)) as d:
            self.assertEqual(d.execute("select count(*) from production_origin_marker").fetchone()[0], 0)

    def test_nonpristine_movements_or_catalog_rejected(self):
        self.delete_origin()
        with closing(connect_validated(self.db)) as d, d:
            d.execute("insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reason) "
                      "values('PLAJU',5,'masuk',1,'owner','tambahan manual')")
        with self.assertRaises(migration.OriginMigrationError) as ctx:
            migration.migrate(self.db)
        self.assertEqual(ctx.exception.code, "UNSAFE_MOVEMENTS")

        self.setUp()
        self.delete_origin()
        with closing(connect_validated(self.db)) as d, d:
            d.execute("delete from package_composition where package_id=0")
        with self.assertRaises(migration.OriginMigrationError) as ctx:
            migration.migrate(self.db)
        self.assertEqual(ctx.exception.code, "UNSAFE_COMPOSITION")
        with closing(connect_validated(self.db)) as d:
            self.assertEqual(d.execute("select count(*) from production_origin_marker").fetchone()[0], 0)

    def test_existing_initial_balance_without_origin_is_rejected(self):
        self.delete_origin()
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into initial_inventory_balance(branch_id,operation_id,payload_fingerprint,"
                "initialized_by,reason,item_count,total_quantity) values('PLAJU',?,?,?,?,1,0)",
                ("origin-conflict-01", "f" * 64, "owner", "Saldo awal"),
            )
        with self.assertRaises(migration.OriginMigrationError) as ctx:
            migration.migrate(self.db)
        self.assertEqual(ctx.exception.code, "UNSAFE_STATE")
        with closing(connect_validated(self.db)) as d:
            self.assertEqual(d.execute("select count(*) from production_origin_marker").fetchone()[0], 0)
            self.assertEqual(d.execute("select count(*) from initial_inventory_balance").fetchone()[0], 1)

    def test_cli_requires_confirm_then_migrates(self):
        self.delete_origin()
        self.assertEqual(migration.main([]), 2)
        with closing(connect_validated(self.db)) as d:
            self.assertEqual(d.execute("select count(*) from production_origin_marker").fetchone()[0], 0)
        self.assertEqual(migration.main(["--confirm"]), 0)
        with closing(connect_validated(self.db)) as d:
            self.assertEqual(d.execute("select count(*) from production_origin_marker").fetchone()[0], 1)

if __name__ == "__main__":
    unittest.main()
