"""F3-EXT activation slice tests (EXT-02b): atomic migration, backfill,
validator, KRM multi-item, four-outcome status, picker, catalog guard.

All databases are isolated synthetic fixtures under .local/test/.
Operational/development/UAT databases are never touched.
"""
from contextlib import closing, contextmanager
import hashlib
import http.client
import json
import os
import sqlite3
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from backend import schema
from backend import server as web
from backend.database import DEFAULT_TEST_DIR, connect_validated
from backend.auth import reset_rate_limiter

ORIGIN = "http://localhost:54173"


@contextmanager
def _mode():
    with patch.dict(os.environ):
        os.environ["CIHUY_DEV_MODE"] = "true"
        os.environ["CIHUY_TEST_MODE"] = "true"
        os.environ["CIHUY_ALLOWED_ORIGINS"] = ORIGIN
        yield


@contextmanager
def _site(db):
    with _mode():
        import importlib
        importlib.reload(web)
        httpd = web.server(0, db)
        # Handler threads may still hold SQLite/WAL handles after the request
        # returns. Keep them non-daemon so server_close() joins them before
        # TemporaryDirectory cleanup on Windows (otherwise unlink fails with
        # PermissionError and the fixture leaks).
        httpd.daemon_threads = False
        httpd.block_on_close = True
        t = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02})
        t.start()
        try:
            yield httpd
        finally:
            httpd.shutdown()
            t.join()
            # shutdown() only stops serve_forever(); close the listening socket
            # and any inherited handler sockets before the temp DB is removed.
            httpd.server_close()
    # Reload after the test-mode context exits so F6 helpers do not leave a
    # stale allowed-origin/test-mode global for other modules in the same process.
    import importlib
    importlib.reload(web)


def _http_req(httpd, method, op, body=None, *, cookie=None, token=None):
    headers = {"Origin": ORIGIN, "Content-Type": "application/json"}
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


def _get_cookie(res_headers, name):
    return next((h for h in res_headers.split(",") if h.startswith(name + "=")), None)


class _ExtBase(unittest.TestCase):
    def setUp(self):
        fixtures = DEFAULT_TEST_DIR / "fixtures"
        fixtures.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix="f3ext-act-", dir=fixtures)
        self.addCleanup(self.tmp.cleanup)
        self.enterContext(patch.object(schema, "_copy_schema_assets"))
        self.db = Path(self.tmp.name) / "ext.sqlite"
        self._httpd = None
        reset_rate_limiter()

    def _dump(self):
        with closing(connect_validated(self.db)) as d:
            return "\n".join(sorted(d.iterdump()))

    def _hash(self):
        return hashlib.sha256(self.db.read_bytes()).hexdigest()

    def _q(self, sql, args=()):
        with closing(connect_validated(self.db)) as d:
            return d.execute(sql, args).fetchall()

    def _init_pre_ext(self):
        """Initialize a genuine pre-EXT v5 database (activation excluded)."""
        with patch.object(schema, "_apply_f3_ext", lambda d: None):
            with _mode():
                schema.initialize_database(self.db)

    # HTTP helpers (pattern test_delivery_reference) -------------------------
    def _login(self, httpd, user="kasir", password=None):
        status, pre_body, preauth = _http_req(httpd, "GET", "csrf-token")
        self.assertEqual(status, 200)
        preauth_cookie = _get_cookie(preauth, "csrf_preauth").split(";")[0]
        status, _, session_cookie = _http_req(
            httpd, "POST", "login",
            {"user": user, "password": password or schema._fixture_password(self.db, user)},
            cookie=preauth_cookie, token=pre_body["csrf_token"],
        )
        self.assertEqual(status, 200)
        cookie = _get_cookie(session_cookie, "session_token").split(";")[0]
        status, body, _ = _http_req(httpd, "GET", "csrf-token", cookie=cookie)
        self.assertEqual(status, 200)
        return {"Cookie": cookie, "X-CSRF-Token": body["csrf_token"]}

    def _call(self, auth, op, body):
        return _http_req(self._httpd, "POST", op, body, cookie=auth["Cookie"], token=auth["X-CSRF-Token"])

    def _stock(self):
        return self._q("select remaining from stock")[0][0]

    def _open_shift(self, auth, incoming=0, physical=None, inventory_counts=None):
        if physical is None:
            physical = self._stock() + incoming
        if inventory_counts is None:
            with closing(connect_validated(self.db)) as d:
                holders = [r[0] for r in d.execute("select id from catalog where branch_id='PLAJU' and is_active=1 and stock_mode='independent' order by id")]
                inventory_counts = []
                for cid in holders:
                    bal = d.execute("select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity else -quantity end),0) from stock_movement where branch_id='PLAJU' and catalog_id=?", (cid,)).fetchone()[0]
                    inventory_counts.append({"catalog_id": cid, "physical_quantity": physical if cid == 5 else bal})
        status, body, _ = self._call(auth, "open", {"slot": "Pagi", "incoming": incoming, "physical": physical, "inventory_counts": inventory_counts, "float_cash": 0})
        self.assertEqual(status, 200, body)
        return self._q("select max(id) from duty")[0][0]

    def _allocate(self, auth, operation_id):
        status, body, _ = self._call(auth, "delivery-reference", {"operation_id": operation_id})
        self.assertEqual(status, 200, body)
        return body["ref"]


