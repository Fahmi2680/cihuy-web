"""F8 product photo and PDF export API tests.

All databases are isolated under .local/test/; the operational database is
never touched. Fixtures use Pillow to create valid JPEG/PNG/WebP images.
"""

from contextlib import closing, contextmanager
import io
import json
import sqlite3
import threading
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from backend import schema
from backend.database import DEFAULT_TEST_DIR, connect_validated
from backend.test_f3_ext_migration import (
    ORIGIN,
    ExtMigrationTests,
    _ExtBase,
    _get_cookie,
    _http_req,
    _mode,
    _site,
)

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None


def _image_bytes(fmt: str, size=(120, 90), color=(200, 30, 30)) -> bytes:
    assert Image is not None
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format=fmt)
    return buffer.getvalue()


def _multipart(fields: dict[str, str], filename: str, data: bytes, content_type: str) -> tuple[bytes, str]:
    boundary = "----f8-boundary-20261218"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        chunks.append(str(value).encode())
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}\r\n".encode())
    chunks.append(
        f'Content-Disposition: form-data; name="photo"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode()
    )
    chunks.append(data)
    chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), boundary


def _http_upload(httpd, auth, catalog_id: int, filename: str, data: bytes, content_type: str, replace: bool = False):
    fields = {"catalog_id": str(catalog_id)}
    if replace:
        fields["replace"] = "true"
    body, boundary = _multipart(fields, filename, data, content_type)
    headers = {
        "Origin": ORIGIN,
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Cookie": auth["Cookie"],
        "X-CSRF-Token": auth["X-CSRF-Token"],
    }
    import http.client
    from contextlib import closing

    with closing(http.client.HTTPConnection(*httpd.server_address, timeout=20)) as conn:
        conn.request("POST", "/api/catalog-photo-upload", body, headers)
        res = conn.getresponse()
        raw = res.read()
    return res.status, json.loads(raw) if raw else {}, res.getheader("Set-Cookie") or ""


def _http_get(httpd, auth, path: str):
    import http.client
    from contextlib import closing

    headers = {"Cookie": auth["Cookie"]}
    with closing(http.client.HTTPConnection(*httpd.server_address, timeout=20)) as conn:
        conn.request("GET", path, headers=headers)
        res = conn.getresponse()
        raw = res.read()
        return res.status, raw, dict(res.getheaders())


def _http_raw(httpd, method, op, auth, body=None, content_type="application/json"):
    import http.client
    from contextlib import closing

    data = None if body is None else json.dumps(body).encode()
    headers = {"Origin": ORIGIN, "Content-Type": content_type}
    if auth:
        headers["Cookie"] = auth["Cookie"]
        headers["X-CSRF-Token"] = auth["X-CSRF-Token"]
    with closing(http.client.HTTPConnection(*httpd.server_address, timeout=30)) as conn:
        conn.request(method, "/api/" + op, data, headers)
        res = conn.getresponse()
        raw = res.read()
        return res.status, raw, dict(res.getheaders())


