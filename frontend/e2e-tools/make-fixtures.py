"""Create isolated fixture databases for F2 screenshot scenarios.

Each database contains:
- Synthetic owner and kasier accounts (password: *_pass_test_fixture_2026)
- Duty records with specific open/closed states
- Sale records for transaction history

Scenarios:
1. no-shift      - duty closed (no active shift)
2. kasir-shift   - active duty owned by kasir
3. owner-shift   - active duty owned by owner
4. other-shift   - active duty owned by another operator (Rina Sari)

Never uses the Android operational database. All paths under .local/test/.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
import sys
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from backend.database import resolve_test_database_path, resolve_database_path
from backend.schema import initialize_database

WIB = timezone(timedelta(hours=7), 'Asia/Jakarta')

OWNER_PASS = 'owner_pass_test_fixture_2026'
KASIR_PASS = 'kasir_pass_test_fixture_2026'
OTHER_PASS = 'rina_pass_test_fixture_2026'


def password_hash(p: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac('sha256', p.encode(), salt, 600000)


def insert_fixtures(db_path: Path):
    """Insert synthetic owner + kasier accounts into an initialized DB."""
    with closing(sqlite3.connect(str(db_path), timeout=5)) as d:
        d.row_factory = sqlite3.Row
        d.execute("pragma foreign_keys=on")
        owner_salt = secrets.token_bytes(16)
        kasir_salt = secrets.token_bytes(16)
        d.execute(
            "insert or ignore into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
            ("owner", owner_salt, password_hash(OWNER_PASS, owner_salt), "owner"),
        )
        d.execute(
            "insert or ignore into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
            ("kasir", kasir_salt, password_hash(KASIR_PASS, kasir_salt), "kasir"),
        )
        # Third operator for "another operator owns active shift" scenario
        other_salt = secrets.token_bytes(16)
        d.execute(
            "insert or ignore into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
            ("Rina Sari", other_salt, password_hash(OTHER_PASS, other_salt), "kasir"),
        )
        d.commit()


def setup_duty(db_path: Path, duty_user: str, slot: str = 'Pagi', closed: bool = False):
    """Create or close a duty record for the given user."""
    now = datetime.now(WIB).isoformat()
    with closing(sqlite3.connect(str(db_path), timeout=5)) as d:
        d.row_factory = sqlite3.Row
        d.execute("pragma foreign_keys=on")
        # Insert stock movement so stock view is valid
        d.execute("insert into stock_movement(branch_id,catalog_id,type,quantity,actor) values('PLAJU',5,'masuk',77,'fixture')")
        # Insert duty (open first)
        d.execute(
            "insert into duty(id,user,slot,sys_open,phys_open,float_cash,opened,closed) values(42,?,?,?,?,?,?,NULL)",
            (duty_user, slot, 152, 152, 150000, now),
        )
        # Insert a sale for transaction history (only while duty is open)
        d.execute(
            "insert into sale(id,menu,qty,method,received,duty_id,seller,payment_method,cash_amount,qr_amount,status,created) "
            "values('VIS-042',0,2,'Tunai',40000,42,?,'Tunai',40000,0,'aktif',?)",
            (duty_user, now),
        )
        d.execute(
            "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) values('VIS-042',0,2,20000,40000)"
        )
        d.execute(
            "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) values('PLAJU',5,'keluar',16,?,'VIS-042','Penjualan')",
            (duty_user,),
        )
        # Close the duty if requested
        if closed:
            d.execute("update duty set closed=? where id=42", (now,))
        d.commit()


def make_fixture(name: str, duty_user: str | None, closed: bool) -> Path:
    """Create a complete fixture database for a screenshot scenario."""
    # Initialize schema (creates tables, views, triggers)
    tmp_db = resolve_test_database_path(f'tmp-{name}')
    initialize_database(str(tmp_db))

    # Insert synthetic accounts
    insert_fixtures(tmp_db)

    # Rename accounts to e2e.* for UI identity
    with closing(sqlite3.connect(str(tmp_db), timeout=5)) as d:
        d.execute("update cashier set user='e2e.owner' where user='owner'")
        d.execute("update cashier set user='e2e.kasir' where user='kasir'")
        d.commit()

    # Setup duty
    setup_duty(tmp_db, duty_user, closed=closed)

    # Move to final location
    final_db = resolve_test_database_path(name)
    if final_db.exists():
        final_db.unlink()
    tmp_db.rename(final_db)
    return final_db


if __name__ == '__main__':
    scenarios = {
        'no-shift':      ('e2e.kasir', True),   # duty closed (no active shift)
        'kasir-shift':   ('e2e.kasir', False),  # kasir owns active shift
        'owner-shift':   ('e2e.owner', False),  # owner owns active shift
        'other-shift':   ('Rina Sari', False),  # another operator owns active shift
    }
    for name, (user, closed) in scenarios.items():
        db = make_fixture(name, user, closed)
        print(f'{name}: {db} (duty_user={user}, closed={closed})')
