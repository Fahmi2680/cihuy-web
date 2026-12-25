"""F2 dashboard HTTP regressions. Independently seeded, disposable web DBs only."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from .database import DEFAULT_TEST_DIR, connect_validated
from backend import schema
from .server import server
from .auth import reset_rate_limiter

WIB = timezone(timedelta(hours=7))


class DashboardTests(unittest.TestCase):
    def setUp(self):
        # Dashboard tests require synthetic fixture accounts; opt into dev/test
        # mode explicitly now that the secure default is non-development.
        self.enterContext(patch.dict(os.environ, CIHUY_DEV_MODE="true", CIHUY_TEST_MODE="true"))
        reset_rate_limiter()
        DEFAULT_TEST_DIR.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=DEFAULT_TEST_DIR, prefix='dashboard_')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db, self.port = self.start('a')

    def start(self, name):
        db = self.root / (name + '.sqlite')
        self.assertFalse(db.exists())
        http = server(port=0, db_path=db)
        thread = threading.Thread(target=http.serve_forever, kwargs={'poll_interval': 0.02})
        thread.start()
        def stop():
            http.shutdown(); thread.join(); http.server_close()
        self.addCleanup(stop)
        return db, http.server_port

    def request(self, method, op, body=None, headers=None, port=None):
        with closing(http.client.HTTPConnection('127.0.0.1', port or self.port, timeout=5)) as conn:
            hdr = {'Origin': 'http://localhost:5173', 'Content-Type': 'application/json', **(headers or {})}
            conn.request(method, '/api/' + op, None if body is None else json.dumps(body), hdr)
            res = conn.getresponse()
            return res.status, json.loads(res.read()), (res.getheader('Set-Cookie') or '').split(';')[0]

    def login(self, user, port=None, db=None):
        status, pre, cookie = self.request('GET', 'csrf-token', port=port)
        self.assertEqual(status, 200)
        status, _, cookie = self.request('POST', 'login', {'user': user, 'password': schema._fixture_password(db or self.db, user)},
            {'Cookie': cookie, 'X-CSRF-Token': pre['csrf_token']}, port)
        self.assertEqual(status, 200)
        status, data, _ = self.request('GET', 'csrf-token', headers={'Cookie': cookie}, port=port)
        self.assertEqual(status, 200)
        return {'Cookie': cookie, 'X-CSRF-Token': data['csrf_token']}

    def dashboard(self, headers, op='state', body=None, port=None):
        status, data, _ = self.request('POST', op, body or {}, headers, port)
        self.assertEqual(status, 200, data)
        self.assertIs(data['ok'], True)
        return data

    @staticmethod
    def duty(d, user, slot='Pagi', branch='PLAJU'):
        return d.execute('INSERT INTO duty(user,slot,branch_id,sys_open,phys_open,float_cash) VALUES (?,?,?,75,75,0)',
                         (user, slot, branch)).lastrowid

    @staticmethod
    def sale(d, sid, user, key, created, method, cash, qr, status='aktif', branch='PLAJU'):
        d.execute('INSERT INTO sale(id,duty_id,seller,menu,qty,method,received,created,payment_method,cash_amount,qr_amount,status,branch_id) '
                  'VALUES(?,?,?,0,1,?,?,?,?,?,?,?,?)', (key,sid,user,'QRIS' if method=='QRIS' else 'Tunai',cash+qr,created,method,cash,qr,status,branch))
        d.execute('INSERT INTO sale_item(sale_id,catalog_id,quantity,historical_price,subtotal,historical_name) VALUES(?,0,1,?,?,?)',
                  (key,cash+qr,cash+qr,'Original'))

    def test_authentication_csrf_role_method_and_scope(self):
        kasir = self.login('kasir'); owner = self.login('owner')
        for op in ('state', 'report'):
            self.assertEqual(self.request('GET', op, headers=owner)[0], 404)
            self.assertEqual(self.request('POST', op, {}, {})[0], 401)
            self.assertEqual(self.request('POST', op, {}, {'Cookie': owner['Cookie']})[0], 403)
            self.assertEqual(self.request('POST', op, {}, {**owner,'X-CSRF-Token':kasir['X-CSRF-Token']})[0], 403)
            self.assertEqual(self.request('POST', op, {}, {**owner, 'Origin':'https://invalid.example'})[0], 403)
        self.assertEqual(self.request('POST', 'report', {'role':'owner'}, kasir)[0], 403)
        self.assertEqual(self.request('POST', 'state', {'user':'owner'}, kasir)[0], 400)
        self.assertEqual(self.request('POST', 'state', {'key':'123e4567-e89b-12d3-a456-426614174000'}, kasir)[0], 501)
        self.assertEqual(self.request('POST', 'report', {'branch_id':'OTHER'}, owner)[0], 403)

    def test_current_stock_is_per_server_and_read_only(self):
        _, port_b = self.start('b')
        a = self.login('owner'); b = self.login('owner', port_b, self.root / 'b.sqlite')
        with closing(connect_validated(self.db)) as d:
            d.execute("INSERT INTO stock_movement(branch_id,catalog_id,type,quantity,actor) VALUES('PLAJU',5,'masuk',17,'fixture')")
            d.commit()
            before = list(d.iterdump())
            self.assertEqual(self.dashboard(a)['stock'], 92)
            self.assertEqual(self.dashboard(b, port=port_b)['stock'], 75)
            self.assertEqual(self.request('POST','state',{},a,port_b)[0],401)
            self.dashboard(a, 'report')
            self.assertEqual(list(d.iterdump()), before)

    def test_shift_visibility_and_today_sales(self):
        owner = self.login('owner'); kasir = self.login('kasir')
        now = datetime.now(WIB)
        today = now.replace(hour=12, minute=0, second=0).astimezone(timezone.utc)
        stamp = lambda dt: dt.strftime('%Y-%m-%d %H:%M:%S')
        initial = self.dashboard(kasir)
        self.assertEqual((initial['active'], initial['busy'], initial['shift_state']), (None,False,'none'))
        self.assertIsNone(initial['discrepancy_count'])
        with closing(connect_validated(self.db)) as d:
            sid = self.duty(d,'owner','Sore')
            self.sale(d,sid,'owner','owner-only',stamp(today),'QRIS',0,32000)
            d.commit()
            self.assertEqual(self.dashboard(owner)['shift_state'],'own')
            other = self.dashboard(kasir)
            self.assertEqual((other['shift_state'],other['active'],other['busy']),('other',None,True))
            self.assertNotIn('owner-only',json.dumps(other))
            d.execute('UPDATE duty SET closed=CURRENT_TIMESTAMP WHERE id=?',(sid,))
            sid = self.duty(d,'kasir')
            self.sale(d,sid,'kasir','mine',stamp(today),'Kombinasi',12000,18000)
            self.sale(d,sid,'kasir','prior',stamp(today-timedelta(days=1)),'Tunai',42000,0)
            d.commit()
        mine = self.dashboard(kasir); monitoring = self.dashboard(owner)
        self.assertEqual((mine['shift_state'],mine['busy'],mine['active']['id'],mine['active']['user']),('own',False,sid,'kasir'))
        self.assertTrue(mine['active']['opened'].endswith('Z'))
        self.assertEqual((monitoring['shift_state'],monitoring['busy'],monitoring['active']['user']),('other',True,'kasir'))
        self.assertEqual(mine['history'],[]); self.assertEqual(len(monitoring['history']),1)
        self.assertEqual(mine['business_date'],now.date().isoformat())
        r = mine['report']; self.assertEqual((r['tunai'],r['qr'],r['count'],r['total']),(12000,18000,1,30000))
        self.assertEqual([x['id'] for x in r['recent_transactions']],['mine'])
        self.assertEqual(monitoring['report']['total'],62000)

    def test_active_shift_report_is_shift_specific_not_daily(self):
        # F-01 regression: the four numbers must follow the active shift id,
        # while history stays the closed shifts and report stays the daily WIB
        # aggregate. The old code used the daily report for the shift card.
        owner = self.login('owner')
        kasir = self.login('kasir')
        now = datetime.now(WIB)
        today = now.replace(hour=12, minute=0, second=0).astimezone(timezone.utc)
        stamp = lambda dt: dt.strftime('%Y-%m-%d %H:%M:%S')
        with closing(connect_validated(self.db)) as d:
            pagi = self.duty(d, 'kasir', 'Pagi')
            self.sale(d, pagi, 'kasir', 'sale-20k', stamp(today), 'Tunai', 20000, 0)
            self.sale(d, pagi, 'kasir', 'sale-25k', stamp(today), 'Tunai', 25000, 0)
            d.commit()
        own = self.dashboard(kasir)
        self.assertEqual(own['shift_state'], 'own')
        self.assertEqual((own['active_shift_report']['count'], own['active_shift_report']['total']), (2, 45000))
        self.assertEqual(own['active_shift_report']['shift_id'], pagi)
        self.assertEqual(own['history'], [])
        self.assertEqual((own['report']['count'], own['report']['total']), (2, 45000))
        monitoring = self.dashboard(owner)
        self.assertEqual(monitoring['shift_state'], 'other')
        self.assertEqual((monitoring['active_shift_report']['count'], monitoring['active_shift_report']['total']), (2, 45000))
        self.assertEqual(monitoring['active_shift_report']['shift_id'], pagi)
        self.assertEqual(monitoring['history'], [])
        # Contract: top-level active_shift_report.items is a name->quantity map;
        # recent_transactions[].items is a display string. These must not be
        # conflated after the report refactor.
        for label, report in (
            ('kasir', own['active_shift_report']),
            ('owner', monitoring['active_shift_report']),
        ):
            self.assertIsInstance(report['items'], dict, label)
            self.assertTrue(all(isinstance(qty, (int, float)) for qty in report['items'].values()), label)
            self.assertTrue(report['recent_transactions'], label)
            self.assertTrue(all(isinstance(tx.get('items'), str) for tx in report['recent_transactions']), label)
        with closing(connect_validated(self.db)) as d:
            d.execute('UPDATE duty SET closed=CURRENT_TIMESTAMP WHERE id=?', (pagi,))

            sore = self.duty(d, 'kasir', 'Sore')
            d.commit()
        own_sore = self.dashboard(kasir)
        self.assertEqual(own_sore['active']['id'], sore)
        self.assertEqual((own_sore['active_shift_report']['count'], own_sore['active_shift_report']['total']), (0, 0))
        self.assertEqual([(h['id'], h['slot'], h['cash_sales'], h['qr_sales']) for h in own_sore['history']],
                         [(pagi, 'Pagi', 45000, 0)])
        self.assertEqual((own_sore['report']['count'], own_sore['report']['total']), (2, 45000))
        monitoring_sore = self.dashboard(owner)
        self.assertEqual(monitoring_sore['active']['id'], sore)
        self.assertEqual((monitoring_sore['active_shift_report']['count'], monitoring_sore['active_shift_report']['total']), (0, 0))
        self.assertEqual([(h['id'], h['slot'], h['cash_sales']) for h in monitoring_sore['history']], [(pagi, 'Pagi', 45000)])
        self.assertEqual((monitoring_sore['report']['count'], monitoring_sore['report']['total']), (2, 45000))

    def test_reports_share_exact_wib_period_and_scope(self):
        owner = self.login('owner')
        with closing(connect_validated(self.db)) as d:
            sid = self.duty(d,'kasir')
            rows = [
                ('before','2025-12-31 16:59:59','Tunai',90000,0),
                ('start','2025-12-31 17:00:00','Kombinasi',7000,18000),
                ('last','2026-01-01 16:59:59','QRIS',0,30000),
                ('tomorrow','2026-01-01 17:00:00','Tunai',25000,0),
                ('next-month','2026-01-31 17:00:00','QRIS',0,99000),
            ]
            for row in rows:
                self.sale(d,sid,'kasir',*row)
            d.execute("INSERT INTO sale_item(sale_id,catalog_id,quantity,historical_price,subtotal,historical_name) VALUES('start',1,2,5000,10000,'Snapshot')")
            d.execute("UPDATE sale_item SET historical_price=15000,subtotal=15000 WHERE sale_id='start' AND catalog_id=0")
            self.sale(d,sid,'kasir','void','2026-01-01 15:00:00','QRIS',0,77777,'batal')
            d.execute('UPDATE duty SET closed=CURRENT_TIMESTAMP WHERE id=?',(sid,))
            other = self.duty(d,'owner',branch='OTHER')
            self.sale(d,other,'owner','outside','2026-01-01 12:00:00','Tunai',21000,0,branch='OTHER')
            d.commit()
        def report(**filters):
            return self.dashboard(owner,'report',filters)['report']
        day = report(date='2026-01-01',shift_id=sid,branch_id='PLAJU')
        self.assertEqual((day['count'],day['total'],day['tunai'],day['qr']),(2,55000,7000,48000))
        self.assertEqual(day['items'],{'Original':2,'Snapshot':2})
        self.assertEqual([r['id'] for r in day['recent_transactions']],['last','start'])
        self.assertEqual(day['recent_transactions'][1],dict(id='start',shift_id=sid,seller='kasir',created='2025-12-31T17:00:00Z',payment_method='Kombinasi',cash_amount=7000,qr_amount=18000,total=25000,items='Original x1; Snapshot x2'))
        month = report(period='2026-01')
        self.assertEqual((month['count'],month['total']),(3,80000))
        for empty in (report(date='2026-01-01',period='2026-02'),report(shift_id=999)):
            self.assertEqual((empty['count'],empty['total'],empty['items'],empty['recent_transactions']),(0,0,{},[]))
        self.assertNotIn('outside',json.dumps(report()))

    def test_invalid_filters_rejected_not_treated_as_all(self):
        owner = self.login('owner')
        for filters in ({'date':'2025-02-29'}, {'period':'2026-13'}, {'date':None}, {'shift_id':True}, {'shift_id':-1}, {'shift_id':2**64}, {'period':'2026-1'}, {'user':'kasir'}):
            with self.subTest(filters=filters):
                self.assertEqual(self.request('POST','report',filters,owner)[0],400)

    def test_recent_is_bounded_not_the_aggregate(self):
        owner = self.login('owner')
        with closing(connect_validated(self.db)) as d:
            sid = self.duty(d,'kasir')
            for n in range(12):
                self.sale(d,sid,'kasir',f'tx-{n:02d}',f'2026-01-01 01:00:{n:02d}','Tunai',1000,0)
            d.commit()
        report = self.dashboard(owner,'report',{'date':'2026-01-01'})['report']
        self.assertEqual((report['count'], report['total']), (12,12000))
        self.assertEqual([r['id'] for r in report['recent_transactions']], [f'tx-{n:02d}' for n in range(11,1,-1)])

    def test_schema_failure_is_unavailable_not_zero(self):
        owner = self.login('owner')
        with closing(connect_validated(self.db)) as d:
            d.execute('DROP VIEW stock')
            d.commit()
        status, body, _ = self.request('POST','state',{},owner)
        self.assertEqual(status,503)
        self.assertIs(body['ok'],False)
        self.assertNotIn('stock',body)
        self.assertNotIn('.sqlite',json.dumps(body))
