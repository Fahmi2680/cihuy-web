"""Regresi defensif F1 yang tidak dibuktikan oleh hitungan 59/31.

Semua data dibuat dari skema web di TemporaryDirectory(.local/test). Server
mendapat port 0, tanpa membaca server development, cookie browser, atau DB lama.
"""
from contextlib import closing, contextmanager
import http.client
import importlib
import json
import os
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

from . import csrf, server as web
from .database import DEFAULT_TEST_DIR, connect_validated
from . import schema as backend_schema
from .schema import initialize_database
from .auth import reset_rate_limiter

ORIGIN = 'http://localhost:54173'  # Nilai header saja; koneksi hanya ke port milik tes.


@contextmanager
def mode(dev, test):
    with patch.dict(os.environ):
        for key, value in [('CIHUY_DEV_MODE', dev), ('CIHUY_TEST_MODE', test)]:
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        os.environ['CIHUY_ALLOWED_ORIGINS'] = ORIGIN
        yield


@contextmanager
def site(db, dev='true', test='true'):
    # server.py membaca kebijakan cookie saat import. Reload hanya dalam proses unittest ini.
    try:
        with mode(dev, test):
            importlib.reload(web)
            with web.server(0, db) as httpd:
                thread = Thread(target=httpd.serve_forever, kwargs={'poll_interval': 0.02})
                thread.start()
                try:
                    yield httpd
                finally:
                    httpd.shutdown()
                    thread.join()
    finally:
        importlib.reload(web)


def request(httpd, method, op, body=None, *, cookie=None, token=None):
    headers = {'Origin': ORIGIN, 'Content-Type': 'application/json'}
    if cookie:
        headers['Cookie'] = cookie
    if token:
        headers['X-CSRF-Token'] = token
    data = body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode()
    with closing(http.client.HTTPConnection(*httpd.server_address, timeout=5)) as conn:
        conn.request(method, '/api/' + op, data, headers)
        res = conn.getresponse()
        return res.status, json.loads(res.read()), res.headers.get_all('Set-Cookie') or []


def attrs(header):
    # Jangan simpan nilai cookie. Setiap atribut adalah field terpisah setelah titik koma.
    parts = [s.strip().partition('=') for s in header.split(';')[1:]]
    return {key.lower(): value for key, _, value in parts}