class F8ApiTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db)
        category = self._q("select id from product_category where is_active=1 limit 1")[0]
        if category is None:
            with closing(connect_validated(self.db)) as d, d:
                d.execute("insert into product_category(name,is_active) values('Lain',1)")
                category_id = int(d.execute("select max(id) from product_category").fetchone()[0])
        else:
            category_id = int(category[0])
        self.category_id = category_id
        self._add_catalog(10, "Produk Uji Foto", 10000, 0)

    def _add_catalog(self, catalog_id: int, name: str, price: int, is_internal: int) -> None:
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into catalog(id,name,price,type,unit,branch_id,is_active,stock_mode,category_id,is_internal) "
                "values(?,?,1000,'eceran','pcs','PLAJU',1,'independent',?,?)",
                (catalog_id, name, self.category_id, is_internal),
            )

    @contextmanager
    def _running(self):
        with _site(self.db) as httpd:
            self._httpd = httpd
            self.owner = self._login(httpd, "owner")
            self.kasir = self._login(httpd, "kasir")
            yield

    def _upload(self, auth, catalog_id, data, filename="foto.jpg", content_type="image/jpeg", replace=False):
        assert self._httpd is not None
        return _http_upload(self._httpd, auth, catalog_id, filename, data, content_type, replace)

    def _get(self, auth, ref: str):
        assert self._httpd is not None
        return _http_get(self._httpd, auth, f"/api/catalog-photo/{ref}")

    def _catalog_row(self, catalog_id: int):
        return self._q("select photo_ref,is_internal from catalog where id=?", (catalog_id,))[0]

    def test_owner_upload_replace_delete_and_rbac(self):
        png = _image_bytes("PNG")
        jpg = _image_bytes("JPEG")
        webp = _image_bytes("WEBP")
        with self._running():
            status, body, _ = self._upload(self.owner, 10, png, "foto.png", "image/png")
            self.assertEqual(status, 200, body)
            first = body["photo_ref"]
            self.assertTrue(first.startswith("product_photos/"))
            self.assertEqual(self._catalog_row(10)[0], first)
            from backend import f8
            from pathlib import Path
            self.assertEqual(self._get(self.kasir, first)[0], 200, self._get(self.kasir, first)[1][:300])
            self.assertEqual(self._get(self.kasir, first)[1][:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(self._get(self.owner, first)[0], 200)

            status, body, _ = self._upload(self.owner, 10, jpg, "foto.jpg", "image/jpeg")
            self.assertEqual(status, 409, body)
            status, body, _ = self._upload(self.owner, 10, jpg, "foto.jpg", "image/jpeg", replace=True)
            self.assertEqual(status, 200, body)
            second = body["photo_ref"]
            self.assertNotEqual(first, second)
            self.assertEqual(self._catalog_row(10)[0], second)
            self.assertEqual(self._get(self.owner, first)[0], 404)
            self.assertEqual(self._get(self.owner, second)[0], 200)

            status, body, _ = self._upload(self.owner, 10, webp, "foto.webp", "image/webp", replace=True)
            self.assertEqual(status, 200, body)
            third = body["photo_ref"]
            self.assertEqual(self._catalog_row(10)[0], third)
            self.assertEqual(self._get(self.owner, second)[0], 404)

            status, body, _ = self._upload(self.kasir, 10, png, "kasir.jpg", "image/jpeg", replace=True)
            self.assertEqual(status, 403, body)
            status, body, _ = self._call(self.kasir, "catalog-photo-delete", {"catalog_id": 10})
            self.assertEqual(status, 403, body)

            status, body, _ = self._call(self.owner, "catalog-photo-delete", {"catalog_id": 10})
            self.assertEqual(status, 200, body)
            self.assertEqual(body["deleted"], True)
            self.assertEqual(self._catalog_row(10)[0], None)
            self.assertEqual(self._get(self.owner, third)[0], 404)

            # Unreferenced file must not be reachable even if it exists on disk.
            orphan_dir = self.db.parent / "product_photos"
            orphan_dir.mkdir(parents=True, exist_ok=True)
            (orphan_dir / "orphan.jpg").write_bytes(jpg)
            self.assertEqual(self._get(self.owner, "product_photos/orphan.jpg")[0], 404)

            # Internal products are rejected via is_internal, not id 5 hardcoding.
            status, body, _ = self._upload(self.owner, 5, png, "internal.png", "image/png")
            self.assertEqual(status, 400, body)
            self.assertEqual(self._catalog_row(5)[0], None)

    def test_product_photo_catalog_zero_and_negative_id(self):
        png = _image_bytes("PNG")
        with self._running():
            status, body, _ = self._upload(self.owner, 0, png, "zero.png", "image/png")
            self.assertEqual(status, 200, body)
            ref = body["photo_ref"]
            self.assertEqual(self._catalog_row(0)[0], ref)
            status, raw, _ = self._get(self.kasir, ref)
            self.assertEqual(status, 200, raw[:200])
            status, body, _ = self._call(self.owner, "catalog-photo-delete", {"catalog_id": 0})
            self.assertEqual(status, 200, body)
            self.assertIsNone(self._catalog_row(0)[0])
            status, body, _ = self._upload(self.owner, -1, png, "negative.png", "image/png")
            self.assertEqual(status, 400, body)
            self.assertEqual(body["code"], "INVALID_PARAMETER")

    def test_invalid_files_dimensions_and_path_traversal(self):
        with self._running():
            valid = _image_bytes("PNG")
            status, body, _ = self._upload(self.owner, 10, valid[:24], "broken.png", "image/png")
            self.assertEqual(status, 415, body)
            status, body, _ = self._upload(self.owner, 10, valid, "mismatch.jpg", "image/jpeg")
            self.assertEqual(status, 415, body)
            status, body, _ = self._upload(self.owner, 10, _image_bytes("PNG", (2049, 10)), "big.png", "image/png")
            self.assertEqual(status, 415, body)
            status, body, _ = self._upload(self.owner, 10, b"RIFF" + b"\x00" * (5 * 1024 * 1024 + 10), "big.webp", "image/webp")
            self.assertEqual(status, 413, body)
            status, body, _ = self._upload(self.owner, 10, b"GIF89a" + b"\x00" * 100, "gif.png", "image/png")
            self.assertEqual(status, 415, body)
            self.assertEqual(self._catalog_row(10)[0], None)
            self.assertEqual(self._get(self.owner, "product_photos/../server.py")[0], 404)

    def test_commit_failure_keeps_old_photo_and_download(self):
        png = _image_bytes("PNG")
        jpg = _image_bytes("JPEG")
        with self._running():
            status, body, _ = self._upload(self.owner, 10, png, "old.png", "image/png")
            self.assertEqual(status, 200, body)
            old = body["photo_ref"]
            with closing(connect_validated(self.db)) as d, d:
                d.execute(
                    "CREATE TRIGGER fail_product_photo_update BEFORE UPDATE OF photo_ref ON catalog "
                    "WHEN NEW.photo_ref IS NOT NULL AND OLD.photo_ref IS NOT NULL "
                    "BEGIN SELECT RAISE(ABORT, 'commit failure'); END"
                )
            status, body, _ = self._upload(self.owner, 10, jpg, "new.jpg", "image/jpeg", replace=True)
            self.assertEqual(status, 503, body)
            self.assertEqual(self._catalog_row(10)[0], old)
            self.assertEqual(self._get(self.owner, old)[0], 200, self._get(self.owner, old)[1][:300])
            with closing(connect_validated(self.db)) as d, d:
                d.execute("DROP TRIGGER fail_product_photo_update")
            status, body, _ = self._upload(self.owner, 10, jpg, "new.jpg", "image/jpeg", replace=True)
            self.assertEqual(status, 200, body)
            self.assertEqual(self._catalog_row(10)[0], body["photo_ref"])

    def test_concurrent_uploads_keep_database_file_consistent(self):
        png = _image_bytes("PNG")
        jpg = _image_bytes("JPEG")
        webp = _image_bytes("WEBP")
        with self._running():
            self.assertEqual(self._upload(self.owner, 10, png, "base.png", "image/png")[0], 200)
            barrier = threading.Barrier(2)
            results = []

            def worker(index: int, data: bytes, content_type: str) -> dict:
                barrier.wait()
                status, body, _ = self._upload(self.owner, 10, data, f"concurrent-{index}.jpg", content_type, replace=True)
                results.append({"status": status, "body": body})
                return body

            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(lambda args: worker(*args), [(0, jpg, "image/jpeg"), (1, webp, "image/webp")]))
            self.assertEqual([r["status"] for r in results], [200, 200])
            final = self._catalog_row(10)[0]
            self.assertIn(final, [r["body"]["photo_ref"] for r in results])
            self.assertEqual(self._get(self.owner, final)[0], 200, self._get(self.owner, final)[1][:300])
            for result in results:
                if result["body"]["photo_ref"] != final:
                    self.assertEqual(self._get(self.owner, result["body"]["photo_ref"])[0], 404)

    def test_backup_restore_includes_product_photos_and_old_manifest_compat(self):
        png = _image_bytes("PNG")
        with self._running():
            self.assertEqual(self._upload(self.owner, 10, png, "backup.png", "image/png")[0], 200)
            status, body, _ = self._call(self.owner, "backup", {"action": "create"})
            self.assertEqual(status, 200, body)
            backup = body["backup"]
            self.assertEqual(backup["product_photos_copied"], 1)
            self.assertEqual(backup["product_photos_verified"], 1)
            self.assertIn("product_photos_sha256", backup)
            status, body, _ = self._call(self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]})
            self.assertEqual(status, 200, body)

            target = Path(backup["backup_path"]).with_name("restore-f8.sqlite")
            status, body, _ = self._call(
                self.owner,
                "backup",
                {"action": "restore", "backup_path": backup["backup_path"], "target_path": str(target)},
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["product_photos_verified"], 1)
            with closing(connect_validated(target)) as d:
                restored_ref = d.execute("select photo_ref from catalog where id=10").fetchone()[0]
            self.assertEqual(restored_ref, self._catalog_row(10)[0])
            restored_file = target.parent / "product_photos" / restored_ref.split("/", 1)[1]
            self.assertTrue(restored_file.is_file())

            # A pre-F8 manifest without product_photos keys must still verify.
            manifest_path = Path(backup["manifest_path"])
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest.pop("product_photos_sha256", None)
            manifest.pop("product_photos_copied", None)
            manifest.pop("product_photos_verified", None)
            manifest.pop("product_photos_path", None)
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
            status, body, _ = self._call(self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]})
            self.assertEqual(status, 200, body)


