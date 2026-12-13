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


class CatalogInventoryTests(unittest.TestCase):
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
            {"user": user, "password": user + "_pass_test_fixture_2026"},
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
            self.assertTrue(all(r["price"] > 0 for r in body2["catalog"]))

    def test_catalog_add_owner_only_and_validation(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            kasir = self.login(httpd, "kasir")
            owner = self.login(httpd, "owner")
            # kasir cannot add -> 403
            status, body, _ = self.call(kasir, "catalog", {"action": "add", "name": "X", "price": 1000, "type": "eceran", "unit": "pcs"})
            self.assertEqual(status, 403, body)
            # owner adds
            status, body, _ = self.call(owner, "catalog", {"action": "add", "name": "Es Teh", "price": 5000, "type": "eceran", "unit": "gelas"})
            self.assertEqual(status, 200, body)
            self.assertIsInstance(body["id"], int)
            # invalid prices/names rejected
            for bad in (
                {"action": "add", "name": "Y", "price": 0, "type": "eceran", "unit": "pcs"},
                {"action": "add", "name": "Y", "price": -5, "type": "eceran", "unit": "pcs"},
                {"action": "add", "name": "Y", "price": 1.5, "type": "eceran", "unit": "pcs"},
                {"action": "add", "name": "", "price": 1000, "type": "eceran", "unit": "pcs"},
                {"action": "add", "name": "Y", "price": 1000, "type": "unknown", "unit": "pcs"},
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

    def test_package_composition_add_owner_only_and_duplicate(self):
        with site(self.db) as httpd:
            self._httpd = httpd
            kasir = self.login(httpd, "kasir")
            owner = self.login(httpd, "owner")
            # kasir cannot add composition -> 403
            status, body, _ = self.call(kasir, "package-composition", {"action": "add", "package_id": 1, "component_id": 2, "quantity": 8})
            self.assertEqual(status, 403, body)
            # owner adds
            status, body, _ = self.call(owner, "package-composition", {"action": "add", "package_id": 1, "component_id": 2, "quantity": 8})
            self.assertEqual(status, 200, body)
            # duplicate -> 409
            status2, body2, _ = self.call(owner, "package-composition", {"action": "add", "package_id": 1, "component_id": 2, "quantity": 8})
            self.assertEqual(status2, 409, body2)
            # invalid qty -> 400
            status3, _b, _ = self.call(owner, "package-composition", {"action": "add", "package_id": 1, "component_id": 3, "quantity": 0})
            self.assertEqual(status3, 400)
            # list includes it (all roles read)
            s, body3, _ = self.call(kasir, "package-composition", {"action": "list"})
            self.assertEqual(s, 200)
            self.assertTrue(any(r["package_id"] == 1 and r["component_id"] == 2 for r in body3["package_composition"]))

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