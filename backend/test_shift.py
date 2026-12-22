"""Behavioral tests for POST /api/open (F3-A shift opening).

Runs an isolated synthetic backend on port 0 in development/test mode and
exercises real HTTP: authentication, CSRF, Origin, validation, the one_active
invariant (at most one open shift), and concurrent open requests.
"""
from contextlib import closing, contextmanager
import http.client
import json
import os
import threading
from pathlib import Path
import tempfile
from threading import Thread
from unittest.mock import patch
import unittest

from . import server as web
from .database import DEFAULT_TEST_DIR, connect_validated
from . import schema as backend_schema

ORIGIN = "http://localhost:54173"


@contextmanager
def mode(dev, test):
    with patch.dict(os.environ):
        for key, value in [("CIHUY_DEV_MODE", dev), ("CIHUY_TEST_MODE", test)]:
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        os.environ["CIHUY_ALLOWED_ORIGINS"] = ORIGIN
        yield


@contextmanager
def site(db, dev="true", test="true"):
    """server.py reads cookie policy at import; reload inside the patched env."""
    try:
        with mode(dev, test):
            import importlib
            importlib.reload(web)
            with web.server(0, db) as httpd:
                t = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02})
                t.start()
                try:
                    yield httpd
                finally:
                    httpd.shutdown()
                    t.join()
    finally:
        import importlib
        importlib.reload(web)


