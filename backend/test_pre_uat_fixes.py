"""Regression tests for pre-UAT fixes: revenue excludes change, catalog id 0."""

from __future__ import annotations

import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone

from backend import schema
from backend.database import connect_validated
from backend.test_f3_ext_migration import _ExtBase, _mode, _site

JAKARTA = timezone(timedelta(hours=7))


class PreUatFixTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db, schema_version=7)
        with closing(connect_validated(self.db)) as d, d:
            # Ensure catalog id 0 is a valid shared_pool sellable package.
            d.execute(
                "insert or ignore into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(0,'Dimsum Mentai',33000,'PLAJU','paket','pcs',1,'shared_pool',0)"
            )
            d.execute(
                "update catalog set name='Dimsum Mentai',price=33000,type='paket',unit='pcs',"
                "is_active=1,stock_mode='shared_pool',is_internal=0 where id=0"
            )
            d.execute(
                "insert or ignore into package_composition(package_id,component_id,quantity) values(0,5,8)"
            )
            d.execute(
                "update package_composition set quantity=8 where package_id=0 and component_id=5"
            )
            # Ensure internal component exists and has enough opening stock.
            d.execute(
                "insert or ignore into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(5,'Stok Gabungan Dimsum',0,'PLAJU','paket','pcs',1,'independent',1)"
            )
            d.execute(
                "update catalog set stock_mode='independent',is_internal=1,is_active=1 where id=5"
            )
            if not d.execute("select 1 from stock_movement where catalog_id=5 and type='awal'").fetchone():
                d.execute(
                    "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                    "values('PLAJU',5,'awal',75,'sistem',NULL,'Stok awal uji')"
                )

    def _today(self) -> str:
        return datetime.now(JAKARTA).date().isoformat()

    def _add_independent(self, catalog_id: int, price: int, stock: int = 100):
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert or ignore into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(?,?,?,'PLAJU','eceran','porsi',1,'independent',0)",
                (catalog_id, f"Produk Uji {catalog_id}", price),
            )
            d.execute(
                "update catalog set name=?,price=?,type='eceran',unit='porsi',is_active=1,stock_mode='independent',"
                "is_internal=0 where id=?",
                (f"Produk Uji {catalog_id}", price, catalog_id),
            )
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',?,'awal',?,'sistem',NULL,'Stok awal uji')",
                (catalog_id, stock),
            )

    def _sale_body(self, shift, key, items, method, cash, qr, received, expected):
        return {
            "key": key,
            "shift": shift,
            "items": items,
            "payment_method": method,
            "cash_amount": cash,
            "qr_amount": qr,
            "received": received,
            "confirmed": True,
            "expected_total": expected,
        }

    def test_tunai_change_excludes_change_and_catalog_zero_sells(self):
        with _site(self.db) as httpd:
            self._httpd = httpd
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, key, [{"catalog_id": 0, "qty": 1}], "Tunai", 50000, 0, 50000, 33000),
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["sale"]["total"], 33000)
            self.assertEqual(body["sale"]["change_due"], 17000)
            self.assertEqual(body["sale"]["items"][0]["catalog_id"], 0)
            self.assertEqual(self._q("select remaining from stock")[0][0], 67)

            day = self._today()
            status, rbody, _ = self._call(owner, "report", {"date": day, "format": "f6"})
            self.assertEqual(status, 200, rbody)
            report = rbody["report"]
            self.assertEqual(report["gross_sales"], 33000)
            self.assertEqual(report["tunai"], 33000)
            self.assertEqual(report["qr"], 0)
            self.assertEqual(report["net_sales"], 33000)
            self.assertEqual(report["transaction_count"], 1)

            status, legacy, _ = self._call(owner, "report", {"date": day})
            self.assertEqual(status, 200, legacy)
            self.assertEqual(legacy["report"]["total"], 33000)
            self.assertEqual(legacy["report"]["tunai"], 33000)
            self.assertEqual(legacy["report"]["qr"], 0)
            self.assertEqual(legacy["report"]["recent_transactions"][0]["total"], 33000)

            status, hbody, _ = self._call(owner, "history", {"action": "list", "limit": 10})
            self.assertEqual(status, 200, hbody)
            self.assertEqual(hbody["items"][0]["total"], 33000)
            self.assertEqual(hbody["items"][0]["net_total"], 33000)

            status, dbody, _ = self._call(owner, "history", {"action": "detail", "sale_key": key})
            self.assertEqual(status, 200, dbody)
            self.assertEqual(dbody["totals"]["gross"], 33000)
            self.assertEqual(dbody["totals"]["net"], 33000)

            status, shbody, _ = self._call(owner, "shift-history", {"date": day})
            self.assertEqual(status, 200, shbody)
            shift_row = next(r for r in shbody["items"] if int(r["id"]) == int(shift))
            self.assertEqual(shift_row["gross_sales"], 33000)
            self.assertEqual(shift_row["cash_sales"], 33000)
            self.assertEqual(shift_row["qr_sales"], 0)

            with closing(connect_validated(self.db)) as d:
                summary = d.execute(
                    "select cash_sales,qr_sales,expected from summary where id=?", (shift,)
                ).fetchone()
            self.assertEqual((summary["cash_sales"], summary["qr_sales"], summary["expected"]), (33000, 0, 33000))

            status, pbody, _ = self._call(kasir, "preview-close", {"shift": shift, "expenses": 0})
            self.assertEqual(status, 200, pbody)
            self.assertEqual(pbody["cash_sales"], 33000)
            self.assertEqual(pbody["qr_sales"], 0)
            self.assertEqual(pbody["expected"], 33000)

            status, raw, headers = self._http_post_raw(
                owner, "report-export-pdf", {"date": day}
            )
            self.assertEqual(status, 200)
            self.assertEqual(headers.get("Content-Type"), "application/pdf")
            self.assertTrue(raw.startswith(b"%PDF"))

    def test_qris_and_combination_with_change_and_refund_limits(self):
        self._add_independent(300, 10000, 100)
        with _site(self.db) as httpd:
            self._httpd = httpd
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            shift = self._open_shift(kasir)
            day = self._today()

            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, str(uuid.uuid4()), [{"catalog_id": 300, "qty": 1}],
                                "QRIS", 0, 10000, 10000, 10000),
            )
            self.assertEqual(status, 200, body)
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, str(uuid.uuid4()), [{"catalog_id": 300, "qty": 2}],
                                "Kombinasi", 13000, 12000, 25000, 20000),
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["sale"]["total"], 20000)
            self.assertEqual(body["sale"]["change_due"], 5000)

            status, rbody, _ = self._call(owner, "report", {"date": day, "format": "f6"})
            self.assertEqual(status, 200, rbody)
            report = rbody["report"]
            self.assertEqual(report["gross_sales"], 30000)
            self.assertEqual(report["tunai"], 8000)
            self.assertEqual(report["qr"], 22000)
            self.assertEqual(report["net_sales"], 30000)

            # Cash refund of 10000 exceeds the 8000 cash actually collected on
            # the combination sale (QRIS 12000, change 5000).
            combo_sale_id = body["sale"]["id"]
            status, cbody, _ = self._call(
                owner,
                "correction",
                {
                    "action": "add",
                    "operation_id": "fix-combo-refund",
                    "reference_type": "sale",
                    "reference_id": combo_sale_id,
                    "reason": "Retur uji",
                    "act_koreksi": "retur",
                    "refund_method": "Tunai",
                    "items": [{"catalog_id": 300, "qty": 1, "refund_method": "Tunai"}],
                },
            )
            self.assertEqual(status, 422, cbody)
            self.assertEqual(cbody["code"], "REFUND_EXCEEDS_PAID")

    def test_tunai_partial_and_full_refund_with_change(self):
        self._add_independent(301, 10000, 100)
        with _site(self.db) as httpd:
            self._httpd = httpd
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            shift = self._open_shift(kasir)
            day = self._today()
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, str(uuid.uuid4()), [{"catalog_id": 301, "qty": 2}],
                                "Tunai", 50000, 0, 50000, 20000),
            )
            self.assertEqual(status, 200, body)
            sale_id = body["sale"]["id"]

            status, c1, _ = self._call(
                owner,
                "correction",
                {
                    "action": "add", "operation_id": "fix-partial", "reference_type": "sale",
                    "reference_id": sale_id, "reason": "Retur sebagian", "act_koreksi": "retur",
                    "refund_method": "Tunai",
                    "items": [{"catalog_id": 301, "qty": 1, "refund_method": "Tunai"}],
                },
            )
            self.assertEqual(status, 200, c1)
            self.assertEqual(c1["correction"]["refund_amount"], 10000)
            status, c2, _ = self._call(
                owner,
                "correction",
                {
                    "action": "add", "operation_id": "fix-full", "reference_type": "sale",
                    "reference_id": sale_id, "reason": "Batal sisa", "act_koreksi": "batal",
                    "refund_method": "Tunai",
                    "items": [{"catalog_id": 301, "qty": 1, "refund_method": "Tunai"}],
                },
            )
            self.assertEqual(status, 200, c2)
            self.assertEqual(c2["correction"]["refund_amount"], 10000)
            self.assertEqual(self._q("select status from sale where id=?", (sale_id,))[0][0], "batal")
            status, rbody, _ = self._call(owner, "report", {"date": day, "format": "f6"})
            report = rbody["report"]
            self.assertEqual((report["gross_sales"], report["tunai"], report["qr"], report["refund_total"], report["net_sales"]),
                             (20000, 20000, 0, 20000, 0))

    def test_catalog_zero_validation_rejects_bad_products(self):
        self._add_independent(302, 10000, 2)
        with _site(self.db) as httpd:
            self._httpd = httpd
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            shift = self._open_shift(kasir)
            cases = [
                (-1, 422, "INVALID_ITEM"),
                (999999, 422, "INVALID_PRODUCT"),
                (5, 422, "INVALID_PRODUCT"),
            ]
            for cid, expected_status, expected_code in cases:
                key = str(uuid.uuid4())
                status, body, _ = self._call(
                    kasir,
                    "sale",
                    self._sale_body(shift, key, [{"catalog_id": cid, "qty": 1}], "Tunai", 20000, 0, 20000, 10000),
                )
                self.assertEqual(status, expected_status, (cid, body))
                self.assertEqual(body.get("code"), expected_code, (cid, body))
                self.assertEqual(self._q("select count(*) from sale where id=?", (key,))[0][0], 0)
            with closing(connect_validated(self.db)) as d, d:
                d.execute("update catalog set is_active=0 where id=302")
            key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, key, [{"catalog_id": 302, "qty": 1}], "Tunai", 20000, 0, 20000, 10000),
            )
            self.assertEqual(status, 422, body)
            self.assertEqual(body.get("code"), "INVALID_PRODUCT")
            with closing(connect_validated(self.db)) as d, d:
                d.execute("update catalog set is_active=1 where id=302")
            key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, key, [{"catalog_id": 302, "qty": 5}], "Tunai", 50000, 0, 50000, 50000),
            )
            self.assertIn(status, (409, 422), body)
            self.assertEqual(body.get("code"), "INSUFFICIENT_STOCK")
            # Owner-only PDF still works; kasir gets 403.
            status, raw, headers = self._http_post_raw(kasir, "report-export-pdf", {"date": self._today()})
            self.assertEqual(status, 403)

    def _http_post_raw(self, auth, op, body):
        import http.client
        import json
        from contextlib import closing as _closing

        data = json.dumps(body).encode()
        headers = {
            "Origin": "http://localhost:54173",
            "Content-Type": "application/json",
            "Cookie": auth["Cookie"],
            "X-CSRF-Token": auth["X-CSRF-Token"],
        }
        with _closing(http.client.HTTPConnection(*self._httpd.server_address, timeout=30)) as conn:
            conn.request("POST", "/api/" + op, data, headers)
            res = conn.getresponse()
            raw = res.read()
            hdrs = {k: v for k, v in res.getheaders()}
        return res.status, raw, hdrs
