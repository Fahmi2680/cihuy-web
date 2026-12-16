"""Regression tests for schema v4.1 migration (v4→v5) and idempotency.

Uses isolated synthetic databases under .local/test/ and never the operational
or Android database.
"""
from contextlib import closing
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import schema
from backend.database import DEFAULT_TEST_DIR, connect_validated


class MigrationTests(unittest.TestCase):
    def setUp(self):
        fixtures = DEFAULT_TEST_DIR / "fixtures"
        fixtures.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix="f3-migration-", dir=fixtures)
        self.addCleanup(self.tmp.cleanup)
        self.enterContext(patch.object(schema, "_copy_schema_assets"))  # Pakai aset SQL repo web saja.
        self.db = Path(self.tmp.name) / "migration.sqlite"
        # Fixture accounts are opt-in; enable them only for this isolated test DB.
        self._old_dev = os.environ.get("CIHUY_DEV_MODE")
        self._old_test = os.environ.get("CIHUY_TEST_MODE")
        os.environ["CIHUY_DEV_MODE"] = "true"
        os.environ["CIHUY_TEST_MODE"] = "true"
        self.addCleanup(self._restore_modes)

    def _restore_modes(self):
        for key, value in (("CIHUY_DEV_MODE", self._old_dev), ("CIHUY_TEST_MODE", self._old_test)):
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _columns(self):
        with closing(connect_validated(self.db)) as d:
            return {r["name"] for r in d.execute("pragma table_info(stock_discrepancy)")}

    def _version(self):
        with closing(connect_validated(self.db)) as d:
            return d.execute("pragma user_version").fetchone()[0]

    def _create_v4_fixture(self):
        # Start from a real pre-F3-EXT v5 database, then remove the v4.1 table and stamp v4.
        # _apply_f3_ext dinonaktifkan hanya saat membentuk fixture pra-EXT agar
        # jalur upgrade v4 yang diuji menjalankan aktivasi EXT secara nyata.
        with patch.object(schema, "_apply_f3_ext", lambda d: None):
            schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d, d:
            d.execute("drop table if exists stock_discrepancy")
            d.execute("pragma user_version=4")
        self.assertEqual(self._version(), 4)
        self.assertNotIn("stock_discrepancy", self._columns())

    def test_fresh_initialization_is_v5_with_ext_columns(self):
        schema.initialize_database(self.db)
        self.assertEqual(self._version(), 5)
        # 14 kolom legacy v4.1 + 9 kolom F3-EXT (catalog_id..superseded_by_id).
        self.assertEqual(len(self._columns()), 23)
        self.assertIn("idempotency_key", self._columns())
        self.assertIn("catalog_id", self._columns())

    def test_v4_upgrade_adds_discrepancy_and_stamps_v5(self):
        self._create_v4_fixture()
        with closing(connect_validated(self.db)) as d:
            schema.upgrade(d, schema.ASSETS_DIR)
        self.assertEqual(self._version(), 5)
        self.assertEqual(len(self._columns()), 23)
        self.assertIn("check_status", self._columns())
        self.assertIn("idempotency_key", self._columns())

    def test_repeated_upgrade_is_idempotent(self):
        schema.initialize_database(self.db)
        before = self._version()
        with closing(connect_validated(self.db)) as d:
            schema.upgrade(d, schema.ASSETS_DIR)
        with closing(connect_validated(self.db)) as d:
            schema.upgrade(d, schema.ASSETS_DIR)
        self.assertEqual(self._version(), before)
        self.assertEqual(len(self._columns()), 23)

    def test_discrepancy_idempotency_key_is_unique(self):
        schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into duty(user,slot,sys_open,phys_open,float_cash) values('owner','Pagi',100,100,50000)"
            )
            duty_id = d.execute("select id from duty order by id desc limit 1").fetchone()[0]
            d.execute(
                "insert into stock_discrepancy(duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,"
                "reporter,reported_at,idempotency_key) values(?,100,90,-10,'tester','2026-01-01T00:00:00+07:00','key-1')",
                (duty_id,)
            )
            with self.assertRaises(Exception) as ctx:
                d.execute(
                    "insert into stock_discrepancy(duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,"
                    "reporter,reported_at,idempotency_key) values(?,100,90,-10,'tester','2026-01-01T00:00:00+07:00','key-1')",
                    (duty_id,),
                )
            self.assertIn("unique", str(ctx.exception).lower())

    def test_v4_upgrade_does_not_change_system_stock(self):
        self._create_v4_fixture()
        with closing(connect_validated(self.db)) as d:
            before = d.execute("select remaining from stock").fetchone()[0]
        with closing(connect_validated(self.db)) as d:
            schema.upgrade(d, schema.ASSETS_DIR)
        with closing(connect_validated(self.db)) as d:
            after = d.execute("select remaining from stock").fetchone()[0]
            self.assertEqual(list(d.execute("pragma foreign_key_check")), [])
            self.assertEqual(d.execute("pragma integrity_check").fetchone()[0], "ok")
        self.assertEqual(before, after)

    def test_v5_malformed_schema_is_detected(self):
        schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d, d:
            d.execute("drop table stock_discrepancy")
        with closing(connect_validated(self.db)) as d:
            with self.assertRaises(schema.MigrationError):
                schema.upgrade(d, schema.ASSETS_DIR)

    def test_v5_rejects_missing_and_dummy_shift_guards(self):
        schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d:
            for name, table in (("one_open", "duty"), ("delivery_guard", "delivery")):
                ddl = d.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()[0]
                for dummy in (False, True):
                    with d:
                        d.execute(f"DROP TRIGGER {name}")
                        if dummy:
                            d.execute(f"CREATE TRIGGER {name} BEFORE INSERT ON {table} BEGIN SELECT 1; END")
                    with self.subTest(trigger=name, dummy=dummy):
                        with self.assertRaisesRegex(schema.MigrationError, name):
                            schema.upgrade(d, schema.ASSETS_DIR)
                    with d:
                        d.execute(f"DROP TRIGGER IF EXISTS {name}")
                        d.execute(ddl)

    def test_startup_rejects_existing_v5_without_delivery_guard(self):
        from backend.server import server

        schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d, d:
            d.execute("DROP TRIGGER delivery_guard")
        with self.assertRaisesRegex(schema.MigrationError, "delivery_guard"):
            with server(port=0, db_path=self.db):
                pass

    def test_v5_bad_discrepancy_invariant_is_detected(self):
        schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d, d:
            d.execute("insert into duty(user,slot,sys_open,phys_open,float_cash) values('owner','Pagi',100,100,0)")
            duty_id = d.execute("select id from duty order by id desc limit 1").fetchone()[0]
            d.execute("insert into stock_discrepancy(duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reporter,reported_at,idempotency_key) values(?,100,90,999,'tester','2026-01-01T00:00:00Z','bad-1')", (duty_id,))
        with closing(connect_validated(self.db)) as d:
            with self.assertRaises(schema.MigrationError):
                schema.upgrade(d, schema.ASSETS_DIR)

    def test_v4_upgrade_rolls_back_on_failure(self):
        self._create_v4_fixture()
        original = schema._apply_v41
        def boom(d):
            raise RuntimeError("injected migration failure")
        schema._apply_v41 = boom
        try:
            with closing(connect_validated(self.db)) as d:
                with self.assertRaises(RuntimeError):
                    schema.upgrade(d, schema.ASSETS_DIR)
        finally:
            schema._apply_v41 = original
        self.assertEqual(self._version(), 4)
        self.assertNotIn("stock_discrepancy", self._columns())


if __name__ == "__main__":
    unittest.main()