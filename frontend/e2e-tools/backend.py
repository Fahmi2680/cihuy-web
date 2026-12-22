"""Disposable backend for Playwright. Control via parent process stdin, never HTTP."""
from contextlib import closing
import json
import os

from pathlib import Path
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


from backend.database import connect_validated, default_test_directory
from backend.server import server


def seed(db, shift, users):
    if shift not in ('owner', 'kasir', 'none'):
        raise ValueError('invalid shift fixture')
    with closing(connect_validated(db)) as d, d:
        # Distinct login names prove the UI shows the authenticated identity, not a role label.
        for role in ('owner', 'kasir'):
            d.execute('update cashier set user=? where user=?', (users[role], role))
        operator = users[shift if shift != 'none' else 'kasir']
        d.execute("insert into stock_movement(branch_id,catalog_id,type,quantity,actor) values('PLAJU',5,'masuk',77,'fixture')")
        d.execute("insert into duty(id,user,slot,sys_open,phys_open,float_cash) values(42,?,'Pagi',152,152,150000)", (operator,))
        d.execute("""insert into sale(id,menu,qty,method,received,duty_id,seller,payment_method,cash_amount,qr_amount)
                     values('VIS-042',0,2,'Tunai',40000,42,?,'Kombinasi',15000,25000)""", (operator,))
        d.execute("insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) values('VIS-042',0,2,20000,40000)")
        d.execute("insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) values('PLAJU',5,'keluar',16,?,'VIS-042','Penjualan')", (operator,))
        if shift == 'none':
            d.execute('update duty set closed=CURRENT_TIMESTAMP where id=42')
        assert d.execute('select remaining from stock').fetchone()[0] == 136


def run(db):
    http = server(0, db)
    port = http.server_port
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    print(json.dumps(port), flush=True)
    try:
        for line in sys.stdin:
            op, arg = json.loads(line)
            result = None
            if op == 'seed':
                seed(db, arg['shift'], arg['users'])
            elif op == 'down':
                http.shutdown(); http.server_close(); thread.join()
                http = None
            elif op == 'up':
                http = server(port, db)
                thread = threading.Thread(target=http.serve_forever, daemon=True)
                thread.start()
            elif op in ('session', 'expire', 'revoke'):
                with closing(connect_validated(db)) as d, d:
                    if op == 'expire':
                        assert d.execute('update session set expires=0 where digest=?', (arg,)).rowcount == 1
                    elif op == 'revoke':
                        assert d.execute('delete from session where digest=?', (arg,)).rowcount == 1
                    row = d.execute('select user,expires from session where digest=?', (arg,)).fetchone()
                    result = dict(row) if row else None
            elif op == 'business':
                with closing(connect_validated(db)) as d:
                    result = [list(d.execute('select id,user,closed from duty').fetchone()), d.execute('select remaining from stock').fetchone()[0]]
            elif op == 'fixture-password':
                from backend.schema import _fixture_password
                result = {'owner': _fixture_password(db, 'owner'), 'kasir': _fixture_password(db, 'kasir')}
            elif op == 'db-query':
                with closing(connect_validated(db)) as d, d:
                    result = [list(row) for row in d.execute(arg['sql'], arg.get('args') or [])]
            else:
                raise ValueError(op)
            print(json.dumps(result), flush=True)
    finally:
        if http:
            http.shutdown(); http.server_close(); thread.join()


if __name__ == '__main__':
    base = default_test_directory(); base.mkdir(parents=True, exist_ok=True)
    # A lingering SQLite handle is a test failure, not successful teardown.
    with tempfile.TemporaryDirectory(prefix='pw-', dir=base) as folder:
        db = Path(folder) / 'synthetic.sqlite'
        os.environ['CIHUY_DB_PATH'] = str(db)
        run(db)

