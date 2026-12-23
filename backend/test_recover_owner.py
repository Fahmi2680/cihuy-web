"""Pemulihan administratif hanya pada volume produksi sementara."""
import io
import os
import secrets
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from backend import auth, bootstrap_owner, schema


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.db = root / 'uji.sqlite'
        self.enterContext(patch.dict(os.environ, CIHUY_DATA_ROOT=str(root),
            CIHUY_DB_PATH=str(self.db), CIHUY_DEV_MODE='false', CIHUY_TEST_MODE='false'))
        schema.initialize_database(self.db, schema_version=7, production=True)
        self.user = secrets.token_hex(6)
        self.old, self.new = secrets.token_urlsafe(20), secrets.token_urlsafe(20)
        self.assertTrue(bootstrap_owner.create_owner(self.user, self.old)['ok'])

    def invoke(self, args=(), values=None):
        from backend import recover_owner
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf), patch('sys.stdin.isatty', return_value=True), \
                patch('builtins.input', return_value=self.user), \
                patch('getpass.getpass', side_effect=values or [self.new, self.new]):
            rc = recover_owner.main(list(args))
        self.assertFalse(any(v in buf.getvalue() for v in (self.old, self.new, self.user)))
        return rc

    def test_recovery_invalidates_session_and_persists(self):
        login = auth.authenticate(self.db, self.user, self.old)
        self.assertTrue(login.ok)
        self.assertEqual(self.invoke(), 0)
        self.assertIsNone(auth.validate_session(self.db, login.session_token or ''))
        schema.initialize_database(self.db, schema_version=7, production=True)
        self.assertFalse(auth.authenticate(self.db, self.user, self.old).ok)
        self.assertTrue(auth.authenticate(self.db, self.user, self.new).ok)

    def test_reject_arguments_mismatch_policy_echo(self):
        import getpass
        self.assertNotEqual(self.invoke([self.new]), 0)
        for pair in ([self.new, self.old], [self.old]*2, [' ' * 16]*2, [self.new[:11]]*2,
                     [self.new * 6]*2, [getpass.GetPassWarning()]):
            self.assertNotEqual(self.invoke(values=pair), 0)
        self.assertTrue(auth.authenticate(self.db, self.user, self.old).ok)

    def test_never_create_enable_or_promote(self):
        with closing(sqlite3.connect(self.db)) as db:
            for role, active in [('owner', 0), ('kasir', 1)]:
                db.execute('update cashier set role=?,is_active=?', (role, active))
                db.commit()
                before = db.execute('select * from cashier').fetchall()
                self.assertNotEqual(self.invoke(), 0)
                self.assertTrue(before == db.execute('select * from cashier').fetchall())
            self.user = secrets.token_hex(7)
            self.assertNotEqual(self.invoke(), 0)
            self.assertEqual(db.execute('select count(*) from cashier').fetchone()[0], 1)

    def test_rollback_when_session_revocation_fails(self):
        login = auth.authenticate(self.db, self.user, self.old)
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("create trigger refuse before delete on session begin select raise(abort,'stop'); end")
        self.assertNotEqual(self.invoke(), 0)
        self.assertIsNotNone(auth.validate_session(self.db, login.session_token or ''))
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('drop trigger refuse')
        self.assertTrue(auth.authenticate(self.db, self.user, self.old).ok)

    def test_missing_file_and_invalid_schema(self):
        missing = self.db.with_name('missing.sqlite')
        with patch.dict(os.environ, CIHUY_DB_PATH=str(missing)):
            self.assertNotEqual(self.invoke(), 0)
            self.assertFalse(missing.exists())
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('pragma user_version=6')
        self.assertNotEqual(self.invoke(), 0)