def http_req(httpd, method, op, body=None, *, cookie=None, token=None, origin=ORIGIN):
    headers = {"Origin": origin, "Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    if token:
        headers["X-CSRF-Token"] = token
    data = None if body is None else json.dumps(body).encode()
    with closing(http.client.HTTPConnection(*httpd.server_address, timeout=10)) as conn:
        conn.request(method, "/api/" + op, data, headers)
        res = conn.getresponse()
        raw = res.read()
        return res.status, json.loads(raw) if raw else {}, res.getheader("Set-Cookie") or ""


def get_cookie(res_headers, name):
    return next((h for h in res_headers.split(",") if h.startswith(name + "=")), None)


class ShiftOpenTests(unittest.TestCase):
    def setUp(self):
        DEFAULT_TEST_DIR.mkdir(parents=True, exist_ok=True)
        d = tempfile.TemporaryDirectory(prefix="shift-open-", dir=DEFAULT_TEST_DIR)
        self.addCleanup(d.cleanup)
        self.db = Path(d.name) / "shift.sqlite"

    def login(self, httpd, user="kasir"):
        status, pre_body, preauth_set_cookie = http_req(httpd, "GET", "csrf-token")
        self.assertEqual(status, 200)
        preauth_cookie = get_cookie(preauth_set_cookie, "csrf_preauth")
        self.assertIsNotNone(preauth_cookie)
        preauth_cookie = preauth_cookie.split(";")[0]  # csrf_preauth=value
        status, _, session_set_cookie = http_req(
            httpd, "POST", "login",
            {"user": user, "password": backend_schema._fixture_password(self.db, user)},
            cookie=preauth_cookie, token=pre_body["csrf_token"],  # token VALUE from body
        )
        self.assertEqual(status, 200)
        session_cookie = get_cookie(session_set_cookie, "session_token")
        self.assertIsNotNone(session_cookie)
        status, body, _ = http_req(
            httpd, "GET", "csrf-token",
            cookie=session_cookie.split(";")[0],
        )
        self.assertEqual(status, 200)
        return {
            "Cookie": session_cookie.split(";")[0],
            "X-CSRF-Token": body["csrf_token"],
        }

    def open_shift(self, auth, slot="Pagi", incoming=0, physical=0, float_cash=0):
        with closing(connect_validated(self.db)) as d:
            holders = [row[0] for row in d.execute("select id from catalog where branch_id='PLAJU' and is_active=1 and stock_mode='independent' order by id")]
            counts = []
            for cid in holders:
                bal = d.execute("select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity else -quantity end),0) from stock_movement where branch_id='PLAJU' and catalog_id=?", (cid,)).fetchone()[0]
                counts.append({"catalog_id": cid, "physical_quantity": physical if cid == 5 else bal})
        return http_req(
            self._httpd, "POST", "open",
            {"slot": slot, "incoming": incoming, "physical": physical, "inventory_counts": counts, "float_cash": float_cash},
            cookie=auth["Cookie"], token=auth["X-CSRF-Token"],
        )

    def test_open_creates_active_shift(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            status, body, _ = self.open_shift(auth, slot="Pagi", incoming=10, physical=0, float_cash=0)
            self.assertEqual(status, 200, body)
            self.assertTrue(body["ok"])
            self.assertIsInstance(body["stock"], int)
            with closing(connect_validated(self.db)) as d:
                duty = d.execute(
                    "select slot, sys_open, phys_open, float_cash, closed from duty "
                    "order by id desc limit 1"
                ).fetchone()
                self.assertIsNone(duty[4], "shift harus aktif (closed NULL)")
                self.assertEqual(duty[0], "Pagi")
                self.assertEqual(duty[2], 0, "physical 0 harus diterima")
                self.assertEqual(duty[3], 0, "float_cash 0 harus diterima")

    def test_open_rejects_second_active_shift(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.assertEqual(self.open_shift(auth, slot="Pagi")[0], 200)
            auth2 = self.login(httpd, "owner")
            status, body, _ = self.open_shift(auth2, slot="Sore", incoming=5)
            self.assertEqual(status, 409, body)
            self.assertFalse(body["ok"])

    def test_open_rejects_invalid_slot(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            for bad in ("Malam", "", None, 123):
                status, _, _ = self.open_shift(auth, slot=bad)
                self.assertEqual(status, 400, (bad,))

    def test_open_rejects_negative_fields(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            for field in ("incoming", "physical", "float_cash"):
                with self.subTest(field=field):
                    body = {"slot": "Pagi", "incoming": 0, "physical": 0, "float_cash": 0}
                    body[field] = -1
                    status, _, _ = http_req(
                        httpd, "POST", "open", body,
                        cookie=auth["Cookie"], token=auth["X-CSRF-Token"],
                    )
                    self.assertEqual(status, 400)

    def test_open_requires_authentication_and_csrf(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            status, _, _ = http_req(
                httpd, "POST", "open", {"slot": "Pagi", "incoming": 0, "physical": 0, "float_cash": 0},
            )
            self.assertEqual(status, 401)
            auth = self.login(httpd, "kasir")
            status, _, _ = http_req(
                httpd, "POST", "open", {"slot": "Pagi", "incoming": 0, "physical": 0, "float_cash": 0},
                cookie=auth["Cookie"], token="bukan-token",
            )
            self.assertEqual(status, 403)

    def test_concurrent_open_creates_at_most_one_active_shift(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            results = []
            def attempt():
                results.append(self.open_shift(auth, slot="Pagi")[0])
            threads = [Thread(target=attempt) for _ in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(results.count(200), 1, f"expected 1 success, got {results}")
            self.assertEqual(results.count(409), 7, results)
            with closing(connect_validated(self.db)) as d:
                active = d.execute("select count(*) from duty where closed is null").fetchone()[0]
                self.assertEqual(active, 1, f"active shifts={active}")


    def test_missing_session_returns_401(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            status, _, _ = http_req(httpd, "POST", "open",
                {"slot": "Pagi", "incoming": 0, "physical": 100, "float_cash": 50000})
            self.assertEqual(status, 401)

    def test_missing_csrf_returns_403(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            status, _, _ = http_req(
                httpd, "POST", "open",
                {"slot": "Pagi", "incoming": 0, "physical": 100, "float_cash": 50000},
                cookie=auth["Cookie"], token="",
            )
            self.assertEqual(status, 403)

    def test_invalid_origin_returns_403(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            status, _, _ = http_req(
                httpd, "POST", "open",
                {"slot": "Pagi", "incoming": 0, "physical": 100, "float_cash": 50000},
                cookie=auth["Cookie"], token=auth["X-CSRF-Token"],
                origin="http://evil.example",
            )
            self.assertEqual(status, 403)

    def test_physical_zero_accepted(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            status, body, _ = self.open_shift(auth, physical=0, float_cash=0)
            self.assertEqual(status, 200, body)
            self.assertEqual(body["stock"], 75)

    def test_missing_physical_rejected(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            status, _, _ = http_req(httpd, "POST", "open",
                {"slot": "Pagi", "incoming": 0, "float_cash": 50000},
                cookie=auth["Cookie"], token=auth["X-CSRF-Token"])
            self.assertEqual(status, 400)

    def test_missing_float_cash_rejected(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            status, _, _ = http_req(httpd, "POST", "open",
                {"slot": "Pagi", "incoming": 0, "physical": 100},
                cookie=auth["Cookie"], token=auth["X-CSRF-Token"])
            self.assertEqual(status, 400)

    def test_boolean_physical_rejected(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            status, _, _ = http_req(httpd, "POST", "open",
                {"slot": "Pagi", "incoming": 0, "physical": True, "float_cash": 50000},
                cookie=auth["Cookie"], token=auth["X-CSRF-Token"])
            self.assertEqual(status, 400)

    def test_sys_open_equals_stock_plus_incoming(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            status, body, _ = self.open_shift(auth, incoming=40, physical=100)
            self.assertEqual(status, 200, body)
            self.assertEqual(body["stock"], 115)
            with closing(connect_validated(self.db)) as d:
                self.assertEqual(d.execute("select sys_open from duty").fetchone()[0], 115)
                self.assertEqual(d.execute("select remaining from stock").fetchone()[0], 115)

    def test_empty_slot_rejected(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            status, _, _ = self.open_shift(auth, slot="")
            self.assertEqual(status, 400)

    def test_negative_float_cash_rejected(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            status, _, _ = http_req(httpd, "POST", "open",
                {"slot": "Pagi", "incoming": 0, "physical": 100, "float_cash": -5000},
                cookie=auth["Cookie"], token=auth["X-CSRF-Token"])
            self.assertEqual(status, 400)

    def test_no_operational_database_access(self):
        self.assertNotIn("cihuy-android", str(self.db))
        self.assertNotIn("plaju-central", str(self.db))