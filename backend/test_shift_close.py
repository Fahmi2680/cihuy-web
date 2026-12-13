"""Behavioral tests for F3-B: /api/delivery, /api/preview-close, /api/close.

Isolated synthetic backend on port 0 (dev/test mode). Exercises real HTTP:
delivery idempotency (ref per duty), ownership, qty/ref validation; preview-close
cash math with QRIS excluded and no mutation; close diffs + pending discrepancy
recording that must NOT overwrite system stock; duplicate close rejected.
"""
from contextlib import closing, contextmanager
import http.client
import json
import os
import threading
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest

from . import server as web
from .database import DEFAULT_TEST_DIR, connect_validated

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


class ShiftCloseTests(unittest.TestCase):
    def setUp(self):
        DEFAULT_TEST_DIR.mkdir(parents=True, exist_ok=True)
        d = tempfile.TemporaryDirectory(prefix="shift-close-", dir=DEFAULT_TEST_DIR)
        self.addCleanup(d.cleanup)
        self.db = Path(d.name) / "close.sqlite"

    def login(self, httpd, user="kasir"):
        status, pre_body, preauth_set_cookie = http_req(httpd, "GET", "csrf-token")
        self.assertEqual(status, 200)
        preauth_cookie = get_cookie(preauth_set_cookie, "csrf_preauth").split(";")[0]
        status, _, session_set_cookie = http_req(
            httpd, "POST", "login",
            {"user": user, "password": user + "_pass_test_fixture_2026"},
            cookie=preauth_cookie, token=pre_body["csrf_token"],
        )
        self.assertEqual(status, 200)
        session_cookie = get_cookie(session_set_cookie, "session_token").split(";")[0]
        status, body, _ = http_req(httpd, "GET", "csrf-token", cookie=session_cookie)
        self.assertEqual(status, 200)
        return {"Cookie": session_cookie, "X-CSRF-Token": body["csrf_token"]}

    def open_shift(self, auth, slot="Pagi", incoming=0, physical=0, float_cash=0):
        return http_req(
            self._httpd, "POST", "open",
            {"slot": slot, "incoming": incoming, "physical": physical, "float_cash": float_cash},
            cookie=auth["Cookie"], token=auth["X-CSRF-Token"],
        )

    def call(self, auth, op, body):
        return http_req(
            self._httpd, "POST", op, body,
            cookie=auth["Cookie"], token=auth["X-CSRF-Token"],
        )

    def add_sale(self, duty_id, user, payment_method, cash_amount, qr_amount, key):
        """Insert a synthetic active sale directly (POS /api/sale not authorized in F3)."""
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "INSERT INTO sale(id,menu,qty,method,received,duty_id,seller,payment_method,cash_amount,qr_amount) "
                "VALUES(?,?,1,'Tunai',?,?,?,?,?,?)",
                (key, 0, cash_amount + qr_amount, duty_id, user, payment_method, cash_amount, qr_amount),
            )

    def stock(self):
        with closing(connect_validated(self.db)) as d:
            return d.execute("select remaining from stock").fetchone()[0]

    def test_delivery_increments_stock_once_and_idempotent(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            _, opened, _ = self.open_shift(auth, float_cash=0)
            duty_id = self._last_duty_id()
            before = self.stock()
            # 85 -> +40 = 125 (contract example)
            status, body, _ = self.call(auth, "delivery", {"shift": duty_id, "qty": 40, "ref": "SUPPLIES-1"})
            self.assertEqual(status, 200, body)
            self.assertEqual(body["stock"], before + 40)
            # same ref same qty -> idempotent, no second movement
            status2, body2, _ = self.call(auth, "delivery", {"shift": duty_id, "qty": 40, "ref": "SUPPLIES-1"})
            self.assertEqual(status2, 200, body2)
            self.assertTrue(body2.get("duplicate"))
            self.assertEqual(body2["stock"], before + 40, "duplicate must not add stock")
            # same ref different qty -> 409
            status3, body3, _ = self.call(auth, "delivery", {"shift": duty_id, "qty": 50, "ref": "SUPPLIES-1"})
            self.assertEqual(status3, 409, body3)
            self.assertEqual(self.stock(), before + 40, "stock unchanged after 409")

    def test_delivery_rejects_bad_qty_ref_and_other_shift(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            _, _, _ = self.open_shift(auth, float_cash=0)
            duty_id = self._last_duty_id()
            # invalid qty
            for bad_qty in (0, -1, 1000001, 1.5, "5", True):
                status, _, _ = self.call(auth, "delivery", {"shift": duty_id, "qty": bad_qty, "ref": "R1"})
                self.assertEqual(status, 400, (bad_qty,))
            # invalid ref
            for bad_ref in ("", " bad", "a" * 49, "has space", "bad!ref"):
                status, _, _ = self.call(auth, "delivery", {"shift": duty_id, "qty": 1, "ref": bad_ref})
                self.assertEqual(status, 400, (bad_ref,))
            # shift not active / not owned: close first then try delivery on it
            self.call(auth, "close", {"shift": duty_id, "physical": self.stock(), "expenses": 0, "deposit": 0})
            status, body, _ = self.call(auth, "delivery", {"shift": duty_id, "qty": 1, "ref": "R2"})
            self.assertEqual(status, 409, body)

    def test_preview_close_expected_cash_excludes_qris_and_no_mutation(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=100000)
            duty_id = self._last_duty_id()
            # cash: Tunai 50000 + Kombinasi cash 20000 ; QRIS: QRIS 30000 + Kombinasi qr 10000
            self.add_sale(duty_id, "kasir", "Tunai", 50000, 0, "S1")
            self.add_sale(duty_id, "kasir", "QRIS", 0, 30000, "S2")
            self.add_sale(duty_id, "kasir", "Kombinasi", 20000, 10000, "S3")
            status, body, _ = self.call(auth, "preview-close", {"shift": duty_id})
            self.assertEqual(status, 200, body)
            # cash_sales = 50000 + 20000 = 70000 ; qr_sales = 30000 + 10000 = 40000
            self.assertEqual(body["cash_sales"], 70000)
            self.assertEqual(body["qr_sales"], 40000)
            self.assertEqual(body["float_cash"], 100000)
            # expected = 100000 + 70000 - 0 = 170000 (QRIS not in expected/cash)
            self.assertEqual(body["expected"], 170000)
            # preview does not mutate: shift still active
            with closing(connect_validated(self.db)) as d:
                self.assertIsNone(d.execute("select closed from duty where id=?", (duty_id,)).fetchone()[0])

    def test_close_computes_diffs_and_records_pending_discrepancy_without_stock_change(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=100000)
            duty_id = self._last_duty_id()
            self.add_sale(duty_id, "kasir", "Tunai", 50000, 0, "S1")
            before_stock = self.stock()  # no sales moved stock in this test
            # close with expenses 5000, deposit 145000, physical != system (physical = before_stock - 3)
            status, body, _ = self.call(
                auth, "close",
                {"shift": duty_id, "physical": before_stock - 3, "expenses": 5000, "deposit": 145000,
                 "idempotency_key": "close-1", "reason": "Korosi stok uji"},
            )
            self.assertEqual(status, 200, body)
            # expected = 100000 + 50000 - 5000 = 145000 ; cash_diff = 145000 - 145000 = 0
            self.assertEqual(body["expected"], 145000)
            self.assertEqual(body["cash_diff"], 0)
            # phys_diff = (before_stock - 3) - before_stock = -3
            self.assertEqual(body["phys_diff"], -3)
            # discrepancy recorded pending, and system stock NOT overwritten (still before_stock)
            with closing(connect_validated(self.db)) as d:
                disc = d.execute(
                    "select sys_stock_at_audit, phys_stock_at_audit, diff, check_status, reporter "
                    "from stock_discrepancy where duty_id=?",
                    (duty_id,),
                ).fetchone()
                self.assertIsNotNone(disc, "selisih harus direkam")
                self.assertEqual(disc[0], before_stock)
                self.assertEqual(disc[1], before_stock - 3)
                self.assertEqual(disc[2], -3)
                self.assertEqual(disc[3], "pending")
                self.assertEqual(disc[4], "kasir")
                # stock unchanged
                self.assertEqual(d.execute("select remaining from stock").fetchone()[0], before_stock)

    def test_close_no_discrepancy_when_phys_matches_system(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=0)
            duty_id = self._last_duty_id()
            before_stock = self.stock()
            status, body, _ = self.call(
                auth, "close",
                {"shift": duty_id, "physical": before_stock, "expenses": 0, "deposit": 0,
                 "idempotency_key": "close-clean"},
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["phys_diff"], 0)
            with closing(connect_validated(self.db)) as d:
                n = d.execute("select count(*) from stock_discrepancy where duty_id=?", (duty_id,)).fetchone()[0]
                self.assertEqual(n, 0, "tanpa selisih tidak boleh ada rekam selisih")

    def test_close_rejects_duplicate_and_other_operators_shift(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=0)
            duty_id = self._last_duty_id()
            # close once
            self.assertEqual(
                self.call(auth, "close", {"shift": duty_id, "physical": self.stock(), "expenses": 0, "deposit": 0})[0],
                200,
            )
            # duplicate close -> 409
            status, body, _ = self.call(
                auth, "close",
                {"shift": duty_id, "physical": self.stock(), "expenses": 0, "deposit": 0,
                 "idempotency_key": "close-dup"},
            )
            self.assertEqual(status, 409, body)
            # owner cannot close kasir's shift
            auth_owner = self.login(httpd, "owner")
            self.open_shift(auth_owner, float_cash=0)
            kasir_duty = duty_id
            status2, body2, _ = self.call(
                auth_owner, "close",
                {"shift": kasir_duty, "physical": 0, "expenses": 0, "deposit": 0,
                 "idempotency_key": "close-owner"},
            )
            self.assertEqual(status2, 409, body2)

    def _last_duty_id(self):
        with closing(connect_validated(self.db)) as d:
            return d.execute("select max(id) from duty").fetchone()[0]
