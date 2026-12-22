"""F6 API tests: history/report/QRIS reconciliation/evidence/backup.

All databases are isolated fixtures under .local/test/; the operational database
is never touched. Photo uploads use multipart and real HTTP routes.
"""

from __future__ import annotations

import base64
import hashlib
import http.client
import json
import secrets
import os
import sqlite3
import threading
from contextlib import closing
from pathlib import Path
import unittest

from backend import schema
from backend.auth import password_hash
from backend.database import connect_validated
from backend.test_f3_ext_migration import ORIGIN, _ExtBase, _get_cookie, _http_req


class F6ApiTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode_for(self):
            schema.initialize_database(self.db, schema_version=7)
        self.owner = self._auth("owner")
        self.kasir = self._auth("kasir")
        self._last_sale_key = ""

    def _auth(self, user: str, password: str | None = None) -> dict[str, str]:
        if self._httpd is None:
            from backend.test_f3_ext_migration import _site

            cm = _site(self.db)
            self._httpd = cm.__enter__()
            self.addCleanup(cm.__exit__, None, None, None)
        return self._login(self._httpd, user, password)

    def _login(self, httpd, user: str = "kasir", password: str | None = None) -> dict[str, str]:
        status, pre_body, preauth = _http_req(httpd, "GET", "csrf-token")
        self.assertEqual(status, 200)
        preauth_cookie = _get_cookie(preauth, "csrf_preauth").split(";")[0]
        status, _, session_cookie = _http_req(
            httpd,
            "POST",
            "login",
            {"user": user, "password": password or schema._fixture_password(self.db, user)},
            cookie=preauth_cookie,
            token=pre_body["csrf_token"],
        )
        self.assertEqual(status, 200)
        cookie = _get_cookie(session_cookie, "session_token").split(";")[0]
        status, body, _ = _http_req(httpd, "GET", "csrf-token", cookie=cookie)
        self.assertEqual(status, 200)
        return {"Cookie": cookie, "X-CSRF-Token": body["csrf_token"]}

    # ------------------------------------------------------------------ helpers
    def _insert_shift(self, user: str, opened: str, closed: str | None = None, slot: str = "Pagi") -> int:
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "update duty set closed=coalesce(nullif(trim(closed),''),opened), "
                "sys_close=coalesce(sys_close,sys_open), phys_close=coalesce(phys_close,phys_open) "
                "where closed is null or trim(closed)=''"
            )
            cur = d.execute(
                "insert into duty(user,slot,opened,sys_open,phys_open,float_cash,closed,branch_id) "
                "values(?,?,?,?,?,?,?,?)",
                (user, slot, opened, 100, 100, 0, closed, "PLAJU"),
            )
            d.commit()
            return int(cur.lastrowid)

    def _insert_sale(
        self,
        sale_id: str,
        duty_id: int,
        seller: str,
        cash: int,
        qr: int,
        method: str,
        created: str,
        price: int | None = None,
        status: str = "aktif",
    ) -> None:
        if price is None:
            price = cash + qr
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into sale(id,duty_id,seller,branch_id,menu,qty,method,received,"
                "payment_method,cash_amount,qr_amount,status,confirmed,created) "
                "values(?,?,?,'PLAJU',0,1,?,?,?,?,?,?,?,?)",
                (
                    sale_id,
                    duty_id,
                    seller,
                    "Tunai" if qr == 0 else "QRIS",
                    cash + qr,
                    method,
                    cash,
                    qr,
                    status,
                    1,
                    created,
                ),
            )
            d.execute(
                "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal,historical_name) "
                "values(?,?,1,?,?,?)",
                (sale_id, 5, price, price, "Paket Uji"),
            )
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values(?,?,?,?,?,?,?)",
                ("PLAJU", 5, "keluar", 1, seller, sale_id, "Penjualan"),
            )
            d.commit()

    def _insert_correction(
        self,
        correction_id: int,
        sale_id: str,
        catalog_id: int,
        qty: int,
        refund_method: str,
        refund_amount: int,
        occurred_at: str,
        reason: str = "Retur",
    ) -> None:
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into correction(id,reference_type,reference_id,reason,actor,time,"
                "refund_method,refund_amount) values(?, 'sale', ?, ?, 'owner', ?, ?, ?)",
                (correction_id, sale_id, reason, occurred_at, refund_method, refund_amount),
            )
            d.execute(
                "insert into correction_item(correction_id,sale_id,catalog_id,qty,refund_method,"
                "refund_amount,direction) values(?,?,?,?,?,?,?)",
                (correction_id, sale_id, catalog_id, qty, refund_method, refund_amount, "keluar"),
            )
            d.commit()

    def _add_cashier(self, user: str, password: str) -> None:
        salt = os.urandom(16)
        digest = password_hash(password, salt)
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert or replace into cashier(user,salt,hash,is_active,role) values(?,?,?,1,'kasir')",
                (user, salt, digest),
            )
            d.commit()

    def _http_upload(self, auth: dict[str, str], filename: str, content: bytes, file_content_type: str = "image/jpeg") -> tuple[int, dict, str]:
        boundary = "----F6Boundary7MA4YWxkTrZu0gW"
        parts = []
        for name, value in (("sale_key", self._last_sale_key), ("content_type", file_content_type)):
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode())
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n".encode())
        parts.append(b"Content-Type: image/jpeg\r\n\r\n")
        parts.append(content)
        parts.append(f"\r\n--{boundary}--\r\n".encode())
        body = b"".join(parts)
        headers = {
            "Origin": ORIGIN,
            "Cookie": auth["Cookie"],
            "X-CSRF-Token": auth["X-CSRF-Token"],
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
        }
        with closing(http.client.HTTPConnection(*self._httpd.server_address, timeout=15)) as conn:
            conn.request("POST", "/api/photo-upload", body, headers)
            res = conn.getresponse()
            raw = res.read()
            return res.status, json.loads(raw) if raw else {}, res.getheader("Set-Cookie") or ""

    def _http_get_raw(self, auth: dict[str, str], op: str) -> tuple[int, bytes, dict[str, str]]:
        headers = {"Cookie": auth["Cookie"]}
        with closing(http.client.HTTPConnection(*self._httpd.server_address, timeout=15)) as conn:
            conn.request("GET", "/api/" + op, headers=headers)
            res = conn.getresponse()
            return res.status, res.read(), dict(res.getheaders())

    def _set_sale_key(self, sale_key: str) -> None:
        self._last_sale_key = sale_key

    # -------------------------------------------------------------------- tests
    def test_history_scope_filters_pagination_and_wib_bound(self):
        owner_shift = self._insert_shift("owner", "2026-12-18 08:00:00")
        self._insert_sale("S-OWN", owner_shift, "owner", 10000, 0, "Tunai", "2026-12-18T10:00:00+07:00")
        kasir_shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-KAS", kasir_shift, "kasir", 5000, 2000, "Kombinasi", "2026-12-18T11:00:00+07:00")
        self._insert_sale("S-NEXT", kasir_shift, "kasir", 1000, 0, "Tunai", "2026-12-19T00:30:00+07:00")

        status, body, _ = self._call(self.owner, "history", {"action": "list", "date": "2026-12-18"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 2)
        self.assertEqual({r["sale_id"] for r in body["items"]}, {"S-OWN", "S-KAS"})

        from backend import f6

        status, body, _ = self._call(self.kasir, "history", {"action": "list", "date": "2026-12-18"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 1)
        self.assertEqual([r["sale_id"] for r in body["items"]], ["S-KAS"])

        status, body, _ = self._call(self.owner, "history", {"action": "list", "date": "2026-12-18", "limit": 1, "offset": 1})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 2)
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["items"][0]["sale_id"], "S-OWN")

        status, body, _ = self._call(
            self.kasir, "history", {"action": "list", "operator": "owner", "date": "2026-12-18"}
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 0)

        status, body, _ = self._call(
            self.owner, "history", {"action": "list", "shift_id": kasir_shift, "payment_method": "Kombinasi"}
        )
        self.assertEqual(status, 200, body)
        self.assertEqual([r["sale_id"] for r in body["items"]], ["S-KAS"])

    def test_shift_history_scope_open_closed_and_totals(self):
        owner_shift = self._insert_shift("owner", "2026-12-18 08:00:00", slot="Pagi")
        self._insert_sale("S-SHIFT-OWN", owner_shift, "owner", 10000, 0, "Tunai", "2026-12-18T10:00:00+07:00")
        # Tutup shift setelah ada transaksi; trigger penjualan hanya mengizinkan shift aktif.
        with closing(connect_validated(self.db)) as d:
            d.execute("update duty set closed=?, sys_close=?, phys_close=? where id=?", ("2026-12-18 16:00:00", "2026-12-18 16:00:00", "2026-12-18 16:00:00", owner_shift))
            d.commit()
        kasir_shift = self._insert_shift("kasir", "2026-12-18 08:00:00", slot="Sore")
        self._insert_sale("S-SHIFT-KAS", kasir_shift, "kasir", 5000, 2000, "Kombinasi", "2026-12-18T11:00:00+07:00")

        status, body, _ = self._call(self.owner, "shift-history", {"date": "2026-12-18"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 2)
        by_id = {r["id"]: r for r in body["items"]}
        self.assertEqual(by_id[owner_shift]["net_sales"], 10000)
        self.assertFalse(by_id[owner_shift]["is_open"])
        self.assertEqual(by_id[kasir_shift]["gross_sales"], 7000)
        self.assertEqual(by_id[kasir_shift]["refund_total"], 0)
        self.assertTrue(by_id[kasir_shift]["is_open"])

        status, body, _ = self._call(self.kasir, "shift-history", {"date": "2026-12-18"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 1)
        self.assertEqual([r["id"] for r in body["items"]], [kasir_shift])

        status, body, _ = self._call(self.owner, "shift-history", {"status": "closed"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["items"][0]["id"], owner_shift)

        status, body, _ = self._call(self.owner, "shift-history", {"status": "open"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["items"][0]["id"], kasir_shift)

    def test_report_cash_qr_refund_once_and_stock_adjustment(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-RPT", shift, "kasir", 10000, 5000, "Kombinasi", "2026-12-18T10:00:00+07:00")
        self._insert_correction(1, "S-RPT", 5, 1, "Tunai", 5000, "2026-12-18T12:00:00+07:00", "Retur")
        self._insert_correction(2, "S-RPT", 5, 2, "Penyesuaian stok", 0, "2026-12-18T13:00:00+07:00", "Penyesuaian")

        status, body, _ = self._call(self.owner, "report", {"date": "2026-12-18", "format": "f6"})
        self.assertEqual(status, 200, body)
        report = body["report"]
        self.assertEqual(report["gross_sales"], 15000)
        self.assertEqual(report["tunai"], 10000)
        self.assertEqual(report["qr"], 5000)
        self.assertEqual(report["refund_total"], 5000)
        self.assertEqual(report["net_sales"], 10000)
        self.assertEqual(report["transaction_count"], 1)
        self.assertEqual(report["correction_count"], 2)
        self.assertEqual(report["stock_adjustment_units"], 2)
        self.assertEqual(len(report["refunds"]), 1)
        self.assertEqual(len(report["stock_adjustments"]), 1)
        self.assertEqual(report["items"][0]["subtotal"], 15000)
        self.assertIn("belum persetujuan bisnis", report["attribution_policy"])

    def test_report_shift_filter_applies_to_sales_charts_and_refunds(self):
        first_shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-FLT-A", first_shift, "kasir", 10000, 0, "Tunai", "2026-12-18T10:00:00+07:00")
        self._insert_correction(11, "S-FLT-A", 5, 1, "Tunai", 2000, "2026-12-18T12:00:00+07:00", "Retur shift pertama")
        second_shift = self._insert_shift("owner", "2026-12-18 08:00:00", slot="Sore")
        self._insert_sale("S-FLT-B", second_shift, "owner", 0, 5000, "QRIS", "2026-12-18T11:00:00+07:00")
        self._insert_correction(12, "S-FLT-B", 5, 1, "Tunai", 3000, "2026-12-18T13:00:00+07:00", "Retur shift kedua")

        status, body, _ = self._call(self.owner, "report", {"date": "2026-12-18", "shift_id": first_shift, "format": "f6"})
        self.assertEqual(status, 200, body)
        report = body["report"]
        self.assertEqual(report["shift_id"], first_shift)
        self.assertEqual(report["gross_sales"], 10000)
        self.assertEqual(report["refund_total"], 2000)
        self.assertEqual(report["net_sales"], 8000)
        self.assertEqual(report["transaction_count"], 1)
        self.assertEqual([r["sale_id"] for r in report["refunds"]], ["S-FLT-A"])
        self.assertEqual(report["charts"]["gross_vs_net"], {"gross": 10000, "net": 8000})
        self.assertEqual(report["charts"]["payment_composition"], {"tunai": 10000, "qr": 0, "total": 10000})
        bucket = next(p for p in report["charts"]["timeline"] if p["label"] == "10:00")
        self.assertEqual((bucket["gross"], bucket["refund"], bucket["net"], bucket["transactions"]), (10000, 0, 10000, 1))
        self.assertEqual(report["charts"]["granularity"], "hour")

        status, body, _ = self._call(self.owner, "report", {"period": "2026-12", "shift_id": first_shift, "format": "f6"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["report"]["charts"]["granularity"], "day")
        self.assertEqual(body["report"]["refund_total"], 2000)

    def test_history_detail_snapshot_scope_and_correction(self):
        owner_shift = self._insert_shift("owner", "2026-12-18 08:00:00")
        self._insert_sale("S-OWN", owner_shift, "owner", 9000, 0, "Tunai", "2026-12-18T10:00:00+07:00", price=9000)
        kasir_shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-KAS", kasir_shift, "kasir", 5000, 2000, "Kombinasi", "2026-12-18T11:00:00+07:00", price=7000)
        self._insert_correction(1, "S-KAS", 5, 1, "Tunai", 2000, "2026-12-18T12:00:00+07:00", "Retur")

        status, body, _ = self._call(self.kasir, "transaction-detail", {"sale_key": "S-KAS"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["totals"]["gross"], 7000)
        self.assertEqual(body["totals"]["refund_total"], 2000)
        self.assertEqual(body["totals"]["net"], 5000)
        self.assertEqual(body["items"][0]["historical_price"], 7000)
        self.assertEqual(len(body["corrections"]), 1)
        self.assertEqual(body["corrections"][0]["items"][0]["refund_amount"], 2000)
        self.assertTrue(body["stock_movements"])

        status, body, _ = self._call(self.owner, "transaction-detail", {"sale_key": "S-OWN"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["sale"]["seller"], "owner")

        status, body, _ = self._call(self.kasir, "transaction-detail", {"sale_key": "S-OWN"})
        self.assertEqual(status, 404, body)

    def test_qris_reconciliation_owner_only_event_audit(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-QRIS", shift, "kasir", 0, 5000, "QRIS", "2026-12-18T10:00:00+07:00")

        status, body, _ = self._call(self.kasir, "qr-reconciliation", {"action": "add", "period": "2026-12", "merchant_qr_total": 4800})
        self.assertEqual(status, 403, body)

        status, body, _ = self._call(
            self.owner, "qr-reconciliation", {"action": "add", "period": "2026-12", "merchant_qr_total": 4800, "note": "uji"}
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["pos_qr_total"], 5000)
        self.assertEqual(body["difference"], 200)
        self.assertEqual(body["review_status"], "perlu_peninjauan")

        status, body, _ = self._call(self.owner, "qr-reconciliation", {"action": "list", "period": "2026-12"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["items"][0]["difference"], 200)

        status, body, _ = self._call(
            self.owner, "qr-reconciliation", {"action": "add", "period": "2026-12", "merchant_qr_total": 5000}
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["action"], "update")
        self.assertEqual(body["difference"], 0)
        self.assertEqual(body["review_status"], "sesuai")

        status, body, _ = self._call(self.owner, "qr-reconciliation", {"action": "events", "period": "2026-12"})
        self.assertEqual(status, 200, body)
        self.assertEqual({e["action"] for e in body["items"]}, {"add", "update"})

    def test_photo_upload_download_authorization_and_failed_upload(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-QRIS", shift, "kasir", 0, 5000, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-QRIS")
        jpeg = b"\xff\xd8\xff\xe0" + b"proof-bytes" * 20 + b"\xff\xd9"
        before = self._q("select count(*) from sale where id='S-QRIS'")[0][0]

        status, body, _ = self._http_upload(self.kasir, "../../../evil.jpg", b"not a jpeg")
        self.assertEqual(status, 415, body)
        self.assertEqual(self._q("select count(*) from sale where id='S-QRIS'")[0][0], before)
        self.assertEqual(self._q("select count(*) from qr_payment_evidence")[0][0], 0)

        status, body, _ = self._http_upload(self.kasir, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["sale_id"], "S-QRIS")
        self.assertTrue(body["photo_ref"].startswith("photo/"))
        self.assertEqual(body["review_status"], "menunggu")
        evidence = self._q(
            "select photo_ref,size_bytes,sha256,review_status from qr_payment_evidence where sale_id='S-QRIS'"
        )[0]
        self.assertEqual(evidence[0], body["photo_ref"])
        self.assertEqual(evidence[1], len(jpeg))
        self.assertEqual(evidence[2], hashlib.sha256(jpeg).hexdigest())
        self.assertEqual(self._q("select qr_photo_ref from sale where id='S-QRIS'")[0][0], body["photo_ref"])

        status, raw, headers = self._http_get_raw(self.kasir, body["photo_ref"])
        self.assertEqual(status, 200)
        self.assertEqual(raw, jpeg)
        self.assertEqual(headers.get("Content-Type"), "image/jpeg")
        self.assertIn("no-store", headers.get("Cache-Control", ""))

        status, raw, _ = self._http_get_raw(self.owner, body["photo_ref"])
        self.assertEqual(status, 200)
        self.assertEqual(raw, jpeg)

        kasir2_password = secrets.token_urlsafe(32)
        self._add_cashier("kasir2", kasir2_password)
        kasir2 = self._auth("kasir2", kasir2_password)
        status, raw, _ = self._http_get_raw(kasir2, body["photo_ref"])
        self.assertEqual(status, 404)

        status, body, _ = self._http_upload(self.kasir, "dup.jpg", jpeg)
        self.assertEqual(status, 409, body)
        self.assertEqual(body["code"], "EVIDENCE_EXISTS")
        self.assertEqual(self._q("select count(*) from qr_payment_evidence where sale_id='S-QRIS'")[0][0], 1)
        self.assertEqual(self._q("select count(*) from sale where id='S-QRIS'")[0][0], before)

        self._insert_sale("S-CASH", shift, "kasir", 3000, 0, "Tunai", "2026-12-18T13:00:00+07:00")
        self._set_sale_key("S-CASH")
        status, body, _ = self._http_upload(self.kasir, "cash.jpg", jpeg)
        self.assertEqual(status, 422, body)
        self.assertEqual(self._q("select count(*) from qr_payment_evidence where sale_id='S-CASH'")[0][0], 0)

    def test_photo_upload_rejects_non_qris_and_zero_qr_without_mutation(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-CASH-ONLY", shift, "kasir", 3000, 0, "Tunai", "2026-12-18T10:00:00+07:00")
        self._insert_sale("S-MIX-ZERO", shift, "kasir", 5000, 0, "Kombinasi", "2026-12-18T11:00:00+07:00")
        self._insert_sale("S-CASH-WITH-QR", shift, "kasir", 3000, 5000, "Tunai", "2026-12-18T12:00:00+07:00")
        jpeg = b"\xff\xd8\xff\xe0" + b"cash-proof" * 20 + b"\xff\xd9"
        photos_dir = Path(self.db).parent / "photos"
        before_photos = sorted(p.name for p in photos_dir.glob("*")) if photos_dir.exists() else []
        for sale_id in ("S-CASH-ONLY", "S-MIX-ZERO", "S-CASH-WITH-QR"):
            before_sale = tuple(self._q(
                "select payment_method,cash_amount,qr_amount,status,qr_photo_ref from sale where id=?",
                (sale_id,),
            )[0])
            before_evidence = self._q(
                "select count(*) from qr_payment_evidence where sale_id=?", (sale_id,)
            )[0][0]
            self._set_sale_key(sale_id)
            status, body, _ = self._http_upload(self.kasir, "cash.jpg", jpeg)
            self.assertEqual(status, 422, body)
            self.assertEqual(body["code"], "NOT_QRIS_EVIDENCE")
            self.assertEqual(tuple(self._q(
                "select payment_method,cash_amount,qr_amount,status,qr_photo_ref from sale where id=?",
                (sale_id,),
            )[0]), before_sale)
            self.assertEqual(self._q(
                "select count(*) from qr_payment_evidence where sale_id=?", (sale_id,)
            )[0][0], before_evidence)
        after_photos = sorted(p.name for p in photos_dir.glob("*")) if photos_dir.exists() else []
        self.assertEqual(after_photos, before_photos)
        self.assertEqual(self._q("select count(*) from qr_payment_evidence")[0][0], 0)

    def test_photo_upload_png_pdf_and_magic_rejection(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-PNG", shift, "kasir", 0, 5000, "QRIS", "2026-12-18T10:00:00+07:00")
        self._insert_sale("S-PDF", shift, "kasir", 0, 7000, "QRIS", "2026-12-18T11:00:00+07:00")
        self._insert_sale("S-MISMATCH", shift, "kasir", 0, 9000, "QRIS", "2026-12-18T12:00:00+07:00")
        png = b"\x89PNG\r\n\x1a\n" + b"png-payload"
        pdf = b"%PDF-1.7\n%f6-proof\n%%EOF\n"

        self._set_sale_key("S-PNG")
        status, body, _ = self._http_upload(self.kasir, "bukti.png", png, "image/png")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["content_type"], "image/png")
        self.assertTrue(body["photo_ref"].endswith(".png"))
        status, raw, headers = self._http_get_raw(self.kasir, body["photo_ref"])
        self.assertEqual(status, 200)
        self.assertEqual(raw, png)
        self.assertEqual(headers.get("Content-Type"), "image/png")

        self._set_sale_key("S-PDF")
        status, body, _ = self._http_upload(self.kasir, "bukti.pdf", pdf, "application/pdf")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["content_type"], "application/pdf")
        self.assertTrue(body["photo_ref"].endswith(".pdf"))
        status, raw, headers = self._http_get_raw(self.owner, body["photo_ref"])
        self.assertEqual(status, 200)
        self.assertEqual(raw, pdf)
        self.assertEqual(headers.get("Content-Type"), "application/pdf")

        self._set_sale_key("S-MISMATCH")
        status, body, _ = self._http_upload(self.kasir, "wrong.jpg", png, "image/jpeg")
        self.assertEqual(status, 415, body)
        self.assertEqual(self._q("select count(*) from qr_payment_evidence where sale_id='S-MISMATCH'")[0][0], 0)

    def test_photo_upload_jpeg_png_pdf_passes_startup_and_duplicate_rejected(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-U-JPEG", shift, "kasir", 0, 5000, "QRIS", "2026-12-18T10:00:00+07:00")
        self._insert_sale("S-U-PNG", shift, "kasir", 0, 6000, "QRIS", "2026-12-18T10:30:00+07:00")
        self._insert_sale("S-U-PDF", shift, "kasir", 0, 7000, "QRIS", "2026-12-18T11:00:00+07:00")
        jpeg = b"\xff\xd8\xff\xe0" + b"integration-jpeg" + b"\xff\xd9"
        png = b"\x89PNG\r\n\x1a\n" + b"integration-png"
        pdf = b"%PDF-1.7\nintegration-proof\n%%EOF\n"
        photos_dir = Path(self.db).parent / "photos"

        self._set_sale_key("S-U-JPEG")
        status, body, _ = self._http_upload(self.kasir, "bukti.jpg", jpeg, "image/jpeg")
        self.assertEqual(status, 200, body)
        self._set_sale_key("S-U-PNG")
        status, body, _ = self._http_upload(self.kasir, "bukti.png", png, "image/png")
        self.assertEqual(status, 200, body)
        self._set_sale_key("S-U-PDF")
        status, body, _ = self._http_upload(self.kasir, "bukti.pdf", pdf, "application/pdf")
        self.assertEqual(status, 200, body)
        self.assertEqual(self._q("select count(*) from qr_payment_evidence")[0][0], 3)
        self.assertEqual(len(list(photos_dir.glob("*"))), 3)

        # Startup validator must accept all three upload types.
        schema.initialize_database(self.db, schema_version=7)

        self._set_sale_key("S-U-PDF")
        status, body, _ = self._http_upload(self.kasir, "duplicate.pdf", pdf, "application/pdf")
        self.assertEqual(status, 409, body)
        self.assertEqual(body["code"], "EVIDENCE_EXISTS")
        self.assertEqual(self._q("select count(*) from qr_payment_evidence where sale_id='S-U-PDF'")[0][0], 1)
        self.assertEqual(self._q("select count(*) from qr_payment_evidence")[0][0], 3)
        self.assertEqual(len(list(photos_dir.glob("*"))), 3)

    def test_photo_upload_concurrent_same_sale_single_evidence(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-CONC", shift, "kasir", 0, 5000, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-CONC")
        jpeg = b"\xff\xd8\xff\xe0" + b"concurrent-proof" * 20 + b"\xff\xd9"
        barrier = threading.Barrier(2)
        results: list[tuple[int, dict, str]] = []

        def worker() -> None:
            barrier.wait()
            results.append(self._http_upload(self.kasir, "bukti.jpg", jpeg))

        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)
        self.assertEqual(sorted(status for status, _, _ in results), [200, 409])
        self.assertEqual(self._q("select count(*) from qr_payment_evidence where sale_id='S-CONC'")[0][0], 1)
        self.assertEqual(self._q("select count(*) from sale where id='S-CONC'")[0][0], 1)
        self.assertEqual(len(list((Path(self.db).parent / "photos").glob("*.jpg"))), 1)

    def test_backup_with_concurrent_upload_is_consistent(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-CONC-BACKUP", shift, "kasir", 0, 6000, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-CONC-BACKUP")
        jpeg = b"\xff\xd8\xff\xe0" + b"backup-concurrent-proof" * 20 + b"\xff\xd9"
        barrier = threading.Barrier(2)
        results: dict[str, tuple[int, dict, str]] = {}

        def upload() -> None:
            barrier.wait()
            results["upload"] = self._http_upload(self.kasir, "bukti.jpg", jpeg)

        def backup() -> None:
            barrier.wait()
            results["backup"] = self._call(self.owner, "backup", {"action": "create"})

        threads = [threading.Thread(target=upload), threading.Thread(target=backup)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
        self.assertEqual(results["upload"][0], 200, results["upload"])
        self.assertEqual(results["backup"][0], 200, results["backup"])
        backup = results["backup"][1]["backup"]
        manifest = json.loads(Path(backup["manifest_path"]).read_text(encoding="utf-8"))
        with closing(sqlite3.connect(backup["backup_path"])) as restored:
            evidence_count = restored.execute(
                "select count(*) from qr_payment_evidence"
            ).fetchone()[0]
        self.assertEqual(manifest["counts"]["qr_payment_evidence"], evidence_count)
        self.assertEqual(manifest["photos_verified"], evidence_count)
        photos_dir = Path(backup["photos_path"])
        with closing(sqlite3.connect(backup["backup_path"])) as restored:
            rows = restored.execute("select photo_ref,size_bytes,sha256 from qr_payment_evidence").fetchall()
        for photo_ref, size_bytes, sha256 in rows:
            path = photos_dir / photo_ref.split("/", 1)[1]
            data = path.read_bytes()
            self.assertEqual(len(data), size_bytes)
            self.assertEqual(hashlib.sha256(data).hexdigest(), sha256)
        self.assertEqual(self._q("select count(*) from qr_payment_evidence where sale_id='S-CONC-BACKUP'")[0][0], 1)

    def test_backup_create_verify_restore_isolated(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-BACKUP", shift, "kasir", 1000, 2000, "Kombinasi", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-BACKUP")
        jpeg = b"\xff\xd8\xff\xe0" + b"backup-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._http_upload(self.kasir, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)

        status, body, _ = self._call(self.owner, "backup", {"action": "create"})
        self.assertEqual(status, 200, body)
        backup = body["backup"]
        self.assertEqual(backup["integrity_check"], "ok")
        self.assertEqual(backup["foreign_key_check"], "ok")
        self.assertGreaterEqual(backup["photos_copied"], 1)
        self.assertEqual(backup["photos_verified"], 1)
        self.assertTrue(Path(backup["backup_path"]).is_file())
        self.assertTrue(Path(backup["manifest_path"]).is_file())
        manifest = json.loads(Path(backup["manifest_path"]).read_text(encoding="utf-8"))
        self.assertEqual(manifest["counts"]["qr_payment_evidence"], 1)
        self.assertEqual(manifest["photos_verified"], 1)

        status, body, _ = self._call(self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["backup"]["integrity_check"], "ok")
        self.assertEqual(body["manifest"]["photos_verified"], 1)

        backup_dir = Path(self.db).parent / "backup"
        target = str(backup_dir / "restore.sqlite")
        status, body, _ = self._call(
            self.owner, "backup", {"action": "restore", "backup_path": backup["backup_path"], "target_path": target}
        )
        self.assertEqual(status, 200, body)
        self.assertTrue(body["smoke_ok"])
        self.assertEqual(body["counts"]["sale"], 1)
        self.assertEqual(body["counts"]["qr_payment_evidence"], 1)
        self.assertNotEqual(Path(target).resolve(), Path(self.db).resolve())

        outside = Path(self.tmp.name) / "outside.sqlite"
        status, body, _ = self._call(
            self.owner, "backup", {"action": "restore", "backup_path": backup["backup_path"], "target_path": str(outside)}
        )
        self.assertEqual(status, 403, body)

        existing = backup_dir / "existing.sqlite"
        existing.write_bytes(b"sentinel")
        status, body, _ = self._call(
            self.owner, "backup", {"action": "restore", "backup_path": backup["backup_path"], "target_path": str(existing)}
        )
        self.assertEqual(status, 409, body)
        self.assertEqual(existing.read_bytes(), b"sentinel")

        status, body, _ = self._call(
            self.owner, "backup", {"action": "restore", "backup_path": backup["backup_path"], "target_path": str(self.db)}
        )
        self.assertEqual(status, 403, body)


def _mode_for(test):
    from backend.test_f3_ext_migration import _mode

    return _mode()


if __name__ == "__main__":
    unittest.main()