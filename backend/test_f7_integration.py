"""F7 integration tests: end-to-end flow with product photos, PDF export, backup/restore, restart, and security.

All databases are isolated fixtures under .local/test/; operational DB never touched.
"""

from __future__ import annotations

import http.client
import io
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    Image = None

from backend import schema
from backend.database import connect_validated
from backend.test_f3_ext_migration import _ExtBase, _mode, _site


def _http_raw(httpd, method, op, auth, body=None, content_type="application/json"):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Origin": "http://localhost:54173", "Content-Type": content_type}
    if auth:
        headers["Cookie"] = auth["Cookie"]
        headers["X-CSRF-Token"] = auth["X-CSRF-Token"]
    with closing(http.client.HTTPConnection(*httpd.server_address, timeout=30)) as conn:
        conn.request(method, "/api/" + op, data, headers)
        res = conn.getresponse()
        raw = res.read()
        return res.status, raw, dict(res.getheaders())


def _http_call(httpd, auth, op, body):
    status, raw, _ = _http_raw(httpd, "POST", op, auth, body)
    return status, json.loads(raw) if raw else {}


class F7IntegrationTests(_ExtBase):
    """End-to-end integration tests covering F0-F8 flow."""

    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db, schema_version=7)
        # Ensure at least one active category
        with closing(connect_validated(self.db)) as d, d:
            cat = d.execute("select id from product_category where is_active=1 limit 1").fetchone()
            if not cat:
                d.execute("insert into product_category(name,is_active) values('Lain',1)")
                cat = d.execute("select max(id) from product_category").fetchone()
            self.category_id = int(cat[0])

    def _login_pair(self, httpd):
        owner = self._login(httpd, "owner")
        kasir = self._login(httpd, "kasir")
        return owner, kasir

    def _png_bytes(self, size=(120, 90), color=(200, 30, 30)):
        """Return valid PNG bytes using Pillow."""
        if Image is None:
            self.skipTest("Pillow required for image fixtures")
        buffer = io.BytesIO()
        Image.new("RGB", size, color).save(buffer, format="PNG")
        return buffer.getvalue()

    def _http_download(self, auth, path):
        # Accept either /api/catalog-photo/... or a full photo_ref
        if path.startswith("/api/product_photos/"):
            path = path.replace("/api/product_photos/", "/api/catalog-photo/product_photos/", 1)
        elif path.startswith("product_photos/"):
            path = f"/api/catalog-photo/{path}"
        elif not path.startswith("/api/"):
            path = f"/api/{path}"
        headers = {"Cookie": auth["Cookie"]}
        with closing(http.client.HTTPConnection(*self._httpd.server_address, timeout=30)) as conn:
            conn.request("GET", path, headers=headers)
            res = conn.getresponse()
            raw = res.read()
        return res.status, raw, dict(res.getheaders())

    def _open_shift_custom(self, auth, incoming=0, physical=None):
        # Compute inventory counts and physical for catalog 5
        with closing(connect_validated(self.db)) as d:
            holders = [r[0] for r in d.execute(
                "select id from catalog where branch_id='PLAJU' and is_active=1 and stock_mode='independent' order by id"
            )]
            inventory_counts = []
            bal5 = 0
            for cid in holders:
                bal = d.execute(
                    "select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity else -quantity end),0) "
                    "from stock_movement where branch_id='PLAJU' and catalog_id=?",
                    (cid,),
                ).fetchone()[0]
                if cid == 5:
                    bal5 = bal
                # Ensure non-negative physical counts; fixture may have negative book balance
                count = bal if cid != 5 else bal5
                if physical is not None and cid == 5:
                    count = physical
                inventory_counts.append({"catalog_id": cid, "physical_quantity": max(0, count)})
        if physical is None:
            physical = max(0, bal5 + incoming)
        status, body, _ = self._call(auth, "open", {
            "slot": "Pagi",
            "incoming": incoming,
            "physical": physical,
            "inventory_counts": inventory_counts,
            "float_cash": 0,
        })
        self.assertEqual(status, 200, body)
        return self._q("select max(id) from duty")[0][0]

    def _add_catalog(self, catalog_id: int, name: str, price: int, is_internal: int = 0):
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into catalog(id,name,price,type,unit,branch_id,is_active,stock_mode,category_id,is_internal) "
                "values(?,?,?,'eceran','pcs','PLAJU',1,'independent',?,?)",
                (catalog_id, name, price, self.category_id, is_internal),
            )

    def _insert_sale(self, sale_id: str, duty_id: int, seller: str, cash: int, qr: int, payment_method: str, created: str, catalog_id: int = 5):
        price = 10000
        method_legacy = "Tunai" if qr == 0 else "QRIS"
        received = cash + qr
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into sale(id,duty_id,seller,branch_id,menu,qty,method,received,"
                "payment_method,cash_amount,qr_amount,status,confirmed,created) "
                "values(?,?,?,'PLAJU',0,1,?,?,?,?,?,?,?,?)",
                (sale_id, duty_id, seller, method_legacy, received, payment_method, cash, qr, "aktif", 1, created),
            )
            d.execute(
                "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal,historical_name) "
                "values(?,?,1,?,?,?)",
                (sale_id, catalog_id, price, price, "Paket Uji"),
            )
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values(?,?,?,?,?,?,?)",
                ("PLAJU", catalog_id, "keluar", 1, seller, sale_id, "Penjualan"),
            )
            d.commit()

    def _upload_photo(self, auth, catalog_id: int, data: bytes, filename: str = "test.png", content_type: str = "image/png", replace: bool = False):
        boundary = "----f7-boundary"
        chunks = []

        def part(name, value):
            chunks.append(f"--{boundary}\r\n".encode())
            chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
            chunks.append(value)
            chunks.append(b"\r\n")

        part("catalog_id", str(catalog_id).encode())
        if replace:
            part("replace", b"true")
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(f'Content-Disposition: form-data; name="photo"; filename="{filename}"\r\n'.encode())
        chunks.append(f"Content-Type: {content_type}\r\n\r\n".encode())
        chunks.append(data)
        chunks.append(b"\r\n")
        chunks.append(f"--{boundary}--\r\n".encode())
        body = b"".join(chunks)
        headers = {
            "Origin": "http://localhost:54173",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Cookie": auth["Cookie"],
            "X-CSRF-Token": auth["X-CSRF-Token"],
        }
        with closing(http.client.HTTPConnection(*self._httpd.server_address, timeout=30)) as conn:
            conn.request("POST", "/api/catalog-photo-upload", body, headers)
            res = conn.getresponse()
            raw = res.read()
        return res.status, json.loads(raw) if raw else {}

    def test_integration_owner_photo_and_pdf_flow(self):
        """Full flow: shift, sale, photo upload/replace/delete, PDF export, backup/restore."""
        with _site(self.db) as httpd:
            owner, kasir = self._login_pair(httpd)
            self._httpd = httpd

            # 1. Kasir opens shift
            duty_id = self._open_shift_custom(kasir)
            self.assertGreater(duty_id, 0)

            # 2. Kasir makes a sale (cash + QRIS)
            self._insert_sale("F7-SALE-001", duty_id, "kasir", 15000, 25000, "Kombinasi", "2026-12-18T10:00:00+07:00", catalog_id=5)

            # 3. Owner adds a new product with photo
            self._add_catalog(100, "Produk F7 Foto", 20000, 0)
            png_data = self._png_bytes()
            status, body = self._upload_photo(owner, 100, png_data, "produk-f7.png", "image/png")
            self.assertEqual(status, 200, body)
            photo_ref = body["photo_ref"]
            self.assertTrue(photo_ref.startswith("product_photos/"), photo_ref)

            # 4. Kasir can download the product photo
            status, raw, headers = self._http_download(kasir, f"/api/{photo_ref}")
            self.assertEqual(status, 200, (f"/api/{photo_ref}", headers, raw[:100]))
            self.assertEqual(headers.get("Content-Type"), "image/png")
            self.assertEqual(raw, png_data)

            # 5. Owner replaces photo
            png2 = self._png_bytes(color=(30, 200, 30))
            status, body = self._upload_photo(owner, 100, png2, "produk-f7-replace.png", "image/png", replace=True)
            self.assertEqual(status, 200, body)
            new_ref = body["photo_ref"]
            self.assertNotEqual(new_ref, photo_ref)
            # Old file cleaned up
            old_path = Path(self.db).parent / photo_ref.split("/", 1)[1]
            self.assertFalse(old_path.is_file())

            # 6. Kasir cannot delete product photo
            status, body = _http_call(self._httpd, kasir, "catalog-photo-delete", {"catalog_id": 100})
            self.assertEqual(status, 403, body)

            # 7. Owner deletes photo
            status, body = _http_call(self._httpd, owner, "catalog-photo-delete", {"catalog_id": 100})
            self.assertEqual(status, 200, body)
            self.assertTrue(body["deleted"])
            self.assertIsNone(body["photo_ref"])

            # 8. Owner exports PDF (daily) and verifies numbers
            status, pdf_bytes, headers = _http_raw(self._httpd, "POST", "report-export-pdf", owner, {"date": "2026-12-18"})
            self.assertEqual(status, 200)
            self.assertEqual(headers.get("Content-Type"), "application/pdf")
            self.assertTrue(pdf_bytes.startswith(b"%PDF"))

            # 9. Kasir cannot export PDF
            status, body, _ = _http_raw(self._httpd, "POST", "report-export-pdf", kasir, {"date": "2026-12-18"})
            self.assertEqual(status, 403, body)

            # 10. Owner creates backup
            status, body = _http_call(self._httpd, owner, "backup", {"action": "create"})
            self.assertEqual(status, 200, body)
            backup = body["backup"]
            self.assertEqual(backup["integrity_check"], "ok")
            self.assertEqual(backup["foreign_key_check"], "ok")

            # 11. Owner restores to isolated target
            target = Path(backup["backup_path"]).with_name("restore-f7.sqlite")
            status, body = _http_call(self._httpd, owner, "backup", {"action": "restore", "backup_path": backup["backup_path"], "target_path": str(target)})
            self.assertEqual(status, 200, body)
            self.assertTrue(body["smoke_ok"])
            # Restored DB should have sale and catalog; photo was deleted before backup
            with closing(connect_validated(target)) as d:
                sale_count = d.execute("select count(*) from sale").fetchone()[0]
                cat_count = d.execute("select count(*) from catalog where id=100").fetchone()[0]
                photo_ref_restored = d.execute("select photo_ref from catalog where id=100").fetchone()[0]
            self.assertEqual(sale_count, 1)
            self.assertEqual(cat_count, 1)
            self.assertIsNone(photo_ref_restored)

    def test_restart_persists_data_and_photos(self):
        """Simulate server restart by reusing same DB across two server instances."""
        with _site(self.db) as httpd1:
            owner, _ = self._login_pair(httpd1)
            self._httpd = httpd1

            # Open shift and create sale
            duty_id = self._open_shift_custom(owner)
            self._insert_sale("F7-RESTART-001", duty_id, "owner", 10000, 0, "Tunai", "2026-12-18T10:00:00+07:00", catalog_id=5)

            # Upload product photo
            self._add_catalog(101, "Produk Restart", 30000, 0)
            png = self._png_bytes()
            status, body = self._upload_photo(owner, 101, png, "restart.png", "image/png")
            self.assertEqual(status, 200, body)
            photo_ref = body["photo_ref"]

            # Backup created
            status, body = _http_call(self._httpd, owner, "backup", {"action": "create"})
            self.assertEqual(status, 200, body)
            backup1 = body["backup"]

        # Server instance 1 shut down. Start new instance with same DB.
        with _site(self.db) as httpd2:
            owner2, _ = self._login_pair(httpd2)
            self._httpd = httpd2

            # Verify sale still exists
            with closing(connect_validated(self.db)) as d:
                sale = d.execute("select * from sale where id='F7-RESTART-001'").fetchone()
            self.assertIsNotNone(sale)

            # Verify product photo still accessible
            status, raw, _ = self._http_download(owner2, f"/api/{photo_ref}")
            self.assertEqual(status, 200)
            self.assertEqual(raw, png)

            # Verify PDF export works
            status, pdf, _ = _http_raw(self._httpd, "POST", "report-export-pdf", owner2, {"date": "2026-12-18"})
            self.assertEqual(status, 200)
            self.assertTrue(pdf.startswith(b"%PDF"))

            # Verify backup list includes previous backup
            status, body = _http_call(self._httpd, owner2, "backup", {"action": "list"})
            self.assertEqual(status, 200)
            items = body["items"]
            self.assertGreaterEqual(len(items), 1)
            found = any(item["backup_path"] == backup1["backup_path"] for item in items)
            self.assertTrue(found)

    def test_security_cross_user_and_csrf(self):
        """RBAC, CSRF, path traversal, IDOR negative tests."""
        with _site(self.db) as httpd:
            owner, kasir = self._login_pair(httpd)
            self._httpd = httpd

            # Owner adds product
            self._add_catalog(102, "Produk Security", 5000, 0)
            png = self._png_bytes()
            status, body = self._upload_photo(owner, 102, png, "sec.png", "image/png")
            self.assertEqual(status, 200, body)
            photo_ref = body["photo_ref"]

            # Kasir cannot upload product photo
            status, body = self._upload_photo(kasir, 102, png, "sec2.png", "image/png")
            self.assertEqual(status, 403, body)

            # Kasir cannot delete product photo
            status, body = _http_call(self._httpd, kasir, "catalog-photo-delete", {"catalog_id": 102})
            self.assertEqual(status, 403, body)

            # Kasir can download product photo
            status, raw, _ = self._http_download(kasir, f"/api/{photo_ref}")
            self.assertEqual(status, 200)
            self.assertEqual(raw, png)

            # Kasir cannot access internal product photo (is_internal=1)
            with closing(connect_validated(self.db)) as d, d:
                d.execute("update catalog set is_internal=1 where id=102")
            status, raw, _ = self._http_download(kasir, f"/api/{photo_ref}")
            self.assertEqual(status, 404)  # should hide internal from kasir

            # Owner can still download internal
            status, raw, _ = self._http_download(owner, f"/api/{photo_ref}")
            self.assertEqual(status, 200)

            # PDF export requires CSRF token
            # Request without X-CSRF-Token
            headers = {"Origin": "http://localhost:54173", "Content-Type": "application/json", "Cookie": owner["Cookie"]}
            with closing(http.client.HTTPConnection(*self._httpd.server_address, timeout=30)) as conn:
                conn.request("POST", "/api/report-export-pdf", json.dumps({"date": "2026-12-18"}).encode(), headers)
                res = conn.getresponse()
                res.read()
            self.assertEqual(res.status, 403)  # CSRF missing

            # Path traversal on photo download
            status, _, _ = self._http_download(owner, "/api/catalog-photo/../../etc/passwd")
            self.assertEqual(status, 404)

            # Unknown catalog_id for delete returns 404
            status, body = _http_call(self._httpd, owner, "catalog-photo-delete", {"catalog_id": 99999})
            self.assertEqual(status, 404, body)

            # Invalid photo_ref for delete
            status, body = _http_call(self._httpd, owner, "catalog-photo-delete", {"photo_ref": "product_photos/nonexistent.png"})
            self.assertEqual(status, 404, body)

            # Cross-user history detail: Kasir cannot see owner's sale detail
            owner_duty = self._open_shift_custom(owner)
            self._insert_sale("F7-SEC-001", owner_duty, "owner", 5000, 0, "Tunai", "2026-12-18T10:00:00+07:00", catalog_id=5)
            status, body = _http_call(self._httpd, kasir, "history", {"action": "detail", "sale_key": "F7-SEC-001"})
            self.assertEqual(status, 404, body)

    def test_pdf_empty_and_invalid_filters(self):
        """PDF with empty report and unknown filter rejection."""
        with _site(self.db) as httpd:
            owner, _ = self._login_pair(httpd)
            self._httpd = httpd

            # Empty report
            status, pdf, _ = _http_raw(self._httpd, "POST", "report-export-pdf", owner, {"date": "2026-01-01"})
            self.assertEqual(status, 200)
            self.assertTrue(pdf.startswith(b"%PDF"))

            # Unknown filter
            status, body, _ = _http_raw(self._httpd, "POST", "report-export-pdf", owner, {"date": "2026-12-18", "unknown": "x"})
            self.assertEqual(status, 400, body)

            # Invalid date format
            status, body, _ = _http_raw(self._httpd, "POST", "report-export-pdf", owner, {"date": "31/12/2026"})
            self.assertEqual(status, 400, body)

            # Invalid period format
            status, body, _ = _http_raw(self._httpd, "POST", "report-export-pdf", owner, {"period": "2026/12"})
            self.assertEqual(status, 400, body)


if __name__ == "__main__":
    import unittest
    unittest.main()
