"""Buat satu fixture baru; tidak menerima path DB atau opsi timpa."""
import argparse
import os
from pathlib import Path
import random
import sqlite3
import sys
import tempfile
from contextlib import closing

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from seed_testing_2026 import RANDOM_SEED, seed


def create_fixture(number: int, password: str) -> Path:
    if not password:
        raise SystemExit('BB_TEST_PASSWORD wajib diisi untuk seed mandiri.')
    base = ROOT / '.local/testing/blackbox'
    if base.resolve() != base:
        raise SystemExit('Direktori fixture tidak boleh dialihkan.')
    base.mkdir(parents=True, exist_ok=True)
    db = Path(tempfile.mkdtemp(prefix='bb-', dir=base)) / 'db' / 'bb.sqlite'
    db.parent.mkdir()
    seed(db, random.Random(number), False, password, correction_count=51)
    with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)) as con:
        total = con.execute('SELECT count(*) FROM correction').fetchone()[0]
    if total != 51:
        raise SystemExit(f'Fixture tidak valid: {total} koreksi, seharusnya 51.')
    print(f'Fixture: {db} | koreksi: {total}', flush=True)
    return db


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=RANDOM_SEED)
    create_fixture(parser.parse_args().seed, os.environ.get('BB_TEST_PASSWORD', ''))
