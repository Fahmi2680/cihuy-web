"""F3-ENH-01: automatic delivery reference allocation (KRM-DDMMYYYY-NN).

Isolated synthetic backend on port 0 with a controlled Jakarta business
clock. Covers atomic allocation, per-day/per-branch sequencing across
shifts, idempotent operation identity, midnight rollover for unsubmitted
drafts vs consumed references, sequence overflow past 99, concurrency,
operator/shift binding, manual-reference rejection, and preservation of
historical manual/@open references.
"""
from contextlib import closing, contextmanager, ExitStack
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
from unittest.mock import patch
import unittest

from . import server as web
from .database import DEFAULT_TEST_DIR, connect_validated
from . import schema as backend_schema

ORIGIN = "http://localhost:54173"
DAY1 = date(2026, 12, 15)
DAY2 = date(2026, 12, 16)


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
    with closing(http.client.HTTPConnection(*httpd.server_address, timeout=15)) as conn:
        conn.request(method, "/api/" + op, data, headers)
        res = conn.getresponse()
        raw = res.read()
        return res.status, json.loads(raw) if raw else {}, res.getheader("Set-Cookie") or ""


def get_cookie(res_headers, name):
    return next((h for h in res_headers.split(",") if h.startswith(name + "=")), None)


class DeliveryReferenceTests(unittest.TestCase):
    def setUp(self):
        DEFAULT_TEST_DIR.mkdir(parents=True, exist_ok=True)
        d = tempfile.TemporaryDirectory(prefix="delivery-ref-", dir=DEFAULT_TEST_DIR)
        self.addCleanup(d.cleanup)
        self.db = Path(d.name) / "ref.sqlite"
        self._httpd = None
        self._today = DAY1

    def today(self, value):
        self._today = value

    def patch_clock(self, stack):
        stack.enter_context(patch.object(web, "_jakarta_today", lambda: self._today))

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

    def call(self, auth, op, body):
        return http_req(self._httpd, "POST", op, body, cookie=auth["Cookie"], token=auth["X-CSRF-Token"])

    def open_shift(self, auth, slot="Pagi", incoming=0, physical=None, float_cash=0):
        if physical is None:
            physical = self.stock() + incoming
        with closing(connect_validated(self.db)) as d:
            holders = [row[0] for row in d.execute("select id from catalog where branch_id='PLAJU' and is_active=1 and stock_mode='independent' order by id")]
            counts = []
            for cid in holders:
                bal = d.execute("select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity else -quantity end),0) from stock_movement where branch_id='PLAJU' and catalog_id=?", (cid,)).fetchone()[0]
                counts.append({"catalog_id": cid, "physical_quantity": physical if cid == 5 else bal})
        return self.call(auth, "open", {"slot": slot, "incoming": incoming, "physical": physical, "inventory_counts": counts, "float_cash": float_cash})

    def close_shift(self, auth, duty_id):
        stock_now = self.stock()
        return self.call(auth, "close", {
            "shift": duty_id, "physical": stock_now, "expenses": 0, "deposit": 0,
            "preview_expected": 0, "preview_stock": stock_now,
        })

    def last_duty_id(self):
        with closing(connect_validated(self.db)) as d:
            return d.execute("select max(id) from duty").fetchone()[0]

    def stock(self):
        with closing(connect_validated(self.db)) as d:
            return d.execute("select remaining from stock").fetchone()[0]

    def allocate(self, auth, operation_id):
        return self.call(auth, "delivery-reference", {"operation_id": operation_id})

    def deliver(self, auth, duty_id, ref, operation_id, qty=10):
        return self.call(auth, "delivery", {"shift": duty_id, "items": [{"catalog_id": 5, "quantity": qty}], "ref": ref, "operation_id": operation_id})

    def test_first_allocation_sequences_and_idempotent_operation(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            with ExitStack() as stack:
                self.patch_clock(stack)
                auth = self.login(httpd, "kasir")
                self.open_shift(auth)
                duty_id = self.last_duty_id()
                before = self.stock()
                status, body, _ = self.allocate(auth, "op-alpha-0001")
                self.assertEqual(status, 200, body)
                self.assertEqual(body["ref"], "KRM-15122026-01")
                self.assertEqual(body["business_date"], "2026-12-15")
                self.assertEqual(body["seq"], 1)
                # Abandoned allocation alone changes no stock and creates no delivery.
                self.assertEqual(self.stock(), before)
                with closing(connect_validated(self.db)) as d:
                    self.assertEqual(d.execute("select count(*) from delivery").fetchone()[0], 0)
                # Repeated request for same operation returns same reference.
                status, body2, _ = self.allocate(auth, "op-alpha-0001")
                self.assertEqual(status, 200, body2)
                self.assertEqual(body2["ref"], "KRM-15122026-01")
                self.assertTrue(body2.get("reused"))
                # Next operation increments.
                status, body3, _ = self.allocate(auth, "op-beta-0002")
                self.assertEqual(body3["ref"], "KRM-15122026-02")
                # Delivery consumes allocation exactly once.
                status, body4, _ = self.deliver(auth, duty_id, "KRM-15122026-01", "op-alpha-0001", qty=10)
                self.assertEqual(status, 200, body4)
                self.assertEqual(body4["stock"], before + 10)
                # Idempotent replay of exact tuple does not duplicate stock.
                status, body5, _ = self.deliver(auth, duty_id, "KRM-15122026-01", "op-alpha-0001", qty=10)
                self.assertEqual(status, 200, body5)
                self.assertTrue(body5.get("duplicate"))
                self.assertEqual(self.stock(), before + 10)

    def test_sequence_continues_across_shifts_and_restart(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            with ExitStack() as stack:
                self.patch_clock(stack)
                auth = self.login(httpd, "kasir")
                self.open_shift(auth)
                first_duty = self.last_duty_id()
                _, body, _ = self.allocate(auth, "op-shift1-001")
                self.assertEqual(body["ref"], "KRM-15122026-01")
                self.close_shift(auth, first_duty)
                self.open_shift(auth, slot="Sore")
                second_duty = self.last_duty_id()
                self.assertNotEqual(first_duty, second_duty)
                _, body2, _ = self.allocate(auth, "op-shift2-002")
                self.assertEqual(body2["ref"], "KRM-15122026-02", "shift change must not reset daily sequence")
        # Server restart retains allocated numbers.
        with site(self.db) as httpd:
            self._httpd = httpd
            with ExitStack() as stack:
                self.patch_clock(stack)
                auth = self.login(httpd, "kasir")
                _, body3, _ = self.allocate(auth, "op-shift2-002")
                self.assertEqual(body3["ref"], "KRM-15122026-02")
                _, body4, _ = self.allocate(auth, "op-shift2-003")
                self.assertEqual(body4["ref"], "KRM-15122026-03")

    def test_midnight_rollover_unsubmitted_vs_consumed(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            with ExitStack() as stack:
                self.patch_clock(stack)
                auth = self.login(httpd, "kasir")
                self.open_shift(auth)
                duty_id = self.last_duty_id()
                _, consumed_body, _ = self.allocate(auth, "op-consumed-01")
                self.assertEqual(consumed_body["ref"], "KRM-15122026-01")
                status, _, _ = self.deliver(auth, duty_id, "KRM-15122026-01", "op-consumed-01", qty=5)
                self.assertEqual(status, 200)
                _, draft_body, _ = self.allocate(auth, "op-draft-0002")
                self.assertEqual(draft_body["ref"], "KRM-15122026-02")
                before = self.stock()
                # Next business day: consumed keeps original; unsubmitted draft refreshes.
                self.today(DAY2)
                _, consumed_again, _ = self.allocate(auth, "op-consumed-01")
                self.assertEqual(consumed_again["ref"], "KRM-15122026-01")
                self.assertTrue(consumed_again.get("consumed"))
                _, refreshed, _ = self.allocate(auth, "op-draft-0002")
                self.assertEqual(refreshed["ref"], "KRM-16122026-01")
                self.assertTrue(refreshed.get("refreshed"))
                # Old abandoned ref cannot be used; refreshed ref can.
                status, body_old, _ = self.deliver(auth, duty_id, "KRM-15122026-02", "op-draft-0002", qty=7)
                self.assertEqual(status, 409, body_old)
                self.assertEqual(self.stock(), before)
                status, body_new, _ = self.deliver(auth, duty_id, "KRM-16122026-01", "op-draft-0002", qty=7)
                self.assertEqual(status, 200, body_new)
                self.assertEqual(self.stock(), before + 7)

    def test_sequence_99_advances_to_100(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            with ExitStack() as stack:
                self.patch_clock(stack)
                with closing(connect_validated(self.db)) as d, d:
                    d.execute(
                        "INSERT INTO delivery_reference_counter(branch_id, business_date, next_seq) VALUES('PLAJU', '2026-12-15', 98)"
                    )
                auth = self.login(httpd, "kasir")
                self.open_shift(auth)
                _, body, _ = self.allocate(auth, "op-seq99-001")
                self.assertEqual(body["ref"], "KRM-15122026-99")
                _, body2, _ = self.allocate(auth, "op-seq100-01")
                self.assertEqual(body2["ref"], "KRM-15122026-100")
                self.assertEqual(body2["seq"], 100)

    def test_concurrent_allocations_are_unique(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            with ExitStack() as stack:
                self.patch_clock(stack)
                auth = self.login(httpd, "kasir")
                self.open_shift(auth)

                def alloc(i):
                    return self.allocate(auth, f"op-conc-{i:04d}")[1]["ref"]

                with ThreadPoolExecutor(max_workers=8) as pool:
                    refs = list(pool.map(alloc, range(12)))
                self.assertEqual(len(set(refs)), 12)
                self.assertEqual(sorted(int(r.rsplit("-", 1)[1]) for r in refs), list(range(1, 13)))

    def test_manual_reference_and_foreign_allocation_rejected(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            with ExitStack() as stack:
                self.patch_clock(stack)
                auth = self.login(httpd, "kasir")
                self.open_shift(auth)
                duty_id = self.last_duty_id()
                before = self.stock()
                # Unrestricted manual reference path is closed.
                status, body, _ = self.deliver(auth, duty_id, "SUPPLIES-1", "op-manual-001", qty=10)
                self.assertEqual(status, 409, body)
                self.assertEqual(self.stock(), before)
                # Missing operation_id is a validation error.
                status, body, _ = self.call(auth, "delivery", {"shift": duty_id, "items": [{"catalog_id": 5, "quantity": 10}], "ref": "KRM-15122026-01"})
                self.assertEqual(status, 400, body)
                _, alloc, _ = self.allocate(auth, "op-owned-0001")
                self.assertEqual(alloc["ref"], "KRM-15122026-01")
                # Wrong operation_id for a real allocated reference is rejected.
                status, _, _ = self.deliver(auth, duty_id, "KRM-15122026-01", "op-other-0002", qty=10)
                self.assertEqual(status, 409)
                self.close_shift(auth, duty_id)
                # Another operator/shift cannot reuse the same operation allocation.
                owner_auth = self.login(httpd, "owner")
                self.open_shift(owner_auth)
                owner_duty = self.last_duty_id()
                status, body, _ = self.allocate(owner_auth, "op-owned-0001")
                self.assertEqual(status, 409, body)
                status, body, _ = self.deliver(owner_auth, owner_duty, "KRM-15122026-01", "op-owned-0001", qty=10)
                self.assertEqual(status, 409, body)
                self.assertEqual(self.stock(), before)

    def test_allocation_requires_active_shift(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            with ExitStack() as stack:
                self.patch_clock(stack)
                auth = self.login(httpd, "kasir")
                status, body, _ = self.allocate(auth, "op-noshift-01")
                self.assertEqual(status, 409, body)

    def test_open_internal_reference_preserved_and_not_counted(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            with ExitStack() as stack:
                self.patch_clock(stack)
                auth = self.login(httpd, "kasir")
                self.open_shift(auth, incoming=10)
                with closing(connect_validated(self.db)) as d:
                    refs = [r[0] for r in d.execute("select ref from delivery").fetchall()]
                self.assertTrue(any(str(r).startswith("@open") for r in refs), refs)
                _, body, _ = self.allocate(auth, "op-after-open01")
                self.assertEqual(body["ref"], "KRM-15122026-01", "@open must not consume KRM sequence")


if __name__ == "__main__":
    unittest.main()
