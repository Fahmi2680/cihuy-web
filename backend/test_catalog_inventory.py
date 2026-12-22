"""Behavioral tests for F3-C: /api/catalog, /api/package-composition,
/api/stock-movement, /api/stock-discrepancy (owner list).

Isolated synthetic backend on port 0 (dev/test mode). Exercises real HTTP:
owner-only add/update enforced server-side, kasir read-only catalog, composition
add owner-only + duplicate 409, inventory listing, and discrepancy list ownership.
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

import sqlite3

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


class CatalogHttpCase(unittest.TestCase):
    _httpd = None  # set inside every test's site() context

    def setUp(self):
        DEFAULT_TEST_DIR.mkdir(parents=True, exist_ok=True)
        d = tempfile.TemporaryDirectory(prefix="catalog-inv-", dir=DEFAULT_TEST_DIR)
        self.addCleanup(d.cleanup)
        self.db = Path(d.name) / "catalog.sqlite"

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
        return http_req(self._httpd, "POST", op, body,
                        cookie=auth["Cookie"], token=auth["X-CSRF-Token"])

    def rows(self, statement, params=()):
        # A different connection observes only the committed domain state.
        with closing(connect_validated(self.db)) as d:
            return [tuple(row) for row in d.execute(statement, params)]


class CatalogInventoryTests(CatalogHttpCase):
    def catalog_by_id(self, auth):
        status, body, _ = self.call(auth, "catalog", {"action": "list"})
        self.assertEqual(status, 200, body)
        return {row["id"]: row for row in body["catalog"]}

    def test_new_package_is_an_inactive_draft(self):
        with site(self.db) as self._httpd:
            owner = self.login(self._httpd, "owner")
            kasir = self.login(self._httpd, "kasir")
            # Default type is paket; an add cannot request publication.
            status, body, _ = self.call(owner, "catalog", {
                "action": "add", "name": "Paket Draft", "category_id": 1, "price": 16000, "is_active": 1,
            })
            self.assertEqual(status, 200, body)
            package = body["id"]
            self.assertEqual(self.rows("SELECT type,is_active FROM catalog WHERE id=?", (package,)),
                             [("paket", 0)])
            self.assertEqual(self.rows("SELECT * FROM package_composition WHERE package_id=?", (package,)), [])
            self.assertEqual(self.catalog_by_id(owner)[package]["is_active"], 0)
            self.assertNotIn(package, self.catalog_by_id(kasir))

            status, body, _ = self.call(owner, "catalog", {
                "action": "add", "name": "Es Eceran", "category_id": 1, "type": "eceran", "price": 2000, "stock_mode": "untracked",
            })
            self.assertEqual(status, 200, body)
            self.assertEqual(self.catalog_by_id(kasir)[body["id"]]["is_active"], 1)

    def compose_package(self, owner, package, quantity=8):
        self.assertEqual(
            self.call(owner, "package-composition", {
                "action": "add", "package_id": package, "component_id": 5, "quantity": quantity,
            })[0], 200)

    def test_composition_can_be_added_to_inactive_draft_only(self):
        with site(self.db) as self._httpd:
            owner = self.login(self._httpd, "owner")
            kasir = self.login(self._httpd, "kasir")
            drafting = self.call(owner, "catalog", {
                "action": "add", "name": "Paket Draft Komposisi", "category_id": 1, "price": 24000,
            })[1]["id"]
            # kasir may read the list but owner-only composition still rejects kasir.
            read_status, _read_body, _ = self.call(kasir, "package-composition", {"action": "list"})
            self.assertEqual(read_status, 200)
            denied, denied_body, _ = self.call(kasir, "package-composition", {
                "action": "add", "package_id": drafting, "component_id": 5, "quantity": 8,
            })
            self.assertEqual(denied, 403, denied_body)
            self.assertEqual(self.rows("SELECT * FROM package_composition WHERE package_id=?", (drafting,)), [])
            wrong_quantity, wrong_body, _ = self.call(owner, "package-composition", {
                "action": "add", "package_id": drafting, "component_id": 5, "quantity": 7,
            })
            self.assertEqual(wrong_quantity, 400, wrong_body)
            self.compose_package(owner, drafting)
            self.assertEqual(self.rows("SELECT package_id,component_id,quantity FROM package_composition WHERE package_id=?", (drafting,)),
                             [(drafting, 5, 8)])
            # Composing does not publish the draft; a duplicate composition is 409.
            self.assertEqual(self.rows("SELECT is_active FROM catalog WHERE id=?", (drafting,)), [(0,)])
            self.assertNotIn(drafting, self.catalog_by_id(kasir))
            duplicate, duplicate_body, _ = self.call(owner, "package-composition", {
                "action": "add", "package_id": drafting, "component_id": 5, "quantity": 8,
            })
            self.assertEqual(duplicate, 409, duplicate_body)

    def test_missing_canonical_composition_rejects_only_package_activation(self):
        with site(self.db) as self._httpd:
            owner = self.login(self._httpd, "owner")
            kasir = self.login(self._httpd, "kasir")
            update = lambda auth, package, active: self.call(auth, "catalog", {
                "action": "update", "id": package, "name": "Paket Belum Lengkap", "category_id": 1,
                "price": 24000, "is_active": active, "stock_mode": "shared_pool",
            })
            drafting = self.call(owner, "catalog", {
                "action": "add", "name": "Paket Belum Lengkap", "category_id": 1, "price": 24000,
            })[1]["id"]
            status, body, _ = update(owner, drafting, 1)
            self.assertEqual(status, 400, body)
            self.assertEqual(self.rows("SELECT is_active FROM catalog WHERE id=?", (drafting,)), [(0,)])
            # A kasir cannot activate even a draft with a valid composition.
            denied, denied_body, _ = update(kasir, drafting, 1)
            self.assertEqual(denied, 403, denied_body)
            self.compose_package(owner, drafting)
            denied, denied_body, _ = update(kasir, drafting, 1)
            self.assertEqual(denied, 403, denied_body)
            # Explicit owner activation succeeds only with the exact 5 x 8 composition.
            status, body, _ = update(owner, drafting, 1)
            self.assertEqual(status, 200, body)
            self.assertEqual(self.rows("SELECT is_active FROM catalog WHERE id=?", (drafting,)), [(1,)])
            self.assertEqual(self.catalog_by_id(kasir)[drafting]["is_active"], 1)
            # Deactivation remains available; reactivating after unrelated edits also remains valid.
            status, body, _ = update(owner, drafting, 0)
            self.assertEqual(status, 200, body)
            self.assertNotIn(drafting, self.catalog_by_id(kasir))
            status, body, _ = update(owner, drafting, 1)
            self.assertEqual(status, 200, body)

    def test_package_update_preserves_history_and_shared_stock_protection(self):
        with site(self.db) as self._httpd:
            owner = self.login(self._httpd, "owner")
            with closing(connect_validated(self.db)) as d, d:
                sale_id = "histori-r01"
                duty_id = d.execute(
                    "INSERT INTO duty(user,slot,branch_id,sys_open,phys_open,float_cash) VALUES('kasir','Pagi','PLAJU',75,75,0)"
                ).lastrowid
                d.execute("INSERT INTO sale(id,menu,qty,method,received,duty_id,seller,payment_method,cash_amount,qr_amount) VALUES(?,0,1,'Tunai',?,?,'kasir','Tunai',30000,0)",
                          (sale_id, 30000, duty_id))
                d.execute("INSERT INTO sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) VALUES(?,?,1,30000,30000)",
                          (sale_id, 3))
            # Updating an already-valid seeded package and trying shared stock
            # through update must not rewrite historical sales or package links.
            update = lambda cid, name: self.call(owner, "catalog", {
                "action": "update", "id": cid, "name": name, "price": 30000, "is_active": 1,
            })
            self.assertEqual(update(3, "Dimsum Mix Revisi")[0], 200)
            self.assertEqual(update(5, "Stok Gabungan Terbaru")[0], 400)
            self.assertEqual(self.rows("SELECT type,is_active FROM catalog WHERE id=3"), [("paket", 1)])
            self.assertEqual(self.rows("SELECT package_id,component_id,quantity FROM package_composition WHERE package_id=3"),
                             [(3, 5, 8)])
            self.assertEqual(self.rows("SELECT historical_price,subtotal FROM sale_item WHERE sale_id='histori-r01' AND catalog_id=3"),
                             [(30000, 30000)])

    def test_legacy_active_package_without_canonical_composition_is_hidden_from_cashier(self):
        with site(self.db) as self._httpd:
            owner = self.login(self._httpd, "owner")
            kasir = self.login(self._httpd, "kasir")
            with closing(connect_validated(self.db)) as d, d:
                sale_id = "histori-legacy-r01"
                legacy = d.execute(
                    "INSERT INTO catalog(name,price,type,unit,branch_id,is_active) VALUES(?,?,?,?,?,1)",
                    ("Paket Legacy Tanpa Resep", 12000, "paket", "pcs", "PLAJU"),
                ).lastrowid
                duty_id = d.execute(
                    "INSERT INTO duty(user,slot,branch_id,sys_open,phys_open,float_cash) VALUES('kasir','Pagi','PLAJU',75,75,0)"
                ).lastrowid
                d.execute("INSERT INTO sale(id,menu,qty,method,received,duty_id,seller,payment_method,cash_amount,qr_amount) VALUES(?,0,1,'Tunai',12000,?,'kasir','Tunai',12000,0)",
                          (sale_id, duty_id))
                d.execute("INSERT INTO sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) VALUES(?,?,1,12000,12000)",
                          (sale_id, legacy))
            # The row stays intact and owner-visible; only the cassier offer is closed.
            self.assertIn(legacy, self.catalog_by_id(owner))
            self.assertNotIn(legacy, self.catalog_by_id(kasir))
            self.assertEqual(self.rows("SELECT is_active FROM catalog WHERE id=?", (legacy,)), [(1,)])
            # Adding canonical composition does not delete/recreate history; it unlocks the offer.
            self.compose_package(owner, legacy)
            self.assertIn(legacy, self.catalog_by_id(kasir))
            self.assertEqual(self.rows("SELECT historical_price,subtotal FROM sale_item WHERE sale_id='histori-legacy-r01' AND catalog_id=?",
                                       (legacy,)), [(12000, 12000)])

    def test_deferred_fk_failure_rolls_back_catalog_and_composition(self):
        # Real deferred proof (AUD-06): SQLite triggers cannot be deferred,
        # so this isolated test DB rebuilds package_composition with
        # DEFERRABLE INITIALLY DEFERRED foreign keys (seed rows preserved).
        # The violating statement itself succeeds; the FK violation is only
        # detected at COMMIT, and the handler transaction must roll back
        # without ever sending an HTTP success.
        with site(self.db) as self._httpd:
            owner = self.login(self._httpd, "owner")
            kasir = self.login(self._httpd, "kasir")
            with closing(connect_validated(self.db)) as d:
                d.execute("PRAGMA foreign_keys=OFF")
                with d:
                    d.execute("ALTER TABLE package_composition RENAME TO pc_audit06_old")
                    d.execute(
                        "CREATE TABLE package_composition("
                        "package_id INTEGER NOT NULL REFERENCES catalog(id) DEFERRABLE INITIALLY DEFERRED,"
                        "component_id INTEGER NOT NULL REFERENCES catalog(id) DEFERRABLE INITIALLY DEFERRED,"
                        "quantity INTEGER NOT NULL CHECK(quantity>0),"
                        "PRIMARY KEY(package_id,component_id))"
                    )
                    d.execute("INSERT INTO package_composition SELECT * FROM pc_audit06_old")
                    d.execute("DROP TABLE pc_audit06_old")
            package = self.call(owner, "catalog", {
                "action": "add", "name": "Paket Tertunda", "category_id": 1, "price": 22000,
            })[1]["id"]
            before_catalog = self.rows("SELECT id,name,price,type,unit,branch_id,is_active,photo_ref FROM catalog ORDER BY id")
            before_composition = self.rows("SELECT package_id,component_id,quantity FROM package_composition ORDER BY package_id,component_id")
            # Mid-transaction the parent row disappears; because the FK is
            # deferred, DELETE succeeds and only COMMIT can fail.
            with closing(connect_validated(self.db)) as d, d:
                d.execute(
                    f"CREATE TRIGGER audit06_delete_parent AFTER INSERT ON package_composition "
                    f"WHEN NEW.package_id={int(package)} BEGIN DELETE FROM catalog WHERE id=NEW.package_id; END"
                )
            try:
                status, body, _ = self.call(owner, "package-composition", {
                    "action": "add", "package_id": package, "component_id": 5, "quantity": 8,
                })
                self.assertEqual(status, 503, body)
                self.assertEqual(
                    self.rows("SELECT id,name,price,type,unit,branch_id,is_active,photo_ref FROM catalog ORDER BY id"),
                    before_catalog)
                self.assertEqual(
                    self.rows("SELECT package_id,component_id,quantity FROM package_composition ORDER BY package_id,component_id"),
                    before_composition)
                self.assertNotIn(package, self.catalog_by_id(kasir))
            finally:
                with closing(connect_validated(self.db)) as d, d:
                    d.execute("DROP TRIGGER IF EXISTS audit06_delete_parent")
            # The same canonical composition succeeds once the parent stays.
            self.compose_package(owner, package)
            self.assertEqual(self.rows("SELECT is_active FROM catalog WHERE id=?", (package,)), [(0,)])

            before_catalog = self.rows("SELECT id,name,price,type,unit,branch_id,is_active,photo_ref FROM catalog ORDER BY id")
            before_composition = self.rows("SELECT package_id,component_id,quantity FROM package_composition ORDER BY package_id,component_id")
            # Catalog-add path: the AFTER INSERT trigger inserts a child row
            # referencing a missing component; the deferred FK only fails
            # at COMMIT, so the new catalog row must roll back too.
            with closing(connect_validated(self.db)) as d, d:
                d.execute(
                    "CREATE TRIGGER audit06_bad_child AFTER INSERT ON catalog "
                    "WHEN NEW.name='Paket Gagal Commit' BEGIN "
                    "INSERT INTO package_composition VALUES(NEW.id,999999,8); END"
                )
            try:
                status, body, _ = self.call(owner, "catalog", {
                    "action": "add", "name": "Paket Gagal Commit", "category_id": 1, "price": 22000,
                })
                self.assertEqual(status, 503, body)
                self.assertEqual(
                    self.rows("SELECT id,name,price,type,unit,branch_id,is_active,photo_ref FROM catalog ORDER BY id"),
                    before_catalog)
                self.assertEqual(
                    self.rows("SELECT package_id,component_id,quantity FROM package_composition ORDER BY package_id,component_id"),
                    before_composition)
                self.assertNotIn("Paket Gagal Commit", {r["name"] for r in self.catalog_by_id(owner).values()})
            finally:
                with closing(connect_validated(self.db)) as d, d:
                    d.execute("DROP TRIGGER IF EXISTS audit06_bad_child")
            status, body, _ = self.call(owner, "catalog", {
                "action": "add", "name": "Paket Gagal Commit", "category_id": 1, "price": 22000,
            })
            self.assertEqual(status, 200, body)

    def test_catalog_list_role_scoped(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            kasir = self.login(httpd, "kasir")
            owner = self.login(httpd, "owner")
            with closing(connect_validated(self.db)) as d, d:
                hidden = d.execute(
                    "insert into catalog(name,price,type,unit,branch_id,is_active) values(?,?,?,?,?,?)",
                    ("Nonaktif Uji", 1000, "eceran", "pcs", "PLAJU", 0),
                ).lastrowid
            # kasir sees only active & price>0
            s, body, _ = self.call(kasir, "catalog", {"action": "list"})
            self.assertEqual(s, 200, body)
            kasir_ids = {r["id"] for r in body["catalog"]}
            # owner sees all price>0 (including inactive if any)
            s2, body2, _ = self.call(owner, "catalog", {"action": "list"})
            self.assertEqual(s2, 200, body2)
            owner_ids = {r["id"] for r in body2["catalog"]}
            self.assertTrue(kasir_ids, "kasir harus melihat katalog aktif")
            self.assertNotIn(hidden, kasir_ids, "item nonaktif tidak boleh terlihat kasir")
            self.assertIn(hidden, owner_ids, "owner harus melihat seluruh harga>0")
            # Owner list intentionally includes internal shared stock id 5 (price 0)
            # for composition selection; all saleable rows still require price>0.
            self.assertTrue(all(r["price"] > 0 or r["id"] == 5 for r in body2["catalog"]))
            self.assertIn(5, owner_ids)

    def test_catalog_add_owner_only_and_validation(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            kasir = self.login(httpd, "kasir")
            owner = self.login(httpd, "owner")
            # kasir cannot add -> 403
            status, body, _ = self.call(kasir, "catalog", {"action": "add", "name": "X", "price": 1000, "type": "eceran", "unit": "pcs"})
            self.assertEqual(status, 403, body)
            # owner adds
            status, body, _ = self.call(owner, "catalog", {"action": "add", "name": "Es Teh", "category_id": 1, "price": 5000, "type": "eceran", "unit": "gelas", "stock_mode": "untracked"})
            self.assertEqual(status, 200, body)
            self.assertIsInstance(body["id"], int)
            # invalid prices/names rejected
            for bad in (
                {"action": "add", "name": "Y", "price": 0, "type": "eceran", "unit": "pcs", "stock_mode": "untracked"},
                {"action": "add", "name": "Y", "price": -5, "type": "eceran", "unit": "pcs", "stock_mode": "untracked"},
                {"action": "add", "name": "Y", "price": 1.5, "type": "eceran", "unit": "pcs", "stock_mode": "untracked"},
                {"action": "add", "name": "", "price": 1000, "type": "eceran", "unit": "pcs", "stock_mode": "untracked"},
                {"action": "add", "name": "Y", "price": 1000, "type": "unknown", "unit": "pcs", "stock_mode": "untracked"},
            ):
                st, _b, _ = self.call(owner, "catalog", bad)
                self.assertEqual(st, 400, bad)

    def test_catalog_update_owner_only(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            kasir = self.login(httpd, "kasir")
            owner = self.login(httpd, "owner")
            # find an existing product
            _, body, _ = self.call(owner, "catalog", {"action": "list"})
            pid = body["catalog"][0]["id"]
            # kasir cannot update -> 403
            status, _b, _ = self.call(kasir, "catalog", {"action": "update", "id": pid, "name": "Z", "price": 1, "is_active": 1})
            self.assertEqual(status, 403)
            # owner updates
            status, body, _ = self.call(owner, "catalog", {"action": "update", "id": pid, "name": "Updated", "price": 7000, "is_active": 1})
            self.assertEqual(status, 200, body)
            # nonexistent id -> 404
            status, _b, _ = self.call(owner, "catalog", {"action": "update", "id": 999999, "name": "X", "price": 1, "is_active": 1})
            self.assertEqual(status, 404)

    def test_catalog_duplicate_name_add_and_update(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            owner = self.login(httpd, "owner")
            kasir = self.login(httpd, "kasir")
            add_base = {
                "action": "add", "price": 22000, "type": "eceran", "unit": "pcs",
                "stock_mode": "untracked", "category_id": 1,
            }
            # Exact duplicate of seeded product (all catalog rows are checked).
            status, body, _ = self.call(owner, "catalog", {**add_base, "name": "Dimsum Mentai"})
            self.assertEqual(status, 409, body)
            self.assertEqual(body.get("code"), "DUPLICATE_PRODUCT_NAME")
            # Case and whitespace variants normalize to the same name.
            status, body, _ = self.call(owner, "catalog", {**add_base, "name": "  dImSuM   mEnTaI  "})
            self.assertEqual(status, 409, body)
            self.assertEqual(body.get("code"), "DUPLICATE_PRODUCT_NAME")
            # A unique product can still be added.
            status, body, _ = self.call(owner, "catalog", {**add_base, "name": "Produk Unik UAT"})
            self.assertEqual(status, 200, body)
            unique_id = body["id"]
            # Inactive products are included in duplicate checks.
            status, body, _ = self.call(owner, "catalog", {
                "action": "add", "name": "Paket Draft Unik", "price": 24000,
                "type": "paket", "category_id": 1,
            })
            self.assertEqual(status, 200, body)
            self.assertEqual(self.rows("SELECT is_active FROM catalog WHERE id=?", (body["id"],)), [(0,)])
            status, body, _ = self.call(owner, "catalog", {
                **add_base, "name": "  PAKET   DRAFT unik ",
            })
            self.assertEqual(status, 409, body)
            self.assertEqual(body.get("code"), "DUPLICATE_PRODUCT_NAME")
            # Renaming to another product's name is rejected.
            status, body, _ = self.call(owner, "catalog", {
                "action": "update", "id": unique_id, "name": "Dimsum Mentai Keju",
                "price": 22000, "is_active": 1, "stock_mode": "untracked", "category_id": 1,
            })
            self.assertEqual(status, 409, body)
            self.assertEqual(body.get("code"), "DUPLICATE_PRODUCT_NAME")
            # Editing without changing the normalized name remains allowed.
            status, body, _ = self.call(owner, "catalog", {
                "action": "update", "id": unique_id, "name": "  Produk   Unik UAT ",
                "price": 23000, "is_active": 1, "stock_mode": "untracked", "category_id": 1,
            })
            self.assertEqual(status, 200, body)
            self.assertEqual(
                self.rows("SELECT name,price FROM catalog WHERE id=?", (unique_id,)),
                [("Produk Unik UAT", 23000)],
            )
            # Duplicate name check does not hide the existing duplicate from owner/kasir views.
            self.assertIn(0, self.catalog_by_id(kasir))
            self.assertIn(0, self.catalog_by_id(owner))

    def test_catalog_rejects_eceran_shared_pool_and_hides_unsellable_shared_pool(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            owner = self.login(httpd, "owner")
            kasir = self.login(httpd, "kasir")
            # New eceran + shared_pool combination is rejected.
            status, body, _ = self.call(owner, "catalog", {
                "action": "add", "name": "Eceran Shared Invalid", "price": 12000,
                "type": "eceran", "unit": "pcs", "stock_mode": "shared_pool", "category_id": 1,
            })
            self.assertEqual(status, 400, body)
            self.assertEqual(body.get("code"), "INVALID_STOCK_MODE")
            # A new package without composition is an inactive draft and hidden from POS.
            status, body, _ = self.call(owner, "catalog", {
                "action": "add", "name": "Paket Draft Shared", "price": 24000,
                "type": "paket", "category_id": 1,
            })
            self.assertEqual(status, 200, body)
            draft_id = body["id"]
            self.assertNotIn(draft_id, self.catalog_by_id(kasir))
            # Legacy active eceran/shared_pool row without composition must also be hidden
            # from cashier/POS and fail closed in inventory.
            with closing(connect_validated(self.db)) as d, d:
                raw_legacy_id = d.execute(
                    "INSERT INTO catalog(name,price,type,unit,branch_id,is_active,stock_mode,category_id) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    ("Legacy Eceran Shared", 12000, "eceran", "pcs", "PLAJU", 1, "shared_pool", 1),
                ).lastrowid
                assert raw_legacy_id is not None
                legacy_id = int(raw_legacy_id)
            self.assertNotIn(legacy_id, self.catalog_by_id(kasir))
            self.assertIn(legacy_id, self.catalog_by_id(owner))
            from . import inventory
            with closing(connect_validated(self.db)) as d:
                requirements, invalid, component_ids = inventory.expand_sale_requirements(
                    d, [{"catalog_id": legacy_id, "qty": 1}]
                )
                self.assertEqual(requirements, {})
                self.assertIn((legacy_id, "paket tanpa komposisi"), invalid)
                self.assertEqual(component_ids, set())
                self.assertEqual(inventory.shared_pool_available(d, legacy_id), 0)
                legacy_row = next(r for r in inventory.inventory_rows(d) if r["catalog_id"] == legacy_id)
                self.assertFalse(legacy_row["can_sell"])
            # Changing an existing eceran product to shared_pool is rejected.
            status, body, _ = self.call(owner, "catalog", {
                "action": "add", "name": "Eceran Tetap Valid", "price": 12000,
                "type": "eceran", "unit": "pcs", "stock_mode": "untracked", "category_id": 1,
            })
            self.assertEqual(status, 200, body)
            eceran_id = body["id"]
            status, body, _ = self.call(owner, "catalog", {
                "action": "update", "id": eceran_id, "name": "Eceran Tetap Valid",
                "price": 12000, "is_active": 1, "stock_mode": "shared_pool", "category_id": 1,
            })
            self.assertEqual(status, 400, body)
            self.assertEqual(body.get("code"), "INVALID_STOCK_MODE")
            self.assertEqual(
                self.rows("SELECT stock_mode FROM catalog WHERE id=?", (eceran_id,)),
                [("untracked",)],
            )

    def test_catalog_update_type_unit_and_history_guard(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            owner = self.login(httpd, "owner")
            kasir = self.login(httpd, "kasir")
            add = {
                "action": "add", "price": 10000, "type": "eceran", "unit": "pcs",
                "stock_mode": "untracked", "category_id": 1,
            }
            status, body, _ = self.call(owner, "catalog", {**add, "name": "Produk Tipe Unit"})
            self.assertEqual(status, 200, body)
            editable_id = body["id"]

            status, body, _ = self.call(owner, "catalog", {
                "action": "update", "id": editable_id, "name": "Produk Tipe Unit",
                "price": 10000, "is_active": 1, "stock_mode": "untracked",
                "category_id": 1, "type": "eceran", "unit": "kotak",
            })
            self.assertEqual(status, 200, body)
            self.assertEqual(self.rows("SELECT type,unit FROM catalog WHERE id=?", (editable_id,)), [("eceran", "kotak")])

            # A no-history product can be converted to an inactive package draft.
            status, body, _ = self.call(owner, "catalog", {
                "action": "update", "id": editable_id, "name": "Produk Tipe Unit",
                "price": 10000, "is_active": 0, "stock_mode": None,
                "category_id": 1, "type": "paket", "unit": "box",
            })
            self.assertEqual(status, 200, body)
            self.assertEqual(self.rows("SELECT type,unit,is_active,stock_mode FROM catalog WHERE id=?", (editable_id,)),
                             [("paket", "box", 0, None)])

            # Historical products reject type/unit changes even when the name and
            # status stay the same, preserving sale semantics and stock basis.
            status, body, _ = self.call(owner, "catalog", {**add, "name": "Produk Histori Tipe Unit"})
            self.assertEqual(status, 200, body)
            historical_id = body["id"]
            with closing(connect_validated(self.db)) as d, d:
                duty_id = d.execute(
                    "INSERT INTO duty(user,slot,branch_id,sys_open,phys_open,float_cash) VALUES('kasir','Pagi','PLAJU',75,75,0)"
                ).lastrowid
                d.execute(
                    "INSERT INTO sale(id,menu,qty,method,received,duty_id,seller,payment_method,cash_amount,qr_amount) "
                    "VALUES(?,0,1,'Tunai',?,?,'kasir','Tunai',?,0)",
                    ("histori-type-unit", 10000, duty_id, 10000),
                )
                d.execute(
                    "INSERT INTO sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) "
                    "VALUES(?,?,1,10000,10000)",
                    ("histori-type-unit", historical_id),
                )
            status, body, _ = self.call(owner, "catalog", {
                "action": "update", "id": historical_id, "name": "Produk Histori Tipe Unit",
                "price": 10000, "is_active": 1, "stock_mode": "untracked",
                "category_id": 1, "type": "eceran", "unit": "kotak",
            })
            self.assertEqual(status, 400, body)
            self.assertEqual(self.rows("SELECT type,unit,is_active FROM catalog WHERE id=?", (historical_id,)),
                             [("eceran", "pcs", 1)])
            # Kasir cannot toggle activation either.
            status, body, _ = self.call(kasir, "catalog", {
                "action": "update", "id": historical_id, "name": "Produk Histori Tipe Unit",
                "price": 10000, "is_active": 0, "stock_mode": "untracked",
                "category_id": 1, "type": "eceran", "unit": "pcs",
            })
            self.assertEqual(status, 403, body)

    def test_catalog_activates_legacy_eceran_shared_pool_rejected(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            owner = self.login(httpd, "owner")
            kasir = self.login(httpd, "kasir")
            with closing(connect_validated(self.db)) as d, d:
                raw_legacy_id = d.execute(
                    "INSERT INTO catalog(name,price,type,unit,branch_id,is_active,stock_mode,category_id) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    ("Legacy Eceran Shared UI", 12000, "eceran", "pcs", "PLAJU", 0, "shared_pool", 1),
                ).lastrowid
                assert raw_legacy_id is not None
            legacy_id = int(raw_legacy_id)
            # Reactivating the legacy invalid combination is rejected atomically.
            status, body, _ = self.call(owner, "catalog", {
                "action": "update", "id": legacy_id, "name": "Legacy Eceran Shared UI",
                "price": 12000, "is_active": 1, "stock_mode": "shared_pool",
                "category_id": 1, "type": "eceran", "unit": "pcs",
            })
            self.assertEqual(status, 400, body)
            self.assertEqual(body.get("code"), "INVALID_STOCK_MODE")
            self.assertEqual(self.rows("SELECT is_active FROM catalog WHERE id=?", (legacy_id,)), [(0,)])
            # Editing/deactivating the inactive legacy row without activation stays allowed.
            status, body, _ = self.call(owner, "catalog", {
                "action": "update", "id": legacy_id, "name": "Legacy Eceran Shared UI",
                "price": 12000, "is_active": 0, "stock_mode": "shared_pool",
                "category_id": 1, "type": "eceran", "unit": "pcs",
            })
            self.assertEqual(status, 200, body)
            self.assertNotIn(legacy_id, self.catalog_by_id(kasir))

    def test_package_composition_add_owner_only_and_duplicate(self):
        # Revised per AUD-05: package->package composition is unsupported; only
        # the internal shared-stock component (id 5, qty 8) is valid. The old
        # assertion expecting pkg1->comp2 to succeed contradicted BR-STOCK-001.
        with site(self.db) as httpd:
            self._httpd = httpd
            kasir = self.login(httpd, "kasir")
            owner = self.login(httpd, "owner")
            # kasir cannot add composition -> 403
            status, body, _ = self.call(kasir, "package-composition", {"action": "add", "package_id": 1, "component_id": 5, "quantity": 8})
            self.assertEqual(status, 403, body)
            # owner: nested package component rejected
            status, body, _ = self.call(owner, "package-composition", {"action": "add", "package_id": 1, "component_id": 2, "quantity": 8})
            self.assertEqual(status, 400, body)
            # seed duplicate (1 -> 5 x8) -> 409
            status2, body2, _ = self.call(owner, "package-composition", {"action": "add", "package_id": 1, "component_id": 5, "quantity": 8})
            self.assertEqual(status2, 409, body2)
            # invalid qty -> 400
            status3, _b, _ = self.call(owner, "package-composition", {"action": "add", "package_id": 1, "component_id": 5, "quantity": 0})
            self.assertEqual(status3, 400)
            # list includes seed composition (all roles read)
            s, body3, _ = self.call(kasir, "package-composition", {"action": "list"})
            self.assertEqual(s, 200)
            self.assertTrue(any(r["package_id"] == 1 and r["component_id"] == 5 and r["quantity"] == 8 for r in body3["package_composition"]))

    def test_stock_movement_list_authenticated(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            auth = self.login(httpd, "kasir")
            s, body, _ = self.call(auth, "stock-movement", {})
            self.assertEqual(s, 200, body)
            self.assertIsInstance(body["stock_movement"], list)
            # limit validation
            s2, _b, _ = self.call(auth, "stock-movement", {"limit": 0})
            self.assertEqual(s2, 400)
            s3, _b, _ = self.call(auth, "stock-movement", {"limit": 5000})
            self.assertEqual(s3, 400)

    def test_stock_discrepancy_list_owner_only(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            kasir = self.login(httpd, "kasir")
            owner = self.login(httpd, "owner")
            # kasir cannot list discrepancies -> 403
            status, body, _ = self.call(kasir, "stock-discrepancy", {"action": "list"})
            self.assertEqual(status, 403, body)
            # owner can list (may be empty)
            status2, body2, _ = self.call(owner, "stock-discrepancy", {"action": "list"})
            self.assertEqual(status2, 200, body2)
            self.assertIsInstance(body2["discrepancies"], list)

    def test_catalog_protects_shared_stock_and_branch(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            owner = self.login(httpd, "owner")
            kasir = self.login(httpd, "kasir")
            s, body, _ = self.call(owner, "catalog", {"action": "list"})
            owner_ids = {r["id"] for r in body["catalog"]}
            self.assertIn(5, owner_ids, "owner list must include shared stock id 5 for composition selection")
            s2, body2, _ = self.call(kasir, "catalog", {"action": "list"})
            self.assertNotIn(5, {r["id"] for r in body2["catalog"]})
            # update shared stock -> rejected
            st, bd, _ = self.call(owner, "catalog", {"action": "update", "id": 5, "name": "Stok Gabungan Dimsum", "price": 1000, "is_active": 1})
            self.assertEqual(st, 400, bd)
            # add with non-PLAJU branch -> 400
            st2, bd2, _ = self.call(owner, "catalog", {"action": "add", "name": "Produk Cabang Lain", "price": 1000, "type": "eceran", "unit": "pcs", "branch_id": "LAIN"})
            self.assertEqual(st2, 400, bd2)
            # oversized price -> clean 400
            st3, bd3, _ = self.call(owner, "catalog", {"action": "add", "name": "Produk Besar", "price": 2**53, "type": "eceran", "unit": "pcs"})
            self.assertEqual(st3, 400, bd3)

    def test_package_composition_shared_stock_rules(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            owner = self.login(httpd, "owner")
            kasir = self.login(httpd, "kasir")
            # package->package nested composition rejected (domain: only shared stock id 5)
            st, bd, _ = self.call(owner, "package-composition", {"action": "add", "package_id": 1, "component_id": 2, "quantity": 8})
            self.assertEqual(st, 400, bd)
            # self-reference rejected
            st2, bd2, _ = self.call(owner, "package-composition", {"action": "add", "package_id": 1, "component_id": 1, "quantity": 8})
            self.assertEqual(st2, 400, bd2)
            # nonexistent package rejected (id 0 accepted as existing -> duplicate seed 409, not 400)
            st3, bd3, _ = self.call(owner, "package-composition", {"action": "add", "package_id": 0, "component_id": 5, "quantity": 8})
            self.assertEqual(st3, 409, bd3)
            st4, bd4, _ = self.call(owner, "package-composition", {"action": "add", "package_id": 999999, "component_id": 5, "quantity": 8})
            self.assertEqual(st4, 400, bd4)
            # wrong quantity for shared stock -> 400 (baseline is 8)
            st5, bd5, _ = self.call(owner, "catalog", {"action": "add", "name": "Paket Uji Baru", "category_id": 1, "price": 30000, "type": "paket", "unit": "pcs"})
            self.assertEqual(st5, 200, bd5)
            new_pkg = bd5["id"]
            st6, bd6, _ = self.call(owner, "package-composition", {"action": "add", "package_id": new_pkg, "component_id": 5, "quantity": 7})
            self.assertEqual(st6, 400, bd6)
            st7, bd7, _ = self.call(owner, "package-composition", {"action": "add", "package_id": new_pkg, "component_id": 5, "quantity": 8})
            self.assertEqual(st7, 200, bd7)
            st8, bd8, _ = self.call(owner, "package-composition", {"action": "add", "package_id": new_pkg, "component_id": 5, "quantity": 8})
            self.assertEqual(st8, 409, bd8)
            # kasir still forbidden
            st9, bd9, _ = self.call(kasir, "package-composition", {"action": "add", "package_id": new_pkg, "component_id": 5, "quantity": 8})
            self.assertEqual(st9, 403, bd9)

    def test_catalog_mutation_failure_rolls_back_without_success(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            owner = self.login(httpd, "owner")
            with closing(connect_validated(self.db)) as d, d:
                d.execute("CREATE TRIGGER fail_catalog_add BEFORE INSERT ON catalog WHEN NEW.name='Gagal Uji' BEGIN SELECT RAISE(ABORT,'injected failure'); END")
            st, bd, _ = self.call(owner, "catalog", {"action": "add", "name": "Gagal Uji", "category_id": 1, "price": 1000, "type": "eceran", "unit": "pcs", "stock_mode": "untracked"})
            self.assertEqual(st, 503, bd)
            with closing(connect_validated(self.db)) as d:
                n = d.execute("select count(*) from catalog where name='Gagal Uji'").fetchone()[0]
                self.assertEqual(n, 0)
