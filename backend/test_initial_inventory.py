"""IB-01..IB-25 backend: one-time production initial inventory balance.

All databases and media use isolated temporary directories under .local/test.
No operational, demo, UAT, or testing database is touched.
"""
from __future__ import annotations

from contextlib import closing
from pathlib import Path
import hashlib
import json
import os
import secrets
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
from uuid import uuid4

from backend import f6, initial_inventory, schema
from backend.bootstrap_owner import create_owner
from backend.database import DEFAULT_TEST_DIR, connect_validated
from backend.test_shift import get_cookie, http_req, site
from backend.auth import reset_rate_limiter

ORIGIN = "http://localhost:54173"


class InitialInventoryTests(unittest.TestCase):
    def setUp(self):
        DEFAULT_TEST_DIR.mkdir(parents=True, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix="initial-inv-", dir=DEFAULT_TEST_DIR))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root, ignore_errors=True))
        self.volume = self.root / "volume"
        self.volume.mkdir()
        (self.volume / "photos").mkdir()
        (self.volume / "product_photos").mkdir()
        (self.root / "backup").mkdir()
        self.db = self.volume / "production.sqlite"
        self.enterContext(patch.dict(os.environ, {
            "CIHUY_DATA_ROOT": str(self.volume),
            "CIHUY_DB_PATH": str(self.db),
            "CIHUY_DEV_MODE": "false",
            "CIHUY_TEST_MODE": "false",
            "CIHUY_ALLOWED_ORIGINS": ORIGIN,
        }))
        schema.initialize_database(self.db, 7, production=True)
        self.owner_pw = secrets.token_urlsafe(24)
        self.assertTrue(create_owner("owner", self.owner_pw)["ok"])
        self.site_cm = site(self.db, dev="false", test="false")
        self.httpd = self.site_cm.__enter__()
        self._site_open = True
        self.addCleanup(self._close_site)
        reset_rate_limiter()

    def _close_site(self):
        if self._site_open:
            self.site_cm.__exit__(None, None, None)
            self._site_open = False

    def _restart_site(self):
        self._close_site()
        self.site_cm = site(self.db, dev="false", test="false")
        self.httpd = self.site_cm.__enter__()
        self._site_open = True

    def login(self, user, password):
        status, pre, pre_set = http_req(self.httpd, "GET", "csrf-token")
        self.assertEqual(status, 200)
        pre_cookie = get_cookie(pre_set, "csrf_preauth").split(";")[0]
        status, _, login_set = http_req(
            self.httpd, "POST", "login", {"user": user, "password": password},
            cookie=pre_cookie, token=pre["csrf_token"],
        )
        self.assertEqual(status, 200)
        cookie = get_cookie(login_set, "session_token").split(";")[0]
        status, body, _ = http_req(self.httpd, "GET", "csrf-token", cookie=cookie)
        self.assertEqual(status, 200)
        return {"cookie": cookie, "token": body["csrf_token"]}

    def call(self, auth, op, body=None, token_override=...):
        token = auth["token"] if token_override is ... else token_override
        return http_req(self.httpd, "POST", op, body, cookie=auth["cookie"], token=token)

    def owner(self, relogin=False):
        cached = getattr(self, "_owner_auth", None)
        if not relogin and cached is not None and getattr(self, "_owner_pw_used", None) == self.owner_pw:
            return cached
        auth = self.login("owner", self.owner_pw)
        self._owner_auth = auth
        self._owner_pw_used = self.owner_pw
        return auth

    def add_kasir(self, owner, name="kasir"):
        pw = secrets.token_urlsafe(24)
        status, body, _ = self.call(owner, "cashier", {
            "action": "add", "user": name, "password": pw, "role": "kasir",
        })
        self.assertEqual(status, 200, body)
        return self.login(name, pw)

    def record(self, auth, operation_id, items, reason="Hitung fisik awal"):
        return self.call(auth, "initial-inventory", {
            "action": "record", "operation_id": operation_id,
            "reason": reason, "items": items,
        })

    def inventory(self, auth):
        status, body, _ = self.call(auth, "inventory", {"action": "list"})
        self.assertEqual(status, 200)
        return body

    def stock(self, cid=5):
        row = [r for r in self.inventory(self.owner())["inventory"] if r["catalog_id"] == cid][0]
        return row["book_stock"]

    def add_catalog(self, cid, name, stock_mode):
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(?,?,1000,'PLAJU','eceran','pcs',1,?,0)",
                (cid, name, stock_mode),
            )

    def counts(self, db=None):
        with closing(connect_validated(db or self.db)) as d:
            return {
                "movements": [dict(r) for r in d.execute(
                    "select id,catalog_id,type,quantity,actor,reference_id,reason "
                    "from stock_movement order by id")],
                "markers": [dict(r) for r in d.execute("select * from initial_inventory_balance")],
                "origins": [dict(r) for r in d.execute("select * from production_origin_marker")],
                "deliveries": d.execute("select count(*) from delivery").fetchone()[0],
                "delivery_items": d.execute("select count(*) from delivery_item").fetchone()[0],
                "legacy_deliveries": d.execute("select count(*) from delivery_legacy").fetchone()[0],
                "sales": d.execute("select count(*) from sale").fetchone()[0],
                "duties": d.execute("select count(*) from duty").fetchone()[0],
                "discrepancies": d.execute("select count(*) from stock_discrepancy").fetchone()[0],
            }

    # IB-01
    def test_ib01_production_new_has_zero_and_is_eligible(self):
        owner = self.owner()
        body = self.inventory(owner)
        cb = body["initial_balance"]
        self.assertTrue(cb["origin_initialized"])
        self.assertTrue(cb["eligible"])
        self.assertFalse(cb["recorded"])
        self.assertEqual(cb["products"], [{
            "catalog_id": 5, "name": "Stok Gabungan Dimsum", "unit": "buah", "is_internal": True,
        }])
        pool = [r for r in body["inventory"] if r["catalog_id"] == 5][0]
        self.assertEqual((pool["book_stock"], pool["safe_available"]), (0, 0))
        c = self.counts()
        self.assertEqual(len(c["movements"]), 1)
        self.assertEqual((c["movements"][0]["type"], c["movements"][0]["quantity"]), ("awal", 0))
        self.assertEqual(c["markers"], [])
        self.assertEqual(len(c["origins"]), 1)

    # IB-02, IB-16, IB-17
    def test_ib02_record_100_audits_owner_time_reason_without_fictitious_rows(self):
        owner = self.owner()
        op = "ib-02-record-100"
        status, body, _ = self.record(owner, op, [{"catalog_id": 5, "quantity": 100}])
        self.assertEqual(status, 200, body)
        self.assertFalse(body["duplicate"])
        cb = body["initial_balance"]
        self.assertTrue(cb["recorded"])
        self.assertFalse(cb["eligible"])
        self.assertEqual(cb["recorded_by"], "owner")
        self.assertEqual(cb["reason"], "Hitung fisik awal")
        self.assertEqual(cb["total_quantity"], 100)
        item, = cb["items"]
        self.assertEqual((item["catalog_id"], item["name"], item["unit"], item["quantity"]), (5, "Stok Gabungan Dimsum", "buah", 100))
        self.assertEqual(item["actor"], "owner")
        self.assertTrue(item["time"])
        self.assertEqual(item["reason"], "Hitung fisik awal")
        self.assertEqual(self.stock(), 100)
        c = self.counts()
        self.assertEqual(len(c["movements"]), 2)
        extra = c["movements"][-1]
        self.assertEqual((extra["type"], extra["quantity"], extra["catalog_id"], extra["actor"],
                          extra["reference_id"], extra["reason"]),
                         ("awal", 100, 5, "owner", op, "Hitung fisik awal"))
        for key in ("deliveries", "delivery_items", "legacy_deliveries", "sales",
                    "duties", "discrepancies"):
            self.assertEqual(c[key], 0, key)
        self.assertEqual(len(c["markers"]), 1)
        self.assertEqual(c["markers"][0]["operation_id"], op)

    # IB-03 plus session/CSRF/RBAC
    def test_ib03_kasir_and_unauthenticated_or_bad_csrf_cannot_record(self):
        owner = self.owner()
        kasir = self.add_kasir(owner)
        status, body, _ = self.record(kasir, "ib-03-kasir", [{"catalog_id": 5, "quantity": 100}])
        self.assertEqual(status, 403, body)
        status, body, _ = http_req(self.httpd, "POST", "initial-inventory", {
            "action": "record", "operation_id": "ib-03-anon", "items": [{"catalog_id": 5, "quantity": 100}],
        })
        self.assertEqual(status, 401, body)
        status, body, _ = self.call(owner, "initial-inventory", {
            "action": "record", "operation_id": "ib-03-csrf", "items": [{"catalog_id": 5, "quantity": 100}],
        }, token_override="invalid")
        self.assertIn(status, (400, 403), body)
        with closing(connect_validated(self.db)) as d:
            self.assertIsNone(initial_inventory._marker(d))
        self.assertEqual(self.stock(), 0)

    # IB-04
    def test_ib04_second_record_rejected(self):
        owner = self.owner()
        self.assertEqual(self.record(owner, "ib-04-first", [{"catalog_id": 5, "quantity": 100}])[0], 200)
        status, body, _ = self.record(owner, "ib-04-second", [{"catalog_id": 5, "quantity": 50}])
        self.assertEqual(status, 409)
        self.assertEqual(body["code"], "ALREADY_RECORDED")
        self.assertEqual(self.stock(), 100)
        self.assertEqual(len(self.counts()["markers"]), 1)

    # IB-05
    def test_ib05_double_submit_is_idempotent_and_payload_conflict_is_rejected(self):
        owner = self.owner()
        op = "ib-05-double"
        payload = [{"catalog_id": 5, "quantity": 100}]
        self.assertEqual(self.record(owner, op, payload)[0], 200)
        status, body, _ = self.record(owner, op, payload)
        self.assertEqual(status, 200)
        self.assertTrue(body["duplicate"])
        self.assertEqual(self.stock(), 100)
        self.assertEqual(len(self.counts()["movements"]), 2)
        status, body, _ = self.record(owner, op, [{"catalog_id": 5, "quantity": 200}])
        self.assertEqual(status, 409)
        self.assertEqual(self.stock(), 100)
        self.assertEqual(len(self.counts()["movements"]), 2)

    # IB-06
    def test_ib06_two_concurrent_requests_create_only_one_record(self):
        owner = self.owner()
        op = "ib-06-concurrent"
        payload = [{"catalog_id": 5, "quantity": 100}]
        barrier = threading.Barrier(2)
        results = []
        def worker():
            barrier.wait()
            results.append(self.record(owner, op, payload)[:2])
        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(s for s, _ in results), [200, 200])
        self.assertEqual(sum(1 for _, b in results if b.get("duplicate")), 1)
        c = self.counts()
        self.assertEqual(len(c["markers"]), 1)
        self.assertEqual(len(c["movements"]), 2)
        self.assertEqual(self.stock(), 100)

    # IB-07
    def test_ib07_negative_fractional_and_non_integer_quantity_rejected(self):
        owner = self.owner()
        for i, bad in enumerate([-1, 1.5, True, "10", None, 1_000_001]):
            status, body, _ = self.record(owner, f"ib-07-bad-{i}", [{"catalog_id": 5, "quantity": bad}])
            self.assertEqual(status, 400, (bad, body))
        self.assertEqual(self.stock(), 0)
        self.assertEqual(len(self.counts()["movements"]), 1)

    # IB-08
    def test_ib08_duplicate_product_rejected(self):
        owner = self.owner()
        status, body, _ = self.record(owner, "ib-08-dup", [
            {"catalog_id": 5, "quantity": 10}, {"catalog_id": 5, "quantity": 20},
        ])
        self.assertEqual(status, 400)
        self.assertEqual(body["code"], "DUPLICATE_PRODUCT")
        self.assertEqual(len(self.counts()["movements"]), 1)

    # IB-09
    def test_ib09_shared_pool_untracked_missing_and_inactive_rejected(self):
        owner = self.owner()
        self.add_catalog(50, "Untracked Uji", "untracked")
        self.add_catalog(51, "Independent Nonaktif", "independent")
        with closing(connect_validated(self.db)) as d, d:
            d.execute("update catalog set is_active=0 where id=51")
        for i, cid in enumerate([0, 50, 51, 999]):
            status, body, _ = self.record(owner, f"ib-09-bad-{i}", [{"catalog_id": cid, "quantity": 10}])
            self.assertEqual(status, 400, (cid, body))
        self.assertEqual(len(self.counts()["markers"]), 0)
        self.assertEqual(self.stock(), 0)

    # IB-10
    def test_ib10_multiple_products_initial_balances(self):
        owner = self.owner()
        self.add_catalog(52, "Bahan Independen", "independent")
        status, body, _ = self.record(owner, "ib-10-multi", [
            {"catalog_id": 5, "quantity": 100}, {"catalog_id": 52, "quantity": 20},
        ])
        self.assertEqual(status, 200, body)
        self.assertEqual(body["initial_balance"]["total_quantity"], 120)
        self.assertEqual(self.stock(5), 100)
        self.assertEqual(self.stock(52), 20)
        self.assertEqual(len(body["initial_balance"]["items"]), 2)

    # IB-11
    def test_ib11_zero_initial_balance_is_valid(self):
        owner = self.owner()
        status, body, _ = self.record(owner, "ib-11-zero", [{"catalog_id": 5, "quantity": 0}])
        self.assertEqual(status, 200, body)
        cb = body["initial_balance"]
        self.assertTrue(cb["recorded"])
        self.assertEqual((cb["item_count"], cb["total_quantity"]), (1, 0))
        self.assertEqual(self.stock(), 0)
        c = self.counts()
        self.assertEqual(len(c["movements"]), 2)
        self.assertEqual(c["movements"][-1]["quantity"], 0)

    # IB-12
    def test_ib12_partial_failure_rolls_back_everything(self):
        owner = self.owner()
        self.add_catalog(53, "Gagal Sebagian", "independent")
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "create trigger ib_fail_second before insert on stock_movement "
                "when NEW.catalog_id=53 and NEW.reference_id like 'ib-12-%' "
                "begin select raise(abort,'forced failure'); end"
            )
        status, body, _ = self.record(owner, "ib-12-rollback", [
            {"catalog_id": 5, "quantity": 100}, {"catalog_id": 53, "quantity": 20},
        ])
        self.assertGreaterEqual(status, 400)
        c = self.counts()
        self.assertEqual(len(c["movements"]), 1)
        self.assertEqual(c["markers"], [])
        self.assertEqual(self.inventory(owner)["initial_balance"]["eligible"], True)

    # IB-13
    def test_ib13_restart_preserves_balance_and_initialized_status(self):
        owner = self.owner()
        self.assertEqual(self.record(owner, "ib-13-restart", [{"catalog_id": 5, "quantity": 100}])[0], 200)
        self._restart_site()
        owner = self.owner()
        body = self.inventory(owner)
        cb = body["initial_balance"]
        self.assertTrue(cb["recorded"])
        self.assertFalse(cb["eligible"])
        self.assertEqual(cb["total_quantity"], 100)
        self.assertEqual(self.stock(), 100)
        status, _, _ = self.record(owner, "ib-13-again", [{"catalog_id": 5, "quantity": 50}])
        self.assertEqual(status, 409)

    # IB-14
    def test_ib14_backup_and_restore_preserve_balance_and_marker(self):
        owner = self.owner()
        self.assertEqual(self.record(owner, "ib-14-backup", [{"catalog_id": 5, "quantity": 100}])[0], 200)
        backup = f6.backup_database(str(self.db), str(self.root / "backup"), "owner")
        restore_root = self.root / "restored"
        restore_root.mkdir()
        target = restore_root / "restored.sqlite"
        f6.restore_backup(backup["backup_path"], str(target), str(self.db), str(self.root))
        with patch.dict(os.environ, {"CIHUY_DATA_ROOT": str(restore_root), "CIHUY_DB_PATH": str(target)}):
            with closing(connect_validated(target)) as d:
                cb = initial_inventory.status(d)
                self.assertTrue(cb["recorded"])
                self.assertEqual(cb["total_quantity"], 100)
                self.assertEqual(len(cb["items"]), 1)
                self.assertEqual(int(d.execute("select count(*) from production_origin_marker").fetchone()[0]), 1)
            status, payload = initial_inventory.record(str(target), {"user": "owner", "role": "owner"}, {
                "action": "record", "operation_id": "ib-14-second", "items": [{"catalog_id": 5, "quantity": 50}],
            })
            self.assertEqual(status, 409, payload)
            with closing(connect_validated(target)) as d:
                self.assertEqual(initial_inventory.status(d)["total_quantity"], 100)

    # IB-15
    def test_ib15_legacy_database_never_gets_initialization_access(self):
        legacy = self.volume / "legacy.sqlite"
        with patch.dict(os.environ, {"CIHUY_DEV_MODE": "true", "CIHUY_TEST_MODE": "true"}):
            schema.initialize_database(legacy, 7)
        with closing(connect_validated(legacy)) as d:
            before = hashlib.sha256(json.dumps(
                [list(r) for r in d.execute("select * from stock_movement order by id")],
                sort_keys=True, ensure_ascii=False,
            ).encode()).hexdigest()
            cb = initial_inventory.status(d)
            self.assertFalse(cb["recorded"])
            self.assertFalse(cb["eligible"])
            self.assertEqual(cb["unavailable_reason"], "Database ini bukan database production baru.")
            status, body = initial_inventory.record(str(legacy), {"user": "owner", "role": "owner"}, {
                "action": "record", "operation_id": "ib-15-legacy", "items": [{"catalog_id": 5, "quantity": 100}],
            })
            self.assertEqual(status, 409)
            self.assertEqual(body["code"], "NOT_PRODUCTION_ORIGIN")
            after = hashlib.sha256(json.dumps(
                [list(r) for r in d.execute("select * from stock_movement order by id")],
                sort_keys=True, ensure_ascii=False,
            ).encode()).hexdigest()
            self.assertEqual(before, after)
            self.assertEqual(d.execute("select quantity from stock_movement where type='awal' and catalog_id=5").fetchone()[0], 75)

    # IB-18, IB-19, IB-20, IB-21, IB-22
    def test_ib18_to_22_initial_balance_then_first_shift_sale_report_password_change(self):
        owner = self.owner()
        self.assertEqual(self.record(owner, "ib-18-initial", [{"catalog_id": 5, "quantity": 100}])[0], 200)
        # password change must not touch inventory
        new_pw = secrets.token_urlsafe(24)
        status, body, _ = self.call(owner, "password-change", {
            "current_password": self.owner_pw, "new_password": new_pw, "confirm_password": new_pw,
        })
        self.assertEqual(status, 200, body)
        self.owner_pw = new_pw
        self._owner_auth = None
        owner = self.owner()
        self.assertEqual(self.stock(), 100)
        self.assertTrue(self.inventory(owner)["initial_balance"]["recorded"])
        status, body, _ = self.call(owner, "catalog", {
            "action": "update", "id": 1, "name": "Dimsum Mentai Keju", "price": 23000, "is_active": 1,
        })
        self.assertEqual(status, 200, body)
        kasir = self.add_kasir(owner, "firstkasir")
        status, body, _ = self.call(kasir, "open", {
            "slot": "Pagi", "incoming": 0, "physical": 100, "float_cash": 0,
            "inventory_counts": [{"catalog_id": 5, "physical_quantity": 100}],
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["stock"], 100)
        status, state, _ = self.call(kasir, "state", {})
        shift = state["active"]["id"]
        # IB-21: after first shift open, initial recording is no longer available
        status, body, _ = self.record(owner, "ib-21-after-shift", [{"catalog_id": 5, "quantity": 5}])
        self.assertEqual(status, 409)
        self.assertIn(body["code"], ("ALREADY_RECORDED", "OPERATIONAL_ACTIVITY"))
        # IB-19 / IB-20: first sale reduces shared pool by composition 8
        key = str(uuid4())
        status, body, _ = self.call(kasir, "sale", {
            "key": key, "shift": shift, "items": [{"catalog_id": 1, "qty": 1}],
            "payment_method": "Tunai", "cash_amount": 23000, "qr_amount": 0,
            "received": 23000, "confirmed": True, "expected_total": 23000,
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["sale"]["total"], 23000)
        self.assertEqual(self.stock(), 92)
        status, report_body, _ = self.call(owner, "report", {"shift_id": shift})
        self.assertEqual(status, 200)
        self.assertEqual(report_body["report"]["count"], 1)
        self.assertEqual(report_body["report"]["items"], {"Dimsum Mentai Keju": 1})
        c = self.counts()
        self.assertEqual(c["deliveries"], 0)
        self.assertEqual(c["legacy_deliveries"], 0)
        self.assertEqual(c["discrepancies"], 0)

    # IB-24
    def test_ib24_real_physical_difference_after_initialization_creates_discrepancy(self):
        owner = self.owner()
        self.assertEqual(self.record(owner, "ib-24-initial", [{"catalog_id": 5, "quantity": 100}])[0], 200)
        kasir = self.add_kasir(owner)
        status, body, _ = self.call(kasir, "open", {
            "slot": "Pagi", "incoming": 0, "physical": 95, "float_cash": 0,
            "inventory_counts": [{"catalog_id": 5, "physical_quantity": 95}],
        })
        self.assertEqual(status, 200, body)
        status, body, _ = self.call(owner, "stock-discrepancy", {"action": "list"})
        self.assertEqual(status, 200)
        case, = body["discrepancies"]
        self.assertEqual(case["check_status"], "pending")
        self.assertEqual(case["catalog_id"], 5)
        self.assertEqual((case["book_stock"], case["anchor_physical"], case["pending_delta"]), (100, 95, -5))
        c = self.counts()
        self.assertEqual(c["deliveries"], 0)
        self.assertEqual(len(c["movements"]), 2)

    # IB-21: even before any initial balance, first shift closes the window
    def test_ib21_first_shift_blocks_recording_even_without_initial_balance(self):
        owner = self.owner()
        kasir = self.add_kasir(owner)
        status, body, _ = self.call(kasir, "open", {
            "slot": "Pagi", "incoming": 0, "physical": 0, "float_cash": 0,
            "inventory_counts": [{"catalog_id": 5, "physical_quantity": 0}],
        })
        self.assertEqual(status, 200, body)
        status, body, _ = self.record(owner, "ib-21-pending-shift", [{"catalog_id": 5, "quantity": 100}])
        self.assertEqual(status, 409)
        self.assertEqual(body["code"], "OPERATIONAL_ACTIVITY")
        self.assertEqual(self.counts()["markers"], [])

    # IB-25
    def test_ib25_zero_initial_then_official_delivery_still_works(self):
        owner = self.owner()
        self.assertEqual(self.record(owner, "ib-25-zero", [{"catalog_id": 5, "quantity": 0}])[0], 200)
        status, body, _ = self.call(owner, "catalog", {
            "action": "update", "id": 1, "name": "Dimsum Mentai Keju", "price": 23000, "is_active": 1,
        })
        self.assertEqual(status, 200, body)
        kasir = self.add_kasir(owner)
        status, body, _ = self.call(kasir, "open", {
            "slot": "Pagi", "incoming": 0, "physical": 0, "float_cash": 0,
            "inventory_counts": [{"catalog_id": 5, "physical_quantity": 0}],
        })
        self.assertEqual(status, 200, body)
        status, state, _ = self.call(kasir, "state", {})
        shift = state["active"]["id"]
        operation = str(uuid4())
        status, ref_body, _ = self.call(kasir, "delivery-reference", {"operation_id": operation})
        self.assertEqual(status, 200, ref_body)
        status, delivery, _ = self.call(kasir, "delivery", {
            "action": "receive", "shift": shift, "ref": ref_body["ref"],
            "operation_id": operation, "items": [{"catalog_id": 5, "quantity": 24}],
        })
        self.assertEqual(status, 200, delivery)
        self.assertFalse(delivery["duplicate"])
        self.assertEqual(self.stock(), 24)
        self.assertEqual(self.counts()["deliveries"], 1)

if __name__ == "__main__":
    unittest.main()
