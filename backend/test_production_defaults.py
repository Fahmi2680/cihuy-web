"""Production initialization tests: fresh production via explicit flag,
legacy migration preserved, no synthetic accounts in production mode.

All databases are isolated synthetic fixtures under .local/test/.
"""

from contextlib import closing, contextmanager
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import schema
from backend.database import DEFAULT_TEST_DIR, connect_validated


class ProductionDefaultsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, CIHUY_DEV_MODE="false", CIHUY_TEST_MODE="false"))
        fixtures = DEFAULT_TEST_DIR / "fixtures"
        fixtures.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix="prod-init-", dir=fixtures)
        self.addCleanup(self.tmp.cleanup)
        self.enterContext(patch.object(schema, "_copy_schema_assets"))
        self.db = Path(self.tmp.name) / "prod.sqlite"

    @contextmanager
    def _mode(self):
        """Context manager for dev/test mode env vars."""
        with patch.dict(os.environ):
            os.environ["CIHUY_DEV_MODE"] = "true"
            os.environ["CIHUY_TEST_MODE"] = "true"
            os.environ["CIHUY_ALLOWED_ORIGINS"] = "http://localhost:54173"
            yield

    def _q(self, sql, args=()):
        with closing(connect_validated(self.db)) as d:
            return d.execute(sql, args).fetchall()

    def _version(self):
        with closing(connect_validated(self.db)) as d:
            return d.execute("pragma user_version").fetchone()[0]

    def _tables(self):
        with closing(connect_validated(self.db)) as d:
            return {r[0] for r in d.execute("select name from sqlite_master where type='table'")}

    # -------------------------------------------------------------------------
    # Fresh production initialization
    # -------------------------------------------------------------------------
    def test_fresh_production_initializes_v7_with_required_objects(self):
        """Fresh production DB: version 0 + pristine empty schema -> v7 with
        PLAJU branch, Dimsum/Lainnya categories, 5 draft packages (0-4) linked
        to internal component 5 with qty 8, ID5 active internal zero stock,
        no synthetic accounts/activity."""
        # Production mode: NO _mode() context (which sets dev/test env vars)
        schema.initialize_database(self.db, schema_version=7, production=True)

        self.assertEqual(self._version(), 7)
        tables = self._tables()

        # Core tables exist
        self.assertIn("branch", tables)
        self.assertIn("catalog", tables)
        self.assertIn("package_composition", tables)
        self.assertIn("product_category", tables)
        self.assertIn("stock_movement", tables)

        # PLAJU branch exists
        branch_row = self._q("select id, name, is_active from branch where id='PLAJU'")[0]
        branch = tuple(branch_row)
        self.assertEqual(branch, ("PLAJU", "Dimsum Mentai Cihuy Plaju", 1))

        # Categories: Dimsum and Lainnya
        cats = {r[1]: r[2] for r in self._q("select id, name, is_active from product_category")}
        self.assertEqual(cats.get("Dimsum"), 1)
        self.assertEqual(cats.get("Lainnya"), 1)

        # Catalog: 5 draft packages (0-4) shared_pool, is_active=0, linked to component 5
        pkgs = {}
        for r in self._q(
            "select id, name, price, type, stock_mode, is_active, is_internal, branch_id, category_id from catalog where id in (0,1,2,3,4)"
        ):
            pkgs[r[0]] = (r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8])
        for pid in range(5):
            self.assertIn(pid, pkgs)
            name, price, ptype, mode, active, internal, branch_id, cat_id = pkgs[pid]
            self.assertTrue(name.startswith("Dimsum"))
            self.assertEqual(price, [20000, 25000, 28000, 30000, 20000][pid])
            self.assertEqual(ptype, "paket")
            self.assertEqual(mode, "shared_pool")
            self.assertEqual(active, 0)  # draft inactive
            self.assertEqual(internal, 0)
            self.assertEqual(branch_id, "PLAJU")
            self.assertEqual(cat_id, 1)  # Dimsum category

        # Package composition: each package 0-4 links to component 5 with qty 8
        comp = {(r[0], r[1]): r[2] for r in self._q(
            "select package_id, component_id, quantity from package_composition where package_id in (0,1,2,3,4)"
        )}
        for pid in range(5):
            self.assertEqual(comp.get((pid, 5)), 8)

        # Internal component ID 5: active, internal, independent, zero stock
        comp5 = self._q(
            "select id, name, price, type, stock_mode, is_active, is_internal, branch_id from catalog where id=5"
        )[0]
        self.assertEqual(comp5[0], 5)
        self.assertEqual(comp5[1], "Stok Gabungan Dimsum")
        self.assertEqual(comp5[2], 0)
        self.assertEqual(comp5[3], "eceran")
        self.assertEqual(comp5[4], "independent")
        self.assertEqual(comp5[5], 1)  # active
        self.assertEqual(comp5[6], 1)  # internal
        self.assertEqual(comp5[7], "PLAJU")

        # Stock movement: only the 'awal' 0 for catalog 5 (clean production, no synthetic activity)
        movements = self._q(
            "select catalog_id, type, quantity from stock_movement where branch_id='PLAJU'"
        )
        self.assertEqual(len(movements), 1)
        self.assertEqual(tuple(movements[0]), (5, "awal", 0))

        # No synthetic accounts (cashier table exists but empty)
        cashiers = self._q("select count(*) from cashier")[0][0]
        self.assertEqual(cashiers, 0)

        # No duty/sale history
        self.assertEqual(self._q("select count(*) from duty")[0][0], 0)
        self.assertEqual(self._q("select count(*) from sale")[0][0], 0)

    def test_fresh_production_fails_on_nonempty_version_zero(self):
        """Production init on version 0 DB with existing tables fails closed."""
        # Create a v0 DB with some tables (non-pristine) - bypass schema init
        import sqlite3
        conn = sqlite3.connect(self.db)
        conn.execute("create table extra_table(id integer)")
        conn.commit()
        conn.close()

        # Production mode: NO _mode() context
        with self.assertRaises(schema.MigrationError) as ctx:
            schema.initialize_database(self.db, schema_version=7, production=True)
        self.assertIn("non-pristine", str(ctx.exception).lower())

    def test_fresh_production_fails_on_existing_version(self):
        """Production init on existing non-zero version fails closed."""
        with self._mode():
            schema.initialize_database(self.db, schema_version=5)

        # Production mode: NO _mode() context
        with self.assertRaises(schema.MigrationError) as ctx:
            schema.initialize_database(self.db, schema_version=7, production=True)
        self.assertIn("already initialized", str(ctx.exception).lower())

    def test_fresh_production_idempotent_on_restart(self):
        """Production init is idempotent: second call on same DB is no-op."""
        # Production mode: NO _mode() context
        schema.initialize_database(self.db, schema_version=7, production=True)
        before_dump = self._dump()
        before_hash = self._hash()

        # Second call (simulating restart)
        schema.initialize_database(self.db, schema_version=7, production=True)

        self.assertEqual(self._dump(), before_dump)
        self.assertEqual(self._hash(), before_hash)

    # -------------------------------------------------------------------------
    # Legacy migration preserved (non-production path)
    # -------------------------------------------------------------------------
    def test_legacy_migration_v0_to_v7_preserves_history(self):
        """Legacy migration path (dev/test mode) v0->v7 preserves 75 opening stock
        and historical data, applies all migrations correctly."""
        with self._mode():
            schema.initialize_database(self.db, schema_version=7)

        self.assertEqual(self._version(), 7)
        # Historical opening stock preserved
        opening = self._q("select quantity from stock_movement where type='awal' and catalog_id=5")[0][0]
        self.assertEqual(opening, 75)

        # Synthetic fixtures inserted in dev/test mode
        cashiers = self._q("select count(*) from cashier")[0][0]
        self.assertGreater(cashiers, 0)

    def test_existing_v5_restarts_idempotent(self):
        """Existing v5 database restarts without re-initialization (idempotent)."""
        with self._mode():
            schema.initialize_database(self.db, schema_version=5)
        before_version = self._version()
        before_dump = self._dump()

        # Simulate restart: call initialize_database again
        with self._mode():
            schema.initialize_database(self.db, schema_version=5)

        self.assertEqual(self._version(), before_version)
        self.assertEqual(self._dump(), before_dump)

    def test_existing_v6_restarts_idempotent(self):
        """Existing v6 database restarts without re-initialization."""
        with self._mode():
            schema.initialize_database(self.db, schema_version=6)
        before_version = self._version()
        before_dump = self._dump()

        with self._mode():
            schema.initialize_database(self.db, schema_version=6)

        self.assertEqual(self._version(), before_version)
        self.assertEqual(self._dump(), before_dump)

    def test_existing_v7_restarts_idempotent(self):
        """Existing v7 database restarts without re-initialization."""
        with self._mode():
            schema.initialize_database(self.db, schema_version=7)
        before_version = self._version()
        before_dump = self._dump()

        with self._mode():
            schema.initialize_database(self.db, schema_version=7)

        self.assertEqual(self._version(), before_version)
        self.assertEqual(self._dump(), before_dump)

    # -------------------------------------------------------------------------
    # Production mode rejects dev/test flags
    # -------------------------------------------------------------------------
    def test_production_rejects_dev_mode_env(self):
        """Production init rejects CIHUY_DEV_MODE=true."""
        with patch.dict(os.environ, {"CIHUY_DEV_MODE": "true", "CIHUY_TEST_MODE": "false"}):
            with self.assertRaises(schema.MigrationError) as ctx:
                schema.initialize_database(self.db, schema_version=7, production=True)
        self.assertIn("dev", str(ctx.exception).lower())

    def test_production_rejects_test_mode_env(self):
        """Production init rejects CIHUY_TEST_MODE=true."""
        with patch.dict(os.environ, {"CIHUY_DEV_MODE": "false", "CIHUY_TEST_MODE": "true"}):
            with self.assertRaises(schema.MigrationError) as ctx:
                schema.initialize_database(self.db, schema_version=7, production=True)
        self.assertIn("test", str(ctx.exception).lower())

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------
    def _dump(self):
        with closing(connect_validated(self.db)) as d:
            return "\n".join(sorted(d.iterdump()))

    def _hash(self):
        import hashlib
        return hashlib.sha256(self.db.read_bytes()).hexdigest()


if __name__ == "__main__":
    unittest.main()