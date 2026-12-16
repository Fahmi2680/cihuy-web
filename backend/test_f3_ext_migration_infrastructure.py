"""F3-EXT migration infrastructure tests (preflight, marker reader, routing).

Scope suite ini HANYA fondasi infrastruktur: pre-migration validation,
pembaca f3_ext_marker empat kondisi, dan routing validator legacy/EXT
(fail-closed guard). Fixture dibangun sebagai basis legacy pra-EXT asli
(_apply_f3_ext dimatikan hanya selama konstruksi fixture); aktivasi penuh
dibuktikan pada suite test_f3_ext_migration.py. Kondisi marker disiapkan
secara sintetis pada database temporer terisolasi di bawah .local/test/.

Rujukan matriks: implementation plan §8 baris #12/#13 (rollback/startup
legacy), #37 (status EXT tanpa marker ditolak pra-migrasi), #52/#53
(ketiga jalur + hash identik). Baris berorientasi aktivasi penuh (#29,
bagian revision-1 dari #70/#72) belum dapat dibuktikan pada tahap ini.
"""
from contextlib import closing
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import schema
from backend.database import DEFAULT_TEST_DIR, connect_validated


class _Base(unittest.TestCase):
    def setUp(self):
        fixtures = DEFAULT_TEST_DIR / "fixtures"
        fixtures.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix="f3ext-infra-", dir=fixtures)
        self.addCleanup(self.tmp.cleanup)
        self.enterContext(patch.object(schema, "_copy_schema_assets"))
        # Suite infrastruktur ini menguji preflight/routing pada basis LEGACY
        # pra-EXT; aktivasi _apply_f3_ext dimatikan hanya saat fixture
        # dibangun agar initialize_database menghasilkan skema v5 legacy asli.
        self.enterContext(patch.object(schema, "_apply_f3_ext", lambda d: None))
        self.db = Path(self.tmp.name) / "infra.sqlite"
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

    def _hash(self):
        return hashlib.sha256(self.db.read_bytes()).hexdigest()

    def _dump(self):
        with closing(connect_validated(self.db)) as d:
            return "\n".join(sorted(d.iterdump()))

    def _version(self):
        with closing(connect_validated(self.db)) as d:
            return d.execute("pragma user_version").fetchone()[0]

    def _table_exists(self, name):
        with closing(connect_validated(self.db)) as d:
            return d.execute(
                "select count(*) from sqlite_master where type='table' and name=?", (name,)
            ).fetchone()[0] > 0

    def _insert_discrepancy(self, status, key):
        with closing(connect_validated(self.db)) as d, d:
            row = d.execute("select id from duty order by id desc limit 1").fetchone()
            if row is None:
                d.execute(
                    "insert into duty(user,slot,sys_open,phys_open,float_cash) "
                    "values('owner','Pagi',100,100,0)"
                )
                duty_id = d.execute("select id from duty order by id desc limit 1").fetchone()[0]
            else:
                duty_id = row[0]
            d.execute(
                "insert into stock_discrepancy(duty_id,sys_stock_at_audit,phys_stock_at_audit,"
                "diff,reporter,reported_at,check_status,idempotency_key) "
                "values(?,100,90,-10,'tester','2026-01-01T00:00:00+07:00',?,?)",
                (duty_id, status, key),
            )

    def _create_marker_table(self, ddl="revision integer primary key check(revision=1)", rows=()):
        with closing(connect_validated(self.db)) as d, d:
            d.execute(f"create table f3_ext_marker({ddl})")
            for r in rows:
                d.execute("insert into f3_ext_marker(revision) values(?)", (r,))