class F1Preflight(unittest.TestCase):
    def setUp(self):
        DEFAULT_TEST_DIR.mkdir(parents=True, exist_ok=True)
        directory = tempfile.TemporaryDirectory(prefix='f3-guard-', dir=DEFAULT_TEST_DIR)
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / 'web.sqlite'
        reset_rate_limiter()

    def bootstrap(self, httpd):
        status, body, cookies = request(httpd, 'GET', 'csrf-token')
        self.assertEqual(status, 200)
        self.assertTrue(body.get('preauth'))
        return body['csrf_token'], cookies[0]

    def login(self, httpd):
        pre, cookie = self.bootstrap(httpd)
        status, body, cookies = request(httpd, 'POST', 'login',
            {'user': 'owner', 'password': backend_schema._fixture_password(self.db, 'owner')},
            cookie=cookie.split(';')[0], token=pre)
        self.assertEqual(status, 200)
        self.assertEqual(body.get('role'), 'owner')
        return next(c for c in cookies if c.startswith('session_token='))

    def account_count(self, dev, test):
        with mode(dev, test):
            initialize_database(self.db)
        with closing(connect_validated(self.db)) as d:
            return d.execute('SELECT count(*) FROM cashier').fetchone()[0]

    def test_explicit_non_dev_has_no_fixture_accounts(self):
        self.assertEqual(self.account_count('false', 'false'), 0)

    def test_unconfigured_mode_has_no_fixture_accounts(self):
        self.assertEqual(self.account_count(None, None), 0,
                         'Akun fixture memerlukan opt-in development atau test.')

    def test_explicit_test_mode_creates_fixture_accounts(self):
        self.assertEqual(self.account_count('false', 'true'), 2)

    def test_explicit_dev_mode_creates_fixture_accounts(self):
        # Explicit development mode may create development fixtures.
        self.assertEqual(self.account_count('true', 'false'), 2)

    def test_cookie_attributes_in_non_dev_mode(self):
        # Siapkan akun sintetis sebelum startup; server non-dev tidak menginisialisasi akun.
        self.assertEqual(self.account_count('true', 'false'), 2)
        with site(self.db, 'false', 'false') as httpd:
            _, pre = self.bootstrap(httpd)
            session = self.login(httpd)
            for kind, header, ttl in [('preauth', pre, 300), ('session', session, 43200)]:
                with self.subTest(cookie=kind):
                    a = attrs(header)
                    self.assertEqual(a.get('samesite'), 'Lax')
                    self.assertEqual(a.get('path'), '/')
                    self.assertIn('httponly', a)
                    self.assertIn('secure', a, f'{kind}: atribut Secure tidak terpisah')
                    self.assertEqual(a.get('max-age'), str(ttl))

    def test_preauth_expires_without_being_consumed(self):
        with patch('backend.csrf.time.time', return_value=1000):
            pre = csrf.generate_preauth_token()
        self.addCleanup(csrf.consume_preauth_token, pre)
        with patch('backend.csrf.time.time', return_value=1000 + csrf.PREAUTH_TTL_SECONDS):
            self.assertFalse(csrf.validate_preauth_token(pre))

    def test_preauth_expiry_is_enforced_at_login(self):
        # Konteks belum pernah dipakai. Hanya jam fixture yang dipindah ke batas TTL.
        with site(self.db) as httpd:
            with patch('backend.csrf.time.time', return_value=2000):
                pre, header = self.bootstrap(httpd)
            self.addCleanup(csrf.consume_preauth_token, pre)
            with patch('backend.csrf.time.time', return_value=2000 + csrf.PREAUTH_TTL_SECONDS):
                status, _, _ = request(httpd, 'POST', 'login', {}, cookie=header.split(';')[0], token=pre)
            self.assertEqual(status, 403)
            with closing(connect_validated(self.db)) as d:
                self.assertEqual(d.execute('SELECT count(*) FROM session').fetchone()[0], 0)

    def test_distinct_preauth_contexts_on_same_server(self):
        with site(self.db) as httpd:
            a, _ = self.bootstrap(httpd)
            _, b = self.bootstrap(httpd)
            status, _, _ = request(httpd, 'POST', 'login', {}, cookie=b.split(';')[0], token=a)
            self.assertEqual(status, 403)
            with closing(connect_validated(self.db)) as d:
                self.assertEqual(d.execute('SELECT count(*) FROM session').fetchone()[0], 0)

    def test_login_input_and_json_validation_after_genuine_bootstrap(self):
        with site(self.db) as httpd:
            for description, invalid in [('kolom kosong', {'user': '', 'password': ''}),
                                          ('JSON tidak lengkap', b'{')]:
                with self.subTest(description=description):
                    pre, cookie = self.bootstrap(httpd)
                    status, body, _ = request(httpd, 'POST', 'login', invalid,
                                              cookie=cookie.split(';')[0], token=pre)
                    self.assertEqual(status, 400)
                    self.assertIs(body['ok'], False)

    def test_small_post_split_across_writes_returns_complete_denial(self):
        # Header dan JSON dari klien HTTP dapat tiba dalam penulisan terpisah.
        # Periksa respons lengkap, tanpa retry atau mengabaikan error socket.
        import time
        with site(self.db, 'false', 'false') as httpd:
            for op, expected in [('login', 403), ('open', 401)]:
                with self.subTest(op=op), closing(http.client.HTTPConnection(*httpd.server_address, timeout=3)) as conn:
                    conn.putrequest('POST', '/api/' + op)
                    conn.putheader('Origin', ORIGIN)
                    conn.putheader('Content-Type', 'application/json')
                    conn.putheader('Content-Length', '2')
                    conn.endheaders()
                    time.sleep(0.015)  # Pisahkan dua penulisan normal, bukan retry.
                    conn.send(b'{}')
                    with conn.getresponse() as response:
                        body = response.read()
                        self.assertEqual(response.status, expected)
                        self.assertEqual(len(body), int(response.getheader('Content-Length')))
                        self.assertIs(json.loads(body)['ok'], False)
            with closing(connect_validated(self.db)) as d:
                self.assertEqual(d.execute('SELECT count(*) FROM session').fetchone()[0], 0)
                self.assertEqual(d.execute('SELECT count(*) FROM duty').fetchone()[0], 0)

    def test_login_requires_preauth(self):
        with site(self.db) as httpd:
            status, _, _ = request(httpd, 'POST', 'login', {})
            self.assertEqual(status, 403)

    def test_rejected_logout_preserves_session(self):
        with site(self.db) as httpd:
            cookie = self.login(httpd).split(';')[0]
            for token in (None, 'bukan-token-sesi'):
                status, _, _ = request(httpd, 'POST', 'logout', {}, cookie=cookie, token=token)
                self.assertEqual(status, 403)
                self.assertEqual(request(httpd, 'GET', 'session', cookie=cookie)[0], 200)

    def test_second_login_revokes_previously_active_session(self):
        with site(self.db) as httpd:
            previous = self.login(httpd).split(';')[0]
            self.assertEqual(request(httpd, 'GET', 'session', cookie=previous)[0], 200)
            current = self.login(httpd).split(';')[0]
            # Jangan sertakan nilai cookie dalam output unittest, juga saat gagal.
            self.assertTrue(previous != current, 'Identitas sesi harus berganti pada login baru.')
            self.assertEqual(request(httpd, 'GET', 'session', cookie=previous)[0], 401)
            self.assertEqual(request(httpd, 'GET', 'session', cookie=current)[0], 200)

    def test_loopback_isolated_port_and_rejected_mutation_preserves_ledger(self):
        with site(self.db) as httpd:
            self.assertEqual(httpd.server_address[0], '127.0.0.1')
            self.assertNotIn(httpd.server_port, (5173, 8765, 8780))
            with closing(connect_validated(self.db)) as d:
                tables = ('duty', 'stock_movement', 'sale', 'catalog', 'delivery')
                def ledger():
                    return tuple(tuple(tuple(x) for x in d.execute('SELECT * FROM ' + t + ' ORDER BY rowid')) for t in tables)
                before = ledger()
                self.assertEqual(request(httpd, 'POST', 'open', {})[0], 401)
                self.assertEqual(ledger(), before)


if __name__ == '__main__':
    unittest.main()
