"""Pemulihan lokal untuk Owner aktif. Akses terminal dan volume dibatasi admin."""
import getpass
import hmac
import os
import secrets
import sqlite3
import sys
import warnings
from contextlib import closing

from backend import auth, schema
from backend.bootstrap_owner import _check_production_env


def main(argv: list[str] | None = None) -> int:
    if (sys.argv[1:] if argv is None else argv) or not sys.stdin.isatty():
        print('Gunakan terminal interaktif tanpa argumen.', file=sys.stderr)
        return 2
    try:
        if any(os.getenv(key, 'false').lower() != 'false'
               for key in ('CIHUY_TEST_MODE', 'CIHUY_DEV_MODE')):
            raise ValueError
        _, path = _check_production_env()
        user = input('Nama pengguna Owner terverifikasi: ').strip()
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            new = getpass.getpass('Kata sandi baru: ')
            confirm = getpass.getpass('Konfirmasi kata sandi baru: ')
        if not user or not new.strip() or not 12 <= len(new) <= 128 or new != confirm:
            print('Periksa nama, panjang kata sandi (12–128 karakter), dan konfirmasi.', file=sys.stderr)
            return 1
        salt = secrets.token_bytes(16)
        digest = auth.password_hash(new, salt)
        with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('BEGIN IMMEDIATE')
            if db.execute('PRAGMA user_version').fetchone()[0] != 7:
                raise ValueError
            schema._validate_f6(db)
            row = db.execute("SELECT salt,hash FROM cashier WHERE user=? AND role='owner' AND is_active=1",
                             (user,)).fetchone()
            if not row or hmac.compare_digest(row['hash'], auth.password_hash(new, row['salt'])):
                raise ValueError
            changed = db.execute("UPDATE cashier SET salt=?,hash=? WHERE user=? AND role='owner' AND is_active=1",
                                 (salt, digest, user))
            if changed.rowcount != 1:
                raise ValueError
            db.execute('DELETE FROM session WHERE user=?', (user,))
    except (SystemExit, EOFError, KeyboardInterrupt, OSError, ValueError, TypeError,
            sqlite3.Error, schema.MigrationError, getpass.GetPassWarning):
        print('Pemulihan ditolak. Periksa volume, akun Owner aktif, dan kata sandi baru.', file=sys.stderr)
        return 1
    print('Kata sandi Owner diperbarui. Semua sesi akun dicabut. Silakan masuk kembali.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