class PreflightDirectTests(_Base):
    def _preflight(self):
        with closing(connect_validated(self.db)) as d:
            return schema._preflight_f3_ext(d)

    def test_table_absent_passes_vacuum(self):
        schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d, d:
            d.execute("drop table stock_discrepancy")
        self.assertIsNone(self._preflight())

    def test_empty_table_passes(self):
        schema.initialize_database(self.db)
        self.assertIsNone(self._preflight())

    def test_all_legacy_statuses_pass(self):
        schema.initialize_database(self.db)
        for i, status in enumerate(("pending", "approved", "rejected")):
            self._insert_discrepancy(status, f"legacy-{i}")
        self.assertIsNone(self._preflight())

    def test_recount_required_without_marker_rejected(self):
        schema.initialize_database(self.db)
        self._insert_discrepancy("recount_required", "ext-1")
        with self.assertRaisesRegex(schema.MigrationError, "preflight"):
            self._preflight()

    def test_reconciled_without_adjustment_without_marker_rejected(self):
        schema.initialize_database(self.db)
        self._insert_discrepancy("reconciled_without_adjustment", "ext-2")
        with self.assertRaises(schema.MigrationError):
            self._preflight()

    def test_superseded_without_marker_rejected(self):
        schema.initialize_database(self.db)
        self._insert_discrepancy("superseded", "ext-3")
        with self.assertRaises(schema.MigrationError):
            self._preflight()

    def test_unknown_status_rejected(self):
        schema.initialize_database(self.db)
        self._insert_discrepancy("bogus", "ext-4")
        with self.assertRaises(schema.MigrationError):
            self._preflight()

    def test_missing_check_status_column_rejected(self):
        schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d, d:
            d.execute("drop table stock_discrepancy")
            d.execute("create table stock_discrepancy(id integer primary key)")
        with self.assertRaisesRegex(schema.MigrationError, "check_status missing"):
            self._preflight()

    def test_marker_revision1_skips_legacy_check(self):
        # Pembaca marker + preflight: dengan marker revision 1 pemeriksaan
        # legacy dilewati (routing validator yang menangani sesudahnya).
        schema.initialize_database(self.db)
        self._insert_discrepancy("recount_required", "ext-5")
        self._create_marker_table(rows=(1,))
        self.assertIsNone(self._preflight())


class PreflightUpgradePathTests(_Base):
    def test_v5_path_blocks_and_preserves_db(self):
        schema.initialize_database(self.db)
        self._insert_discrepancy("recount_required", "v5-ext")
        before_hash, before_dump = self._hash(), self._dump()
        with closing(connect_validated(self.db)) as d:
            with self.assertRaisesRegex(schema.MigrationError, "preflight"):
                schema.upgrade(d, schema.ASSETS_DIR)
        self.assertEqual(self._hash(), before_hash)
        self.assertEqual(self._dump(), before_dump)
        self.assertEqual(self._version(), 5)
        self.assertFalse(self._table_exists("f3_ext_marker"))

    def test_v4_path_blocks_and_preserves_db(self):
        schema.initialize_database(self.db)
        self._insert_discrepancy("superseded", "v4-ext")
        with closing(connect_validated(self.db)) as d, d:
            d.execute("pragma user_version=4")
        before_hash, before_dump = self._hash(), self._dump()
        with closing(connect_validated(self.db)) as d:
            with self.assertRaisesRegex(schema.MigrationError, "preflight"):
                schema.upgrade(d, schema.ASSETS_DIR)
        self.assertEqual(self._hash(), before_hash)
        self.assertEqual(self._dump(), before_dump)
        self.assertEqual(self._version(), 4)
        self.assertFalse(self._table_exists("f3_ext_marker"))

    def test_fresh_path_preflight_vacuum_and_succeeds(self):
        # File kosong = user_version 0 -> jalur fresh/legacy; tabel
        # discrepancy belum ada sehingga preflight lulus vakum dan
        # inisialisasi legacy berjalan seperti sebelumnya.
        self.assertFalse(self.db.exists())
        schema.initialize_database(self.db)
        self.assertEqual(self._version(), 5)
        self.assertFalse(self._table_exists("f3_ext_marker"))


