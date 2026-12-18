"""F5 migration/startup regression: fresh v6, F4 v6 upgrade without the F5
marker, marker timing, rollback, FK/integrity, and historical data.

All databases are isolated fixtures under .local/test/. The operational database
and the main UAT emulator are never touched.
"""

from __future__ import annotations

import os
import unittest
from contextlib import closing

from backend import schema
from backend.database import connect_validated


F5_COLUMNS = (
    "operation_id",
    "act_koreksi",
    "refund_method",
    "refund_amount",
    "payload_fingerprint",
)


class F5MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = r".local/test/f5_migration_fixture.db"

    def _reset(self) -> None:
        if os.path.exists(self.db):
            os.remove(self.db)
        # Fixture accounts are opt-in and inherited from the process environment;
        # this migration test owns its database, so build it without them.
        old_dev = os.environ.get("CIHUY_DEV_MODE")
        old_test = os.environ.get("CIHUY_TEST_MODE")
        os.environ["CIHUY_DEV_MODE"] = "false"
        os.environ["CIHUY_TEST_MODE"] = "false"
        try:
            schema.initialize_database(self.db, schema_version=6)
        finally:
            for key, value in (("CIHUY_DEV_MODE", old_dev), ("CIHUY_TEST_MODE", old_test)):
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def _f5_objects(self, d) -> set[str]:
        return {
            r[0]
            for r in d.execute(
                "select name from sqlite_master where type in ('table','index') "
                "and (name like 'correction%' or name='stock_discrepancy_event' "
                "or name='f5_schema_marker')"
            )
        }

    def _drop_f5_additive_objects(self, d) -> None:
        """Simulate an F4 v6 database: no F5 marker/tables and no F5 columns."""
        d.execute("drop index if exists correction_operation_id")
        d.execute("drop table if exists correction_item")
        d.execute("drop table if exists stock_discrepancy_event")
        d.execute("drop table if exists f5_schema_marker")
        for column in F5_COLUMNS:
            d.execute(f"alter table correction drop column {column}")
        d.execute("pragma user_version=6")

    def _seed_history(self, d) -> None:
        d.execute(
            "insert into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
            "values(100,'Uji Historeis',10000,'PLAJU','eceran','pcs',1,'independent',0)"
        )
        d.execute(
            "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
            "values('PLAJU',100,'awal',50,'sistem','setup','setup historis')"
        )
        d.execute(
            "insert into cashier(user,salt,hash,role,is_active) "
            "values('kasir',x'00',x'00','kasir',1)"
        )
        d.execute(
            "insert into duty(user,slot,sys_open,phys_open,float_cash) "
            "values('kasir','Pagi',0,0,0)"
        )
        d.execute(
            "insert into correction(reference_type,reference_id,reason,actor,time) "
            "values('sale','LEGACY-1','koreksi historis','sistem','2026-01-01T00:00:00')"
        )
        d.commit()

    def _assert_f5_schema(self, d) -> None:
        self.assertEqual(
            d.execute("select revision from f5_schema_marker").fetchone()[0],
            schema.F5_SCHEMA_REVISION,
        )
        self.assertIn("correction_item", {r[0] for r in d.execute("select name from sqlite_master where type='table'")})
        self.assertIn(
            "stock_discrepancy_event",
            {r[0] for r in d.execute("select name from sqlite_master where type='table'")},
        )
        columns = {r[1] for r in d.execute("pragma table_info(correction)")}
        self.assertTrue(set(F5_COLUMNS) <= columns)

    def _assert_history(self, d, *, expected_corrections: int = 1) -> None:
        self.assertEqual(d.execute("pragma integrity_check").fetchone()[0], "ok")
        self.assertEqual(d.execute("pragma foreign_key_check").fetchall(), [])
        self.assertEqual(d.execute("select count(*) from correction").fetchone()[0], expected_corrections)
        row = d.execute(
            "select reference_type,reference_id,reason,actor,time,operation_id,"
            "act_koreksi,refund_method,refund_amount,payload_fingerprint "
            "from correction order by id"
        ).fetchone()
        self.assertEqual(row[0:5], ("sale", "LEGACY-1", "koreksi historis", "sistem", "2026-01-01T00:00:00"))
        self.assertIsNone(row[5])
        self.assertIsNone(row[6])
        self.assertIsNone(row[7])
        self.assertEqual(row[8], 0)
        self.assertIsNone(row[9])

    def test_fresh_f5_is_idempotent_and_valid(self) -> None:
        self._reset()
        # A second startup must not duplicate schema or data.
        schema.initialize_database(self.db, schema_version=6)
        with closing(connect_validated(self.db)) as d, d:
            self._assert_f5_schema(d)
            before = {
                "correction": d.execute("select count(*) from correction").fetchone()[0],
                "correction_item": d.execute("select count(*) from correction_item").fetchone()[0],
                "stock_discrepancy_event": d.execute(
                    "select count(*) from stock_discrepancy_event"
                ).fetchone()[0],
            }
            schema.upgrade(d, schema.ASSETS_DIR, 6)
            schema.upgrade(d, schema.ASSETS_DIR, 6)
            self._assert_f5_schema(d)
            after = {
                "correction": d.execute("select count(*) from correction").fetchone()[0],
                "correction_item": d.execute("select count(*) from correction_item").fetchone()[0],
                "stock_discrepancy_event": d.execute(
                    "select count(*) from stock_discrepancy_event"
                ).fetchone()[0],
            }
            self.assertEqual(before, after)
            self.assertEqual(d.execute("pragma integrity_check").fetchone()[0], "ok")
            self.assertEqual(d.execute("pragma foreign_key_check").fetchall(), [])

    def test_upgrade_f4_v6_without_f5_marker(self) -> None:
        self._reset()
        with closing(connect_validated(self.db)) as d, d:
            self._drop_f5_additive_objects(d)
            self._seed_history(d)
            self.assertNotIn("f5_schema_marker", self._f5_objects(d))
            self.assertNotIn("correction_item", self._f5_objects(d))
            schema.upgrade(d, schema.ASSETS_DIR, 6)
            self._assert_f5_schema(d)
            self._assert_history(d)
            # Startup/upgrade again must not duplicate schema or data.
            schema.upgrade(d, schema.ASSETS_DIR, 6)
            self._assert_f5_schema(d)
            self._assert_history(d)

    def _assert_legacy_correction(self, d) -> None:
        row = d.execute(
            "select reference_type,reference_id,reason,actor,time from correction order by id"
        ).fetchone()
        self.assertEqual(
            tuple(row),
            ("sale", "LEGACY-1", "koreksi historis", "sistem", "2026-01-01T00:00:00"),
        )

    def test_failed_upgrade_rolls_back_f5_and_does_not_stamp_marker(self) -> None:
        self._reset()
        with closing(connect_validated(self.db)) as d, d:
            self._drop_f5_additive_objects(d)
            self._seed_history(d)
            # Pre-existing integrity problem that _validate_v6 must catch.
            # Insert with FK enforcement off so the orphan is committed as
            # historical data, not rejected by the test connection.
            import sqlite3

            orphan = sqlite3.connect(self.db)
            orphan.execute("pragma foreign_keys=off")
            orphan.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',999999,'masuk',1,'sistem','orphan','orphan uji')"
            )
            orphan.commit()
            orphan.close()
            self.assertNotEqual(d.execute("pragma foreign_key_check").fetchall(), [])
            with self.assertRaises(schema.MigrationError):
                schema.upgrade(d, schema.ASSETS_DIR, 6)
            self.assertNotIn("f5_schema_marker", self._f5_objects(d))
            self.assertNotIn("correction_item", self._f5_objects(d))
            self.assertNotIn("stock_discrepancy_event", self._f5_objects(d))
            columns = {r[1] for r in d.execute("pragma table_info(correction)")}
            self.assertFalse(set(F5_COLUMNS) & columns)
            self._assert_legacy_correction(d)
            self.assertEqual(d.execute("select count(*) from correction").fetchone()[0], 1)
            self.assertEqual(d.execute("pragma integrity_check").fetchone()[0], "ok")
            # The orphan is the pre-existing cause, not something the migration created.
            self.assertNotEqual(d.execute("pragma foreign_key_check").fetchall(), [])


if __name__ == "__main__":
    unittest.main()