class ExtMigrationTests(_ExtBase):
    def test_fresh_db_activates_ext_idempotent(self):
        with _mode():
            schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d:
            self.assertEqual(d.execute("pragma user_version").fetchone()[0], 5)
            self.assertEqual([tuple(r) for r in d.execute("select revision from f3_ext_marker")], [(1,)])
            modes = {r[0]: (r[1], r[2]) for r in d.execute("select id,stock_mode,is_internal from catalog")}
            self.assertEqual(modes[5], ("independent", 1))
            for cid in (0, 1, 2, 3, 4):
                if cid in modes:
                    self.assertEqual(modes[cid], ("shared_pool", 0))
            for cid, (mode, internal) in modes.items():
                if cid > 5:
                    self.assertEqual((mode, internal), ("untracked", 0))
            cols = {r[1] for r in d.execute("pragma table_info(delivery)")}
            self.assertEqual(cols, {"duty_id", "ref", "receiver", "source", "received_at", "operation_id", "payload_fingerprint", "note"})
            self.assertEqual(d.execute("pragma foreign_key_check").fetchall(), [])
            self.assertEqual(d.execute("pragma integrity_check").fetchone()[0], "ok")
        before = self._dump()
        with _mode():
            schema.initialize_database(self.db)  # startup kedua idempotent
        self.assertEqual(self._dump(), before)

    def _populate_pre_ext_history(self):
        """Legacy delivery/duty/discrepancy fixtures on a pre-EXT v5 DB."""
        with closing(connect_validated(self.db)) as d, d:
            # Duty 1 (kasir), snapshot pembuka 100/100; dua @open ambigu + satu KRM unik.
            d.execute("insert into duty(user,slot,sys_open,phys_open,float_cash) values('kasir','Pagi',100,90,0)")
            duty1 = d.execute("select max(id) from duty").fetchone()[0]
            d.execute("insert into delivery(duty_id,receiver,ref,qty) values(?,?,?,?)", (duty1, "kasir", "@open", 10))
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',5,'masuk',10,'kasir','@open','Stok masuk saat buka shift')"
            )
            d.execute("insert into delivery(duty_id,receiver,ref,qty) values(?,?,?,?)", (duty1, "kasir", "KRM-UNIK-1", 40))
            mov = d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',5,'masuk',40,'kasir','KRM-UNIK-1','Stok masuk kiriman')"
            )
            unique_mov = mov.lastrowid
            # Allocation consumed yang cocok persis untuk KRM-UNIK-1.
            d.execute(
                "insert into delivery_reference_allocation(operation_id,branch_id,business_date,seq,reference,operator,shift_id,consumed_at) "
                "values('op-fixture-unik','PLAJU','2026-12-15',1,'KRM-UNIK-1','kasir',?,'2026-12-15T08:00:00')",
                (duty1,),
            )
            d.execute("update duty set closed='2026-12-15T16:00:00',sys_close=150,phys_close=140 where id=?", (duty1,))
            # Duty 2: @open identik (tuple sama dengan duty1) -> ambigu mutual.
            d.execute("insert into duty(user,slot,sys_open,phys_open,float_cash) values('kasir','Sore',80,75,0)")
            duty2 = d.execute("select max(id) from duty").fetchone()[0]
            d.execute("insert into delivery(duty_id,receiver,ref,qty) values(?,?,?,?)", (duty2, "kasir", "@open", 10))
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',5,'masuk',10,'kasir','@open','Stok masuk saat buka shift')"
            )
            # Dua pending terverifikasi terhadap snapshot duty 1 & 2.
            d.execute(
                "insert into stock_discrepancy(duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,reporter,reported_at,check_status,idempotency_key) "
                "values(?,100,90,-10,'selisih','kasir','2026-01-01T00:00:00+07:00','pending','disc-a')"
            , (duty1,))
            d.execute(
                "insert into stock_discrepancy(duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,reporter,reported_at,check_status,idempotency_key) "
                "values(?,80,75,-5,'selisih','kasir','2026-01-02T00:00:00+07:00','pending','disc-b')"
            , (duty2,))
        return duty1, duty2, unique_mov

    def test_pre_ext_v5_migrates_with_backfill_and_dedupe(self):
        self._init_pre_ext()
        duty1, duty2, unique_mov = self._populate_pre_ext_history()
        with closing(connect_validated(self.db)) as d:
            schema.upgrade(d, schema.ASSETS_DIR)
        with closing(connect_validated(self.db)) as d:
            self.assertEqual([tuple(r) for r in d.execute("select revision from f3_ext_marker")], [(1,)])
            headers = d.execute("select duty_id,ref,operation_id,payload_fingerprint from delivery order by duty_id,ref").fetchall()
            self.assertEqual(len(headers), 3)
            by_key = {(r[0], r[1]): (r[2], r[3]) for r in headers}
            self.assertEqual(by_key[(duty1, "KRM-UNIK-1")], ("op-fixture-unik", None))
            self.assertEqual(by_key[(duty1, "@open")], (None, None))
            self.assertEqual(by_key[(duty2, "@open")], (None, None))
            details = d.execute(
                "select duty_id,ref,catalog_id,quantity,stock_movement_id from delivery_item order by duty_id,ref"
            ).fetchall()
            self.assertEqual(len(details), 3)
            dmap = {(r[0], r[1]): (r[2], r[3], r[4]) for r in details}
            self.assertEqual(dmap[(duty1, "KRM-UNIK-1")], (5, 40, unique_mov))
            self.assertEqual(dmap[(duty1, "@open")], (5, 10, None))  # ambigu -> NULL
            self.assertEqual(dmap[(duty2, "@open")], (5, 10, None))  # ambigu -> NULL
            counts = d.execute("select duty_id,stage,system_quantity,physical_quantity from duty_inventory_count order by duty_id,stage").fetchall()
            self.assertIn((duty1, "open", 100, 90), [tuple(r) for r in counts])
            self.assertIn((duty1, "close", 150, 140), [tuple(r) for r in counts])
            self.assertIn((duty2, "open", 80, 75), [tuple(r) for r in counts])
            self.assertNotIn((duty2, "close", 80, 80), [tuple(r) for r in counts])
            discs = d.execute(
                "select idempotency_key,check_status,anchor_physical,anchor_book_stock,case_version,superseded_by_id,catalog_id "
                "from stock_discrepancy order by reported_at"
            ).fetchall()
            self.assertEqual(len(discs), 2)
            loser, winner = [tuple(r) for r in discs]
            self.assertEqual(loser[0], "disc-a")
            self.assertEqual(loser[1], "superseded")
            self.assertEqual(winner[0], "disc-b")
            self.assertEqual(winner[1], "pending")
            self.assertEqual(winner[2:5], (75, 80, 2))
            winner_id = d.execute("select id from stock_discrepancy where idempotency_key='disc-b'").fetchone()[0]
            self.assertEqual(loser[5], winner_id)
            self.assertEqual(winner[6], 5)
            idx = d.execute("select sql from sqlite_master where type='index' and name='one_active_discrepancy_per_catalog'").fetchone()
            self.assertIsNotNone(idx)

    def test_rollback_on_unverifiable_pending_preserves_db(self):
        self._init_pre_ext()
        duty1, _, _ = self._populate_pre_ext_history()
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into stock_discrepancy(duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reporter,reported_at,check_status,idempotency_key) "
                "values(?,999,1,-998,'kasir','2026-01-03T00:00:00+07:00','pending','disc-bad')",
                (duty1,),
            )
        before_dump = self._dump()
        before_hash = self._hash()
        with closing(connect_validated(self.db)) as d:
            with self.assertRaises(schema.MigrationError):
                schema.upgrade(d, schema.ASSETS_DIR)
        self.assertEqual(self._dump(), before_dump)
        self.assertEqual(self._hash(), before_hash)
        objs = {r[0] for r in self._q("select name from sqlite_master where type='table'")}
        self.assertNotIn("f3_ext_marker", objs)
        self.assertNotIn("delivery_item", objs)

    def test_rollback_on_tied_latest_pending(self):
        self._init_pre_ext()
        duty1, duty2, _ = self._populate_pre_ext_history()
        with closing(connect_validated(self.db)) as d, d:
            d.execute("update stock_discrepancy set reported_at='2026-01-02T00:00:00+07:00' where idempotency_key='disc-a'")
        before_dump = self._dump()
        with closing(connect_validated(self.db)) as d:
            with self.assertRaises(schema.MigrationError):
                schema.upgrade(d, schema.ASSETS_DIR)
        self.assertEqual(self._dump(), before_dump)

    def test_validator_rejects_active_null_stock_mode(self):
        with _mode():
            schema.initialize_database(self.db)
        with closing(connect_validated(self.db)) as d, d:
            d.execute("update catalog set stock_mode=null where id=5")
        with closing(connect_validated(self.db)) as d:
            with self.assertRaises(schema.MigrationError):
                schema.upgrade(d, schema.ASSETS_DIR)

    def test_marker_without_ext_schema_fails_closed(self):
        self._init_pre_ext()
        with closing(connect_validated(self.db)) as d, d:
            d.execute("create table f3_ext_marker(revision integer primary key check(revision=1))")
            d.execute("insert into f3_ext_marker values(1)")
        before_dump = self._dump()
        with closing(connect_validated(self.db)) as d:
            with self.assertRaises(schema.MigrationError):
                schema.upgrade(d, schema.ASSETS_DIR)
        self.assertEqual(self._dump(), before_dump)

    def test_fingerprint_golden_vector(self):
        digest = web._delivery_fingerprint(
            "PLAJU", 17, "kasir1", "KRM-15122026-01", None, "uji coba",
            [{"catalog_id": 5, "quantity": 100}, {"catalog_id": 8, "quantity": 10}],
        )
        self.assertEqual(digest, "865f42de0798fb967aed336305e963f6e715683b70cdde368b160ef05a1bc41b")
        reordered = web._delivery_fingerprint(
            "PLAJU", 17, "kasir1", "KRM-15122026-01", "", "uji coba",
            [{"catalog_id": 8, "quantity": 10}, {"catalog_id": 5, "quantity": 100}],
        )
        self.assertEqual(reordered, digest)