class MarkerReaderTests(_Base):
    def _read(self):
        with closing(connect_validated(self.db)) as d:
            return schema._f3_ext_marker_revision(d)

    def test_table_absent_returns_none_and_creates_nothing(self):
        with closing(connect_validated(self.db)) as d, d:
            d.execute("create table dummy(x)")
        self.assertIsNone(self._read())
        self.assertFalse(self._table_exists("f3_ext_marker"))

    def test_empty_table_returns_none(self):
        self._create_marker_table()
        self.assertIsNone(self._read())

    def test_single_revision1_returns_1(self):
        self._create_marker_table(rows=(1,))
        self.assertEqual(self._read(), 1)

    def test_unknown_revision_rejected(self):
        self._create_marker_table(ddl="revision integer primary key", rows=(2,))
        with self.assertRaisesRegex(schema.MigrationError, "Unknown F3 EXT"):
            self._read()

    def test_revision_zero_rejected(self):
        self._create_marker_table(ddl="revision integer primary key", rows=(0,))
        with self.assertRaises(schema.MigrationError):
            self._read()

    def test_multiple_rows_rejected(self):
        self._create_marker_table(ddl="revision integer primary key", rows=(1, 2))
        with self.assertRaisesRegex(schema.MigrationError, "tidak valid"):
            self._read()

    def test_text_revision_rejected(self):
        self._create_marker_table(ddl="revision", rows=("rusak",))
        with self.assertRaises(schema.MigrationError):
            self._read()

    def test_reader_is_read_only(self):
        self._create_marker_table(rows=(1,))
        before_hash, before_dump = self._hash(), self._dump()
        self.assertEqual(self._read(), 1)
        self.assertEqual(self._hash(), before_hash)
        self.assertEqual(self._dump(), before_dump)


class ValidatorRoutingTests(_Base):
    def _validate(self):
        with closing(connect_validated(self.db)) as d:
            return schema._validate_v5(d)

    def test_absent_marker_uses_legacy_and_valid_db_passes(self):
        schema.initialize_database(self.db)
        self.assertIsNone(self._validate())

    def test_empty_marker_uses_legacy_and_valid_db_passes(self):
        schema.initialize_database(self.db)
        self._create_marker_table()
        self.assertIsNone(self._validate())

    def test_revision1_fail_closed_guard(self):
        schema.initialize_database(self.db)
        self._create_marker_table(rows=(1,))
        with self.assertRaisesRegex(schema.MigrationError, "Required EXT tables missing"):
            self._validate()

    def test_invalid_marker_no_legacy_fallback(self):
        schema.initialize_database(self.db)
        self._create_marker_table(ddl="revision integer primary key", rows=(2,))
        with self.assertRaisesRegex(schema.MigrationError, "Unknown F3 EXT"):
            self._validate()

    def test_legacy_exact_set_still_enforced(self):
        schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d, d:
            d.execute("alter table stock_discrepancy add column stray text")
        with self.assertRaisesRegex(schema.MigrationError, "columns do not match v5 contract"):
            self._validate()

    def test_existing_r02_enh01_markers_unaffected(self):
        schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d:
            self.assertEqual(schema._f3_r02_marker_revision(d), schema.F3_R02_REVISION)
            self.assertEqual(
                schema._delivery_reference_marker_revision(d), schema.F3_ENH01_REVISION
            )

    def test_upgrade_on_valid_v5_without_marker_succeeds(self):
        schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d:
            schema.upgrade(d, schema.ASSETS_DIR)  # tidak melempar
        self.assertEqual(self._version(), 5)

    def test_upgrade_routing_revision1_guard_preserves_db(self):
        schema.initialize_database(self.db)
        self._create_marker_table(rows=(1,))
        before_dump = self._dump()
        with closing(connect_validated(self.db)) as d:
            with self.assertRaisesRegex(schema.MigrationError, "Required EXT tables missing"):
                schema.upgrade(d, schema.ASSETS_DIR)
        self.assertEqual(self._dump(), before_dump)


if __name__ == "__main__":
    unittest.main()
