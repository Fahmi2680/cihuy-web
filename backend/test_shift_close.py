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
import time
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
            {"user": user, "password": backend_schema._fixture_password(self.db, user)},
            cookie=preauth_cookie, token=pre_body["csrf_token"],
        )
        self.assertEqual(status, 200)
        session_cookie = get_cookie(session_set_cookie, "session_token").split(";")[0]
        status, body, _ = http_req(httpd, "GET", "csrf-token", cookie=session_cookie)
        self.assertEqual(status, 200)
        return {"Cookie": session_cookie, "X-CSRF-Token": body["csrf_token"]}

    def open_shift(self, auth, slot="Pagi", incoming=0, physical=None, float_cash=0):
        with closing(connect_validated(self.db)) as d:
            holders = [row[0] for row in d.execute("select id from catalog where branch_id='PLAJU' and is_active=1 and stock_mode='independent' order by id")]
            counts = []
            for cid in holders:
                bal = d.execute("select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity else -quantity end),0) from stock_movement where branch_id='PLAJU' and catalog_id=?", (cid,)).fetchone()[0]
                counts.append({"catalog_id": cid, "physical_quantity": ((bal + incoming) if physical is None else physical) if cid == 5 else bal})
        return http_req(
            self._httpd, "POST", "open",
            {"slot": slot, "incoming": incoming, "physical": physical, "inventory_counts": counts, "float_cash": float_cash},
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

    def allocate_ref(self, auth, operation_id):
        status, body, _ = self.call(auth, "delivery-reference", {"operation_id": operation_id})
        self.assertEqual(status, 200, body)
        return body["ref"]

    def test_delivery_increments_stock_once_and_idempotent(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            _, opened, _ = self.open_shift(auth, float_cash=0)
            duty_id = self._last_duty_id()
            before = self.stock()
            # 85 -> +40 = 125 (contract example)
            ref = self.allocate_ref(auth, "op-close-basic-001")
            status, body, _ = self.call(auth, "delivery", {"shift": duty_id, "items": [{"catalog_id": 5, "quantity": 40}], "ref": ref, "operation_id": "op-close-basic-001"})
            self.assertEqual(status, 200, body)
            self.assertEqual(body["stock"], before + 40)
            # same ref same qty -> idempotent, no second movement
            status2, body2, _ = self.call(auth, "delivery", {"shift": duty_id, "items": [{"catalog_id": 5, "quantity": 40}], "ref": ref, "operation_id": "op-close-basic-001"})
            self.assertEqual(status2, 200, body2)
            self.assertTrue(body2.get("duplicate"))
            self.assertEqual(body2["stock"], before + 40, "duplicate must not add stock")
            # same ref different qty -> 409
            status3, body3, _ = self.call(auth, "delivery", {"shift": duty_id, "items": [{"catalog_id": 5, "quantity": 50}], "ref": ref, "operation_id": "op-close-basic-001"})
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
                status, _, _ = self.call(auth, "delivery", {"shift": duty_id, "items": [{"catalog_id": 5, "quantity": bad_qty}], "ref": "R1", "operation_id": "op-close-badqty"})
                self.assertEqual(status, 400, (bad_qty,))
            # invalid ref
            for bad_ref in ("", " bad", "a" * 49, "has space", "bad!ref"):
                status, _, _ = self.call(auth, "delivery", {"shift": duty_id, "items": [{"catalog_id": 5, "quantity": 1}], "ref": bad_ref, "operation_id": "op-close-badref"})
                self.assertEqual(status, 400, (bad_ref,))
            # shift not active / not owned: allocate, close first, then try delivery on it
            alloc_ref = self.allocate_ref(auth, "op-close-reject-002")
            self.call(auth, "close", {"shift": duty_id, "physical": self.stock(), "expenses": 0, "deposit": 0, "preview_expected": 0, "preview_stock": self.stock()})
            status, body, _ = self.call(auth, "delivery", {"shift": duty_id, "items": [{"catalog_id": 5, "quantity": 1}], "ref": alloc_ref, "operation_id": "op-close-reject-002"})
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
                 "idempotency_key": "close-1", "reason": "Korosi stok uji",
                 "preview_expected": 145000, "preview_stock": before_stock},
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
                 "idempotency_key": "close-clean", "preview_expected": 0,
                 "preview_stock": before_stock},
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
                self.call(auth, "close", {"shift": duty_id, "physical": self.stock(), "expenses": 0, "deposit": 0, "preview_expected": 0, "preview_stock": self.stock()})[0],
                200,
            )
            # duplicate close -> 409
            status, body, _ = self.call(
                auth, "close",
                {"shift": duty_id, "physical": self.stock(), "expenses": 0, "deposit": 0,
                 "idempotency_key": "close-dup", "preview_expected": 0,
                 "preview_stock": self.stock()},
            )
            self.assertEqual(status, 409, body)
            # owner cannot close kasir's shift
            auth_owner = self.login(httpd, "owner")
            self.open_shift(auth_owner, float_cash=0)
            kasir_duty = duty_id
            status2, body2, _ = self.call(
                auth_owner, "close",
                {"shift": kasir_duty, "physical": 0, "expenses": 0, "deposit": 0,
                 "idempotency_key": "close-owner", "preview_expected": 0,
                 "preview_stock": self.stock()},
            )
            self.assertEqual(status2, 409, body2)

    def _last_duty_id(self):
        with closing(connect_validated(self.db)) as d:
            return d.execute("select max(id) from duty").fetchone()[0]

    def test_preview_close_uses_supplied_expenses_and_rejects_invalid(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=50000)
            duty_id = self._last_duty_id()
            self.add_sale(duty_id, "kasir", "Tunai", 48000, 0, "PX1")
            self.add_sale(duty_id, "kasir", "QRIS", 0, 40000, "PX2")
            status, body, _ = self.call(auth, "preview-close", {"shift": duty_id, "expenses": 5000})
            self.assertEqual(status, 200, body)
            self.assertEqual(body["expected"], 93000)  # 50000+48000-5000, QRIS excluded
            self.assertEqual(body["expenses"], 5000)
            for bad in (-1, 1.5, True, "5000", 2**53):
                st, bd, _ = self.call(auth, "preview-close", {"shift": duty_id, "expenses": bad})
                self.assertEqual(st, 400, (bad, bd))

    def test_close_requires_reason_for_stock_and_cash_discrepancy_and_rolls_back(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=50000)
            duty_id = self._last_duty_id()
            self.add_sale(duty_id, "kasir", "Tunai", 48000, 0, "CX1")
            before = self.stock()
            # stock discrepancy without reason -> 400, still active
            st, bd, _ = self.call(auth, "close", {"shift": duty_id, "physical": before - 1, "expenses": 5000, "deposit": 93000, "idempotency_key": "rc1", "preview_expected": 93000, "preview_stock": before})
            self.assertEqual(st, 400, bd)
            with closing(connect_validated(self.db)) as d:
                self.assertIsNone(d.execute("select closed from duty where id=?", (duty_id,)).fetchone()[0])
            # cash discrepancy (deposit 90000 vs expected 93000) without reason -> 400
            st2, bd2, _ = self.call(auth, "close", {"shift": duty_id, "physical": before, "expenses": 5000, "deposit": 90000, "idempotency_key": "rc2", "preview_expected": 93000, "preview_stock": before})
            self.assertEqual(st2, 400, bd2)
            with closing(connect_validated(self.db)) as d:
                self.assertIsNone(d.execute("select closed from duty where id=?", (duty_id,)).fetchone()[0])
            # with trimmed reason succeeds; cash_diff -3000
            st3, bd3, _ = self.call(auth, "close", {"shift": duty_id, "physical": before, "expenses": 5000, "deposit": 90000, "idempotency_key": "rc3", "reason": "  Selisih kas uji  ", "preview_expected": 93000, "preview_stock": before})
            self.assertEqual(st3, 200, bd3)
            self.assertEqual(bd3["expected"], 93000)
            self.assertEqual(bd3["cash_diff"], -3000)

    def test_close_discrepancy_timestamp_is_parseable_and_reason_preserved(self):
        from datetime import datetime
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=0)
            duty_id = self._last_duty_id()
            before = self.stock()
            st, bd, _ = self.call(auth, "close", {"shift": duty_id, "physical": before - 2, "expenses": 0, "deposit": 0, "idempotency_key": "ts1", "reason": "Rusak uji", "preview_expected": 0, "preview_stock": before})
            self.assertEqual(st, 200, bd)
            with closing(connect_validated(self.db)) as d:
                reason, reported_at = d.execute("select reason, reported_at from stock_discrepancy where duty_id=?", (duty_id,)).fetchone()
                self.assertEqual(reason, "Rusak uji")
                self.assertNotEqual(reported_at, "CURRENT_TIMESTAMP")
                parsed = datetime.strptime(reported_at, "%Y-%m-%dT%H:%M:%SZ")
                self.assertIsNotNone(parsed)

    def test_close_idempotency_conflict_rolls_back_second_shift(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=0)
            duty_a = self._last_duty_id()
            before_a = self.stock()
            st, bd, _ = self.call(auth, "close", {"shift": duty_a, "physical": before_a - 1, "expenses": 0, "deposit": 0, "idempotency_key": "KEY-A", "reason": "Selisih A", "preview_expected": 0, "preview_stock": before_a})
            self.assertEqual(st, 200, bd)
            self.open_shift(auth, slot="Sore", float_cash=0)
            duty_b = self._last_duty_id()
            self.assertNotEqual(duty_a, duty_b)
            before_b = self.stock()
            st2, bd2, _ = self.call(auth, "close", {"shift": duty_b, "physical": before_b - 1, "expenses": 0, "deposit": 0, "idempotency_key": "KEY-A", "reason": "Selisih B", "preview_expected": 0, "preview_stock": before_b})
            self.assertEqual(st2, 409, bd2)
            with closing(connect_validated(self.db)) as d:
                self.assertIsNone(d.execute("select closed from duty where id=?", (duty_b,)).fetchone()[0], "shift B must remain active")
                n = d.execute("select count(*) from stock_discrepancy where idempotency_key='KEY-A'").fetchone()[0]
                self.assertEqual(n, 1)
                self.assertEqual(d.execute("select remaining from stock").fetchone()[0], before_b)

    def test_close_rejects_stale_preview_snapshot_and_oversized_ints(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=10000)
            duty_id = self._last_duty_id()
            before = self.stock()
            st, bd, _ = self.call(auth, "close", {"shift": duty_id, "physical": before, "expenses": 0, "deposit": 10000, "idempotency_key": "sp1", "preview_expected": 999, "preview_stock": before})
            self.assertEqual(st, 409, bd)
            st2, bd2, _ = self.call(auth, "close", {"shift": duty_id, "physical": before, "expenses": 0, "deposit": 10000, "idempotency_key": "sp2", "preview_expected": 10000, "preview_stock": before + 5})
            self.assertEqual(st2, 409, bd2)
            for bad in (2**53, 2**64):
                st3, bd3, _ = self.call(auth, "close", {"shift": duty_id, "physical": bad, "expenses": 0, "deposit": 0, "idempotency_key": "sp3", "preview_expected": 10000, "preview_stock": before})
                self.assertEqual(st3, 400, (bad, bd3))
            with closing(connect_validated(self.db)) as d:
                self.assertIsNone(d.execute("select closed from duty where id=?", (duty_id,)).fetchone()[0])

    def test_concurrent_same_ref_delivery_increments_once(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=0)
            duty_id = self._last_duty_id()
            before = self.stock()
            conc_ref = self.allocate_ref(auth, "op-close-conc-003")
            results = []
            def work():
                results.append(self.call(auth, "delivery", {"shift": duty_id, "items": [{"catalog_id": 5, "quantity": 10}], "ref": conc_ref, "operation_id": "op-close-conc-003"})[0])
            threads = [threading.Thread(target=work) for _ in range(8)]
            for t in threads: t.start()
            for t in threads: t.join()
            self.assertTrue(all(s == 200 for s in results), results)
            self.assertEqual(self.stock(), before + 10)

    def test_delivery_committed_before_close_snapshot_rejects_stale_preview(self):
        """R04 urutan 1: kiriman commit saat close menunggu -> snapshot close basi harus ditolak."""
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=50000)
            duty_id = self._last_duty_id()
            self.add_sale(duty_id, "kasir", "Tunai", 48000, 0, "RACE-D1")
            race_ref = self.allocate_ref(auth, "op-close-race-d1")
            before = self.stock()
            holder = connect_validated(self.db)
            holder.execute("BEGIN IMMEDIATE")
            results = {}

            def do_delivery():
                results["delivery"] = self.call(auth, "delivery", {
                    "shift": duty_id, "items": [{"catalog_id": 5, "quantity": 10}], "ref": race_ref, "operation_id": "op-close-race-d1",
                })

            def do_close():
                results["close"] = self.call(auth, "close", {
                    "shift": duty_id, "physical": before, "expenses": 5000,
                    "deposit": 90000, "idempotency_key": "race-delivery-first",
                    "reason": "Selisih kas race", "preview_expected": 93000,
                    "preview_stock": before,
                })

            delivery_worker = threading.Thread(target=do_delivery)
            delivery_worker.start()
            time.sleep(0.75)
            worker = threading.Thread(target=do_close)
            worker.start()
            try:
                time.sleep(0.75)
            finally:
                holder.rollback()
                holder.close()
            delivery_worker.join(timeout=10)
            worker.join(timeout=10)
            self.assertFalse(delivery_worker.is_alive())
            self.assertFalse(worker.is_alive())
            delivery_status, delivery_body, _ = results["delivery"]
            self.assertEqual(delivery_status, 200, delivery_body)
            status, body, _ = results["close"]
            self.assertEqual(status, 409, body)
            self.assertEqual(self.stock(), before + 10)
            with closing(connect_validated(self.db)) as d:
                self.assertIsNone(d.execute("select closed from duty where id=?", (duty_id,)).fetchone()[0])
                self.assertIsNone(d.execute("select sys_close from duty where id=?", (duty_id,)).fetchone()[0])
                self.assertEqual(
                    d.execute("select coalesce(sum(quantity),0) from delivery_item where duty_id=? and ref=?", (duty_id, race_ref)).fetchone()[0],
                    10,
                )

    def test_close_committed_first_rejects_later_delivery(self):
        """R04 urutan 2: close commit lebih dahulu -> kiriman sesudahnya ditolak tanpa gerakan stok."""
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=50000)
            duty_id = self._last_duty_id()
            self.add_sale(duty_id, "kasir", "Tunai", 48000, 0, "RACE-C1")
            race_ref2 = self.allocate_ref(auth, "op-close-race-c1")
            before = self.stock()
            holder = connect_validated(self.db)
            holder.execute("BEGIN IMMEDIATE")
            results = {}

            def do_close():
                results["close"] = self.call(auth, "close", {
                    "shift": duty_id, "physical": before, "expenses": 5000,
                    "deposit": 93000, "idempotency_key": "race-close-first",
                    "preview_expected": 93000, "preview_stock": before,
                })

            def do_delivery():
                results["delivery"] = self.call(auth, "delivery", {
                    "shift": duty_id, "items": [{"catalog_id": 5, "quantity": 10}], "ref": race_ref2, "operation_id": "op-close-race-c1",
                })

            close_worker = threading.Thread(target=do_close)
            close_worker.start()
            time.sleep(0.75)
            delivery_worker = threading.Thread(target=do_delivery)
            delivery_worker.start()
            try:
                time.sleep(0.75)
            finally:
                holder.rollback()
                holder.close()
            close_worker.join(timeout=10)
            delivery_worker.join(timeout=10)
            self.assertFalse(close_worker.is_alive())
            self.assertFalse(delivery_worker.is_alive())
            close_status, close_body, _ = results["close"]
            delivery_status, delivery_body, _ = results["delivery"]
            self.assertEqual(close_status, 200, close_body)
            self.assertEqual(delivery_status, 409, delivery_body)
            self.assertEqual(self.stock(), before)
            with closing(connect_validated(self.db)) as d:
                duty = d.execute("select sys_close, phys_close, closed from duty where id=?", (duty_id,)).fetchone()
                self.assertEqual(duty[0], before)
                self.assertEqual(duty[1], before)
                self.assertIsNotNone(duty[2])
                self.assertIsNone(
                    d.execute("select duty_id from delivery where duty_id=? and ref=?", (duty_id, race_ref2)).fetchone()
                )

    def test_close_requires_confirmed_preview_and_supports_signed_expected(self):
        """R06: snapshot wajib; expected boleh negatif dan preview/close harus sepakat."""
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=0)
            duty_id = self._last_duty_id()
            before = self.stock()
            st, bd, _ = self.call(auth, "close", {
                "shift": duty_id, "physical": before, "expenses": 5000,
                "deposit": 0, "idempotency_key": "preview-required",
            })
            self.assertEqual(st, 400, bd)
            with closing(connect_validated(self.db)) as d:
                self.assertIsNone(d.execute("select closed from duty where id=?", (duty_id,)).fetchone()[0])
            st, bd, _ = self.call(auth, "close", {
                "shift": duty_id, "physical": before, "expenses": 5000,
                "deposit": 0, "idempotency_key": "preview-signed",
                "reason": "Pengeluaran melebihi kas kasir",
                "preview_expected": -5000, "preview_stock": before,
            })
            self.assertEqual(st, 200, bd)
            self.assertEqual(bd["expected"], -5000)
            self.assertEqual(bd["cash_diff"], 5000)

    def test_delivery_status_lookup_and_oversized_shift_validation(self):
        """R03/R06: status kiriman read-only untuk tuple asli; shift raksasa ditolak 400."""
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            self.open_shift(auth, float_cash=0)
            duty_id = self._last_duty_id()
            before = self.stock()
            for bad_shift in (-1, 1.5, True, "1", 2**53):
                st, bd, _ = self.call(auth, "delivery", {
                    "shift": bad_shift, "items": [{"catalog_id": 5, "quantity": 1}], "ref": "BADSHIFT", "operation_id": "op-close-badshift",
                })
                self.assertEqual(st, 400, (bad_shift, bd))
            status_ref = self.allocate_ref(auth, "op-close-status-004")
            st, bd, _ = self.call(auth, "delivery", {
                "action": "status", "shift": duty_id, "qty": 7, "ref": status_ref,
            })
            self.assertEqual(st, 200, bd)
            self.assertEqual(bd["state"], "not_recorded")
            self.assertEqual(self.stock(), before)
            st, bd, _ = self.call(auth, "delivery", {
                "shift": duty_id, "items": [{"catalog_id": 5, "quantity": 7}], "ref": status_ref, "operation_id": "op-close-status-004",
            })
            self.assertEqual(st, 200, bd)
            st, bd, _ = self.call(auth, "delivery", {
                "action": "status", "shift": duty_id, "qty": 7, "ref": status_ref,
            })
            self.assertEqual(st, 200, bd)
            self.assertEqual(bd["state"], "recorded")
            st, bd, _ = self.call(auth, "delivery", {
                "action": "status", "shift": duty_id, "qty": 8, "ref": status_ref,
            })
            self.assertEqual(st, 200, bd)
            self.assertEqual(bd["state"], "conflict")
            self.assertEqual(self.stock(), before + 7)