@unittest.skipUnless(Image is not None, reason="Pillow required for image fixtures")
class F8PdfTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db, schema_version=7)
        category = self._q("select id from product_category where is_active=1 limit 1")[0]
        self.category_id = int(category[0]) if category else 1
        self._add_catalog(10, "Produk Uji PDF", 10000, 0)

    def _add_catalog(self, catalog_id: int, name: str, price: int, is_internal: int) -> None:
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into catalog(id,name,price,type,unit,branch_id,is_active,stock_mode,category_id,is_internal) "
                "values(?,?,10000,'eceran','pcs','PLAJU',1,'independent',?,?)",
                (catalog_id, name, self.category_id, is_internal),
            )

    @contextmanager
    def _running(self):
        with _site(self.db) as httpd:
            self._httpd = httpd
            self.owner = self._login(httpd, "owner")
            self.kasir = self._login(httpd, "kasir")
            yield

    def _seed_sales(self, count: int = 80) -> None:
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into duty(id,user,slot,sys_open,phys_open,float_cash) "
                "values(9999,'kasir','Pagi',0,0,0)"
            )
            for index in range(count):
                sale_id = f"PDF-{index:03d}"
                historical = f"Produk Panjang Nomor {index:03d} " + "x" * 30
                if index == 0:
                    historical += ' A&B <C> "D"'
                d.execute(
                    "insert into sale(id,duty_id,seller,branch_id,menu,qty,method,received,"
                    "payment_method,cash_amount,qr_amount,status,confirmed,created) "
                    "values(?,9999,'kasir','PLAJU',0,1,'Tunai',10000,'Tunai',10000,0,'aktif',1,'2026-12-18T10:00:00+07:00')",
                    (sale_id,),
                )
                d.execute(
                    "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal,historical_name) "
                    "values(?,10,1,10000,10000,?)",
                    (sale_id, historical),
                )

    def _seed_refund(self, sale_id: str = "PDF-REFUND", reason: str = "Retur pelanggan: makanan di tengah") -> None:
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into sale(id,duty_id,seller,branch_id,menu,qty,method,received,"
                "payment_method,cash_amount,qr_amount,status,confirmed,created) "
                "values(?,9999,'kasir','PLAJU',0,1,'Tunai',10000,'Tunai',10000,0,'aktif',1,'2026-12-18T10:00:00+07:00')",
                (sale_id,),
            )
            d.execute(
                "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal,historical_name) "
                "values(?,10,1,10000,10000,?)",
                (sale_id, "Produk Uji PDF"),
            )
            d.execute(
                "insert into correction(id,reference_type,reference_id,reason,actor,time,refund_method,refund_amount) "
                "values(9001,'sale',?,?,'owner','2026-12-18T12:00:00+07:00','Tunai',5000)",
                (sale_id, reason),
            )
            d.execute(
                "insert into correction_item(correction_id,sale_id,catalog_id,qty,refund_method,refund_amount,direction) "
                "values(9001,?,10,1,'Tunai',5000,'keluar')",
                (sale_id,),
            )

    def _pdf(self, auth, body):
        status, raw, headers = _http_raw(self._httpd, "POST", "report-export-pdf", auth, body)
        return status, raw, headers

    def test_pdf_refund_reason_and_shift_filter(self):
        try:
            import fitz
        except ImportError:  # pragma: no cover
            self.skipTest("PyMuPDF required for PDF visual verification")
        self._seed_sales(1)
        long_reason = "Retur pelanggan: " + ("x" * 500) + " Z"
        self._seed_refund(reason=long_reason)
        with self._running():
            status, pdf, _ = self._pdf(self.owner, {"date": "2026-12-18", "shift_id": 9999})
            self.assertEqual(status, 200)
            artifacts = Path("docs/evidence/f9-remediation/pdf")
            artifacts.mkdir(parents=True, exist_ok=True)
            (artifacts / "pdf-refund-shift.pdf").write_bytes(pdf)
            doc = fitz.open(stream=pdf, filetype="pdf")
            for index, page in enumerate(doc, start=1):
                page.get_pixmap(dpi=110).save(str(artifacts / f"pdf-refund-shift-page-{index}.png"))
                self.assertLessEqual(page.rect.width, 600)
                self.assertLessEqual(page.rect.height, 900)
                for block in page.get_text("blocks"):
                    x0, y0, x1, y1 = block[:4]
                    self.assertGreaterEqual(x0, -1)
                    self.assertGreaterEqual(y0, -1)
                    self.assertLessEqual(x1, page.rect.width + 1)
                    self.assertLessEqual(y1, page.rect.height + 1)
            self.assertGreater(doc.page_count, 1, "PDF refund/shift harus multipage")
            text = " ".join(page.get_text() for page in doc)
            normalized = " ".join(text.split())
            compact = "".join(text.split())
            reason_compact = "".join(long_reason.split())
            self.assertIn("Rp5.000", normalized)
            self.assertIn("Retur pelanggan", normalized)
            self.assertIn(reason_compact[:80], compact)
            self.assertIn(reason_compact[-40:], compact)
            self.assertIn("Shift #9999", normalized)
            self.assertIn("Agregasi per jam", normalized)

    def test_pdf_matches_json_empty_multipage_and_visual_bounds(self):
        try:
            import fitz
        except ImportError:  # pragma: no cover
            self.skipTest("PyMuPDF required for PDF visual verification")
        artifacts = Path(".local/f8-artifacts")
        artifacts.mkdir(parents=True, exist_ok=True)
        with self._running():
            self._seed_sales(80)
            status, pdf, headers = self._pdf(self.owner, {"date": "2026-12-18"})
            self.assertEqual(status, 200)
            self.assertEqual(headers.get("Content-Type"), "application/pdf")
            self.assertTrue(pdf.startswith(b"%PDF"))
            status, json_body, _ = self._call(self.owner, "report", {"date": "2026-12-18", "format": "f6"})
            self.assertEqual(status, 200, json_body)
            report = json_body["report"]
            self.assertEqual(report["gross_sales"], 800000)
            self.assertEqual(report["transaction_count"], 80)
            self.assertEqual(report["item_count"], 80)

            doc = fitz.open(stream=pdf, filetype="pdf")
            self.assertGreater(doc.page_count, 1, "Laporan panjang harus multipage")
            text = "\n".join(page.get_text() for page in doc)
            self.assertIn("Rp800.000", text)
            self.assertIn("Jumlah transaksi", text)
            self.assertIn("Grafik 1. Tren Penjualan", text)
            self.assertIn("Grafik 2. Bruto vs Net", text)
            self.assertIn("Grafik 3. Komposisi Pembayaran", text)
            self.assertIn("Grafik 4. Produk Terlaris", text)
            self.assertIn("Grafik 5. Jumlah Transaksi", text)
            self.assertIn("Produk Panjang Nomor 000", text)
            self.assertIn("A&B", text)
            for page in doc:
                self.assertLessEqual(page.rect.width, 600)
                self.assertLessEqual(page.rect.height, 900)
                for block in page.get_text("blocks"):
                    x0, y0, x1, y1 = block[:4]
                    self.assertGreaterEqual(x0, -1)
                    self.assertGreaterEqual(y0, -1)
                    self.assertLessEqual(x1, page.rect.width + 1)
                    self.assertLessEqual(y1, page.rect.height + 1)
            for index, page in enumerate(doc, start=1):
                page.get_pixmap(dpi=110).save(str(artifacts / f"pdf-page-{index}.png"))

            # Kasir cannot export owner reports; invalid filters are rejected.
            status, body, _ = self._call(self.kasir, "report-export-pdf", {"date": "2026-12-18"})
            self.assertEqual(status, 403, body)
            status, body, _ = self._call(self.owner, "report-export-pdf", {"date": "31/12/2026"})
            self.assertEqual(status, 400, body)
            status, body, _ = self._call(self.owner, "report-export-pdf", {"date": "2026-12-18", "unknown": "x"})
            self.assertEqual(status, 400, body)

            status, empty_pdf, _ = self._pdf(self.owner, {"date": "2026-01-01"})
            self.assertEqual(status, 200)
            empty_doc = fitz.open(stream=empty_pdf, filetype="pdf")
            self.assertEqual(empty_doc.page_count, 1)
            self.assertIn("Data kosong", empty_doc[0].get_text())