"""Regresi batas transaksi first-run dan CLI administratif."""
from contextlib import closing
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend import bootstrap_owner, schema


class FirstRunSafety(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.db = root / 'volume.sqlite'
        self.enterContext(patch.dict(os.environ, CIHUY_DATA_ROOT=str(root),
            CIHUY_DB_PATH=str(self.db), CIHUY_DEV_MODE='false', CIHUY_TEST_MODE='false'))

    def test_no_secret_echo_on_invalid_option(self):
        token = secrets.token_hex(16)
        result = subprocess.run([sys.executable, '-m', 'backend.bootstrap_owner', '--' + token],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(token in result.stdout + result.stderr)

    def test_missing_after_validation_never_recreated(self):
        with self.assertRaises(SystemExit):
            bootstrap_owner._validate_schema_v7(self.db)
        self.assertFalse(self.db.exists())

    def test_production_refuses_view_only_schema(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('create view placeholder as select 1')
        with self.assertRaises(schema.MigrationError):
            schema.initialize_database(self.db, 7, production=True)

    def test_production_rollback_includes_schema(self):
        connect = schema.connect_validated
        def fail_on_zero(path):
            db = connect(path)
            db.set_authorizer(lambda op, table, column, *_: sqlite3.SQLITE_DENY
                if (op, table, column) == (sqlite3.SQLITE_UPDATE, 'stock_movement', 'quantity')
                else sqlite3.SQLITE_OK)
            return db
        with patch.object(schema, 'connect_validated', fail_on_zero), self.assertRaises(sqlite3.DatabaseError):
            schema.initialize_database(self.db, 7, production=True)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute('pragma user_version').fetchone()[0], 0)
            self.assertEqual(db.execute('select count(*) from sqlite_master').fetchone()[0], 0)