class ExtHttpTests(_ExtBase):
    def _add_independent_product(self, owner, name="Bahan Uji", mode="independent"):
        status, body, _ = self._call(owner, "catalog", {
            "action": "add", "name": name, "price": 1000, "type": "eceran",
            "unit": "pcs", "stock_mode": mode, "category_id": 1,
        })
        self.assertEqual(status, 200, body)
        return body["id"]

    def test_open_links_header_detail_and_count(self):
        with _mode():
            schema.initialize_database(self.db)
        with _site(self.db) as httpd:
            self._httpd = httpd
            auth = self._login(httpd, "kasir")
            duty_id = self._open_shift(auth, incoming=25)
            row = self._q("select operation_id,payload_fingerprint from delivery where duty_id=? and ref='@open'", (duty_id,))[0]
            self.assertEqual(tuple(row), (None, None))
            detail = self._q("select catalog_id,quantity,stock_movement_id from delivery_item where duty_id=? and ref='@open'", (duty_id,))[0]
            self.assertEqual(detail[0], 5)
            self.assertEqual(detail[1], 25)
            self.assertIsNotNone(detail[2])
            cnt = self._q("select stage,system_quantity,physical_quantity from duty_inventory_count where duty_id=?", (duty_id,))
            self.assertEqual([tuple(r) for r in cnt], [("open", self._q("select sys_open from duty where id=?", (duty_id,))[0][0], self._q("select phys_open from duty where id=?", (duty_id,))[0][0])])

    def test_krm_multi_item_duplicate_and_conflict(self):
        with _mode():
            schema.initialize_database(self.db)
        with _site(self.db) as httpd:
            self._httpd = httpd
            auth = self._login(httpd, "kasir")
            owner = self._login(httpd, "owner")
            new_id = self._add_independent_product(owner)
            duty_id = self._open_shift(auth)
            ref = self._allocate(auth, "op-ext-multi-001")
            before5 = self._q("select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity else -quantity end),0) from stock_movement where catalog_id=5")[0][0]
            payload = {"shift": duty_id, "ref": ref, "operation_id": "op-ext-multi-001", "source": "Kiriman owner", "note": "uji",
                       "items": [{"catalog_id": new_id, "quantity": 24}, {"catalog_id": 5, "quantity": 100}]}
            status, body, _ = self._call(auth, "delivery", payload)
            self.assertEqual(status, 200, body)
            self.assertEqual(body["duplicate"], False)
            self.assertEqual(body["stock"], before5 + 100)
            self.assertEqual(sorted((i["catalog_id"], i["quantity"]) for i in body["items"]), [(5, 100), (new_id, 24)])
            mcount = self._q("select count(*) from stock_movement where reference_id=?", (ref,))[0][0]
            self.assertEqual(mcount, 2)
            # Retry identik (urutan item dibalik) -> duplicate, tanpa movement baru.
            retry = dict(payload, items=list(reversed(payload["items"])))
            status, body, _ = self._call(auth, "delivery", retry)
            self.assertEqual(status, 200, body)
            self.assertTrue(body["duplicate"])
            self.assertEqual(self._q("select count(*) from stock_movement where reference_id=?", (ref,))[0][0], 2)
            # Operation sama, payload beda -> 409.
            changed = dict(payload, items=[{"catalog_id": 5, "quantity": 101}])
            status, body, _ = self._call(auth, "delivery", changed)
            self.assertEqual(status, 409, body)
            self.assertEqual(self._q("select count(*) from stock_movement where reference_id=?", (ref,))[0][0], 2)

    def test_krm_rejections_do_not_consume_allocation(self):
        with _mode():
            schema.initialize_database(self.db)
        with _site(self.db) as httpd:
            self._httpd = httpd
            auth = self._login(httpd, "kasir")
            owner = self._login(httpd, "owner")
            untracked_id = self._add_independent_product(owner, name="Minuman Uji", mode="untracked")
            duty_id = self._open_shift(auth)
            ref = self._allocate(auth, "op-ext-reject-01")
            base = {"shift": duty_id, "ref": ref, "operation_id": "op-ext-reject-01"}
            cases = [
                dict(base, qty=10),  # alias qty ditolak
                dict(base, items=[{"catalog_id": 5, "quantity": 10}, {"catalog_id": 5, "quantity": 5}]),  # duplikat
                dict(base, items=[{"catalog_id": 1, "quantity": 10}]),  # shared_pool (dimsum id<=4 bila ada)
                dict(base, items=[{"catalog_id": untracked_id, "quantity": 10}]),  # untracked
                dict(base, items=[{"catalog_id": 999999, "quantity": 10}]),  # tidak ada
                dict(base, items=[{"catalog_id": 5, "quantity": True}]),  # bool bukan int
            ]
            for payload in cases:
                status, body, _ = self._call(auth, "delivery", payload)
                self.assertEqual(status, 400, (payload, body))
                consumed = self._q("select consumed_at from delivery_reference_allocation where operation_id='op-ext-reject-01'")[0][0]
                self.assertIsNone(consumed)
            # Setelah semua penolakan, penerimaan valid tetap berhasil.
            status, body, _ = self._call(auth, "delivery", dict(base, items=[{"catalog_id": 5, "quantity": 10}]))
            self.assertEqual(status, 200, body)

    def test_status_four_outcomes(self):
        with _mode():
            schema.initialize_database(self.db)
        with _site(self.db) as httpd:
            self._httpd = httpd
            auth = self._login(httpd, "kasir")
            duty_id = self._open_shift(auth)
            ref = self._allocate(auth, "op-ext-status-01")
            # not_recorded: alokasi ada, belum ada penerimaan.
            status, body, _ = self._call(auth, "delivery", {"action": "status", "shift": duty_id, "ref": ref, "operation_id": "op-ext-status-01"})
            self.assertEqual(status, 200, body)
            self.assertEqual((body["state"], body["fingerprint"], body["items"]), ("not_recorded", None, []))
            # Terima, lalu recorded dengan fingerprint tersimpan.
            status, body, _ = self._call(auth, "delivery", {"shift": duty_id, "ref": ref, "operation_id": "op-ext-status-01", "items": [{"catalog_id": 5, "quantity": 10}]})
            self.assertEqual(status, 200, body)
            status, body, _ = self._call(auth, "delivery", {"action": "status", "shift": duty_id, "ref": ref, "operation_id": "op-ext-status-01"})
            self.assertEqual(status, 200, body)
            self.assertEqual(body["state"], "recorded")
            self.assertEqual(body["items"], [{"catalog_id": 5, "quantity": 10}])
            self.assertIsInstance(body["fingerprint"], str)
            # conflict: operation lain yang teralokasi menanyakan ref yang sama.
            other_ref = self._allocate(auth, "op-ext-status-02")
            self.assertNotEqual(other_ref, ref)
            status, body, _ = self._call(auth, "delivery", {"action": "status", "shift": duty_id, "ref": ref, "operation_id": "op-ext-status-02"})
            self.assertEqual(status, 409, body)
            self.assertEqual(body, {"ok": False, "action": "status", "state": "conflict", "ref": ref})
            # unverifiable: header kehilangan operation_id (linkage inkonsisten sintetis).
            with closing(connect_validated(self.db)) as d, d:
                d.execute("update delivery set operation_id=null where duty_id=? and ref=?", (duty_id, ref))
            status, body, _ = self._call(auth, "delivery", {"action": "status", "shift": duty_id, "ref": ref, "operation_id": "op-ext-status-01"})
            self.assertEqual(status, 200, body)
            self.assertEqual((body["state"], body["fingerprint"], body["items"]), ("unverifiable", None, []))

    def test_picker_delivery_items_filter_and_list_unchanged(self):
        with _mode():
            schema.initialize_database(self.db)
        with _site(self.db) as httpd:
            self._httpd = httpd
            auth = self._login(httpd, "kasir")
            owner = self._login(httpd, "owner")
            indep_id = self._add_independent_product(owner, name="Bahan Picker")
            untracked_id = self._add_independent_product(owner, name="Minuman Picker", mode="untracked")
            for who in (auth, owner):
                status, body, _ = self._call(who, "catalog", {"action": "delivery-items"})
                self.assertEqual(status, 200, body)
                ids = [r["id"] for r in body["catalog"]]
                self.assertIn(5, ids)
                self.assertIn(indep_id, ids)
                self.assertNotIn(untracked_id, ids)
                self.assertTrue(all(r["stock_mode"] == "independent" for r in body["catalog"]))
                self.assertEqual(ids, sorted(ids))
                item5 = next(r for r in body["catalog"] if r["id"] == 5)
                self.assertEqual(item5["is_internal"], 1)
            # List POS biasa kasir tetap tidak memuat id 5 (price 0).
            status, body, _ = self._call(auth, "catalog", {"action": "list"})
            self.assertEqual(status, 200, body)
            self.assertNotIn(5, [r["id"] for r in body["catalog"]])

    def test_catalog_activation_guard_http(self):
        with _mode():
            schema.initialize_database(self.db)
        with _site(self.db) as httpd:
            self._httpd = httpd
            owner = self._login(httpd, "owner")
            # Create eceran aktif tanpa stock_mode -> 400.
            status, body, _ = self._call(owner, "catalog", {"action": "add", "name": "Tanpa Mode", "price": 1000, "type": "eceran", "unit": "pcs", "category_id": 1})
            self.assertEqual(status, 400, body)
            # Create draft paket tanpa stock_mode -> berhasil, NULL.
            status, body, _ = self._call(owner, "catalog", {"action": "add", "name": "Paket Guard", "price": 24000, "type": "paket", "unit": "pcs", "category_id": 1})
            self.assertEqual(status, 200, body)
            pkg = body["id"]
            # Aktivasi tanpa mode valid -> 400.
            status, body, _ = self._call(owner, "catalog", {"action": "update", "id": pkg, "name": "Paket Guard", "price": 24000, "is_active": 1})
            self.assertEqual(status, 400, body)
            # Dengan mode valid tetapi tanpa komposisi kanonik -> tetap 400 (komposisi).
            status, body, _ = self._call(owner, "catalog", {"action": "update", "id": pkg, "name": "Paket Guard", "price": 24000, "is_active": 1, "stock_mode": "shared_pool"})
            self.assertEqual(status, 400, body)
            # Mode ilegal pada draft -> 400.
            status, body, _ = self._call(owner, "catalog", {"action": "update", "id": pkg, "name": "Paket Guard", "price": 24000, "is_active": 0, "stock_mode": "ilegal"})
            self.assertEqual(status, 400, body)


    def test_catalog_category_required_http(self):
        with _mode():
            schema.initialize_database(self.db)
        with _site(self.db) as httpd:
            self._httpd = httpd
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            # Tanpa category_id -> 400 dan tidak ada baris tercipta.
            status, body, _ = self._call(owner, "catalog", {"action": "add", "name": "Tanpa Kategori", "price": 1000, "type": "paket", "unit": "pcs"})
            self.assertEqual(status, 400, body)
            self.assertEqual(self._q("select count(*) from catalog where name='Tanpa Kategori'")[0][0], 0)
            # Kategori tidak ditemukan -> 400, tanpa baris.
            status, body, _ = self._call(owner, "catalog", {"action": "add", "name": "Kategori Hantu", "price": 1000, "type": "paket", "unit": "pcs", "category_id": 999999})
            self.assertEqual(status, 400, body)
            self.assertEqual(self._q("select count(*) from catalog where name='Kategori Hantu'")[0][0], 0)
            # Kategori nonaktif -> 400, tanpa baris.
            with closing(connect_validated(self.db)) as d, d:
                inactive_id = d.execute("insert into product_category(name,is_active) values('Nonaktif Uji',0)").lastrowid
            status, body, _ = self._call(owner, "catalog", {"action": "add", "name": "Kategori Mati", "price": 1000, "type": "paket", "unit": "pcs", "category_id": inactive_id})
            self.assertEqual(status, 400, body)
            self.assertEqual(self._q("select count(*) from catalog where name='Kategori Mati'")[0][0], 0)
            # Draft valid + stock_mode NULL tetap didukung.
            status, body, _ = self._call(owner, "catalog", {"action": "add", "name": "Draft Berkategori", "price": 24000, "type": "paket", "unit": "pcs", "category_id": 1})
            self.assertEqual(status, 200, body)
            row = self._q("select is_active,stock_mode,category_id from catalog where id=?", (body["id"],))[0]
            self.assertEqual(tuple(row), (0, None, 1))
            # Aktif valid + kategori valid -> berhasil.
            status, body, _ = self._call(owner, "catalog", {"action": "add", "name": "Aktif Berkategori", "price": 5000, "type": "eceran", "unit": "gelas", "stock_mode": "untracked", "category_id": 2})
            self.assertEqual(status, 200, body)
            # Update dengan category_id eksplisit tidak valid/null -> 400.
            draft_id = self._q("select id from catalog where name='Draft Berkategori'")[0][0]
            for bad_cat in (999999, None):
                status, body, _ = self._call(owner, "catalog", {"action": "update", "id": draft_id, "name": "Draft Berkategori", "price": 24000, "is_active": 0, "category_id": bad_cat})
                self.assertEqual(status, 400, (bad_cat, body))
            # Endpoint master kategori: list semua peran; add owner-only.
            status, body, _ = self._call(kasir, "product-category", {"action": "list"})
            self.assertEqual(status, 200, body)
            self.assertTrue(any(c["name"] == "Dimsum" and c["is_active"] == 1 for c in body["categories"]))
            status, body, _ = self._call(kasir, "product-category", {"action": "add", "name": "Kategori Kasir"})
            self.assertEqual(status, 403, body)
            status, body, _ = self._call(owner, "product-category", {"action": "add", "name": "Kategori Uji"})
            self.assertEqual(status, 200, body)
            status, body, _ = self._call(owner, "product-category", {"action": "add", "name": "dimsum"})
            self.assertEqual(status, 400, body)

    def test_open_requires_physical_per_holder_and_rolls_back(self):
        with _mode():
            schema.initialize_database(self.db)
        with _site(self.db) as httpd:
            self._httpd = httpd
            auth = self._login(httpd, "kasir")
            owner = self._login(httpd, "owner")
            new_id = self._add_independent_product(owner, name="Holder Kedua", mode="independent")
            untracked_id = self._add_independent_product(owner, name="Bukan Holder", mode="untracked")
            stock5 = self._stock()
            base = {"slot": "Pagi", "incoming": 0, "float_cash": 0}
            bad_counts = [
                None,  # tanpa inventory_counts
                [],  # kosong
                [{"catalog_id": 5, "physical_quantity": stock5}],  # holder kedua hilang
                [{"catalog_id": 5, "physical_quantity": stock5}, {"catalog_id": new_id, "physical_quantity": 0}, {"catalog_id": untracked_id, "physical_quantity": 0}],  # holder tak eligible
                [{"catalog_id": 5, "physical_quantity": stock5}, {"catalog_id": 5, "physical_quantity": stock5}, {"catalog_id": new_id, "physical_quantity": 0}],  # duplikat
                [{"catalog_id": 5, "physical_quantity": -1}, {"catalog_id": new_id, "physical_quantity": 0}],  # negatif
                [{"catalog_id": 5, "physical_quantity": 1.5}, {"catalog_id": new_id, "physical_quantity": 0}],  # desimal
                [{"catalog_id": 5, "physical_quantity": True}, {"catalog_id": new_id, "physical_quantity": 0}],  # bool
                [{"catalog_id": 999999, "physical_quantity": 0}, {"catalog_id": 5, "physical_quantity": stock5}, {"catalog_id": new_id, "physical_quantity": 0}],  # tak dikenal
            ]
            for counts in bad_counts:
                payload = dict(base)
                if counts is not None:
                    payload["inventory_counts"] = counts
                status, body, _ = self._call(auth, "open", payload)
                self.assertEqual(status, 400, (counts, body))
                self.assertEqual(self._q("select count(*) from duty")[0][0], 0)
            # Rollback: kegagalan di tengah audit membatalkan seluruh pembukaan.
            valid = dict(base, inventory_counts=[{"catalog_id": 5, "physical_quantity": stock5}, {"catalog_id": new_id, "physical_quantity": 3}])
            with closing(connect_validated(self.db)) as d, d:
                d.execute(
                    f"CREATE TRIGGER fail_open_count BEFORE INSERT ON duty_inventory_count "
                    f"WHEN NEW.catalog_id={int(new_id)} BEGIN SELECT RAISE(ABORT,'injected failure'); END"
                )
            try:
                status, body, _ = self._call(auth, "open", valid)
                self.assertNotEqual(status, 200, body)
            finally:
                with closing(connect_validated(self.db)) as d, d:
                    d.execute("DROP TRIGGER IF EXISTS fail_open_count")
            self.assertEqual(self._q("select count(*) from duty")[0][0], 0)
            self.assertEqual(self._q("select count(*) from duty_inventory_count")[0][0], 0)
            self.assertEqual(self._q("select count(*) from delivery where ref='@open'")[0][0], 0)
            # Valid: dua observasi holder; selisih holder baru menjadi kasus pending.
            status, body, _ = self._call(auth, "open", valid)
            self.assertEqual(status, 200, body)
            duty_id = self._q("select max(id) from duty")[0][0]
            count_rows = self._q("select catalog_id,physical_quantity from duty_inventory_count where duty_id=? and stage='open' order by catalog_id", (duty_id,))
            self.assertEqual([tuple(r) for r in count_rows], [(5, stock5), (new_id, 3)])
            disc = self._q("select catalog_id,diff,check_status from stock_discrepancy where duty_id=?", (duty_id,))
            self.assertEqual([tuple(r) for r in disc], [(new_id, 3, "pending")])

    def test_historical_null_fingerprint_retry_not_duplicate(self):
        with _mode():
            schema.initialize_database(self.db)
        with _site(self.db) as httpd:
            self._httpd = httpd
            auth = self._login(httpd, "kasir")
            duty_id = self._open_shift(auth)
            ref = self._allocate(auth, "op-ext-hist-001")
            payload = {"shift": duty_id, "ref": ref, "operation_id": "op-ext-hist-001", "source": "Kiriman owner", "items": [{"catalog_id": 5, "quantity": 10}]}
            status, body, _ = self._call(auth, "delivery", payload)
            self.assertEqual(status, 200, body)
            self.assertFalse(body["duplicate"])
            # Simulasi header hasil backfill historis: fingerprint tetap NULL.
            with closing(connect_validated(self.db)) as d, d:
                d.execute("update delivery set payload_fingerprint=null where duty_id=? and ref=?", (duty_id, ref))
            movements_before = self._q("select count(*) from stock_movement where reference_id=?", (ref,))[0][0]
            # Retry identik TIDAK dikonfirmasi duplicate; tanpa movement kedua.
            status, body, _ = self._call(auth, "delivery", payload)
            self.assertEqual(status, 409, body)
            self.assertFalse(body.get("duplicate", False))
            # Source berbeda juga 409.
            status, body, _ = self._call(auth, "delivery", dict(payload, source="Sumber Lain"))
            self.assertEqual(status, 409, body)
            self.assertEqual(self._q("select count(*) from stock_movement where reference_id=?", (ref,))[0][0], movements_before)
            self.assertIsNotNone(self._q("select consumed_at from delivery_reference_allocation where operation_id='op-ext-hist-001'")[0][0])
            # Konkuren: semua retry historis gagal tertutup, stok tidak berubah.
            stock_before = self._stock()
            results = []
            def retry():
                results.append(self._call(auth, "delivery", payload)[0])
            threads = [threading.Thread(target=retry) for _ in range(4)]
            for t in threads: t.start()
            for t in threads: t.join()
            self.assertEqual(sorted(results), [409, 409, 409, 409], results)
            self.assertEqual(self._stock(), stock_before)
            self.assertEqual(self._q("select count(*) from stock_movement where reference_id=?", (ref,))[0][0], movements_before)

    def _build_krm_fixture(self, db, *, ref="KRM-ERA-01", op="op-era-001", fingerprint="a" * 64, movement_qty=10, movement_catalog=5, link=True, extra_movement=False):
        with closing(connect_validated(db)) as d, d:
            duty_id = d.execute("insert into duty(user,slot,sys_open,phys_open,float_cash) values('kasir','Pagi',100,100,0)").lastrowid
            d.execute(
                "insert into delivery_reference_allocation(operation_id,branch_id,business_date,seq,reference,operator,shift_id,consumed_at) values(?,'PLAJU','2026-12-16',1,?,'kasir',?,'2026-12-16T08:00:00')",
                (op, ref, duty_id),
            )
            d.execute(
                "insert into delivery(duty_id,ref,receiver,source,received_at,operation_id,payload_fingerprint) values(?, ?, ?, 'Kiriman owner', CURRENT_TIMESTAMP, ?, ?)",
                (duty_id, ref, "kasir", op, fingerprint),
            )
            mid = d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) values('PLAJU',?,'masuk',?,'kasir',?,'Stok masuk kiriman')",
                (movement_catalog, movement_qty, ref),
            ).lastrowid
            d.execute(
                "insert into delivery_item(duty_id,ref,catalog_id,quantity,historical_name,unit_snapshot,stock_movement_id) values(?,?,?,?,?,?,?)",
                (duty_id, ref, 5, 10, "Stok Gabungan Dimsum", "buah", mid if link else None),
            )
            if extra_movement:
                d.execute(
                    "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) values('PLAJU',5,'masuk',7,'kasir',?,'Stok masuk kiriman')",
                    (ref,),
                )
        return duty_id

    def test_validator_rejects_orphan_krm_movements(self):
        variants = [
            ("valid", {}, False),
            ("orphan-qty-berbeda", {"extra_movement": True}, True),
            ("quantity-berbeda", {"movement_qty": 999}, True),
            ("catalog-berbeda", {"movement_catalog": 1}, True),
            ("detail-tanpa-movement", {"link": False}, True),
            ("historis-null-diterima", {"fingerprint": None, "link": False, "extra_movement": True}, False),
        ]
        for i, (label, kwargs, should_fail) in enumerate(variants):
            with self.subTest(variant=label):
                db = Path(self.tmp.name) / f"validator-{i}.sqlite"
                with _mode():
                    schema.initialize_database(db)
                self._build_krm_fixture(db, **kwargs)
                with closing(connect_validated(db)) as d:
                    if should_fail:
                        with self.assertRaises(schema.MigrationError):
                            schema.upgrade(d, schema.ASSETS_DIR)
                    else:
                        schema.upgrade(d, schema.ASSETS_DIR)
        # Linkage ganda ditolak UNIQUE delivery_item.stock_movement_id.
        db = Path(self.tmp.name) / "validator-dup.sqlite"
        with _mode():
            schema.initialize_database(db)
        duty_id = self._build_krm_fixture(db)
        with closing(connect_validated(db)) as d:
            mid = d.execute("select stock_movement_id from delivery_item where duty_id=?", (duty_id,)).fetchone()[0]
            with d:
                with self.assertRaises(sqlite3.IntegrityError):
                    d.execute(
                        "insert into delivery_item(duty_id,ref,catalog_id,quantity,historical_name,unit_snapshot,stock_movement_id) values(?,?,1,1,'Dimsum Mentai','pcs',?)",
                        (duty_id, "KRM-ERA-01", mid),
                    )

if __name__ == "__main__":
    unittest.main()
