"""Regression tests for additive chart aggregation (P3) and report consistency."""

from __future__ import annotations

from contextlib import closing

from backend import schema
from backend.database import connect_validated
from backend.test_f3_ext_migration import _ExtBase, _mode, _site


class ReportChartsTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db, schema_version=7)
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert or ignore into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(5,'Stok Gabungan Dimsum',0,'PLAJU','paket','pcs',1,'independent',1)"
            )
            for cid, name, price in ((100, "Produk A", 10000), (101, "Produk B", 5000)):
                d.execute(
                    "insert or ignore into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                    "values(?,?,?,'PLAJU','eceran','porsi',1,'untracked',0)",
                    (cid, name, price),
                )
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',5,'awal',500,'sistem',NULL,'Stok awal uji')"
            )

    def _duty(self, opened="2026-12-18 08:00:00") -> int:
        with closing(connect_validated(self.db)) as d, d:
            return int(
                d.execute(
                    "insert into duty(user,slot,opened,sys_open,phys_open,float_cash) "
                    "values('kasir','Pagi',?,0,0,0)",
                    (opened,),
                ).lastrowid
            )

    def _sale(self, sale_id: str, duty_id: int, method: str, total: int, cash: int, qr: int,
              created: str, items: list[tuple[int, str, int]], status: str = "aktif"):
        legacy = "QRIS" if method == "QRIS" else "Tunai"
        received = cash + qr
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into sale(id,duty_id,seller,branch_id,menu,qty,method,received,created,"
                "payment_method,cash_amount,qr_amount,status,confirmed,idempotency_key,fingerprint) "
                "values(?,?,'kasir','PLAJU',0,?,?,?,?,?,?,?,?,1,?,?)",
                (
                    sale_id, duty_id, sum(qty for _, _, qty in items), legacy, received, created,
                    method, cash, qr, status, sale_id, "test-fingerprint",
                ),
            )
            for cid, name, qty in items:
                price = 10000 if cid == 100 else 5000
                d.execute(
                    "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal,historical_name) "
                    "values(?,?,?,?,?,?)",
                    (sale_id, cid, qty, price, price * qty, name),
                )

    def _refund(self, correction_id: int, sale_id: str, catalog_id: int, amount: int, when: str):
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into correction(id,operation_id,reference_type,reference_id,reason,actor,time,"
                "act_koreksi,refund_method,refund_amount,payload_fingerprint) "
                "values(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    correction_id, f"op-{correction_id}", "sale", sale_id, "Retur uji", "owner",
                    when, "retur", "Tunai", amount, "test-fingerprint",
                ),
            )
            d.execute(
                "insert into correction_item(correction_id,sale_id,catalog_id,qty,refund_method,"
                "refund_amount,stock_movement_id,direction) values(?,?,?,1,'Tunai',?,NULL,NULL)",
                (correction_id, sale_id, catalog_id, amount),
            )

    def _sum_chart(self, charts, field):
        return sum(int(point[field]) for point in charts["timeline"])

    def test_daily_hourly_charts_match_report_totals_and_refund_bucket(self):
        duty_id = self._duty("2026-12-18 08:00:00")
        # Kombinasi: total 20000, QRIS 12000, cash collected 8000 (tendered 13000 + change 5000)
        self._sale("S1", duty_id, "Kombinasi", 20000, 13000, 12000, "2026-12-18T09:10:00+07:00",
                   [(100, "Produk A", 2)])
        self._sale("S2", duty_id, "Tunai", 10000, 10000, 0, "2026-12-18T09:45:00+07:00",
                   [(100, "Produk A", 1)])
        self._sale("S3", duty_id, "QRIS", 5000, 0, 5000, "2026-12-18T14:30:00+07:00",
                   [(101, "Produk B", 1)])
        self._refund(1, "S2", 100, 5000, "2026-12-18T10:15:00+07:00")

        with _site(self.db) as httpd:
            self._httpd = httpd
            owner = self._login(httpd, "owner")
            status, body, _ = self._call(owner, "report", {"date": "2026-12-18", "format": "f6"})
            self.assertEqual(status, 200, body)
            report = body["report"]
            self.assertEqual(report["gross_sales"], 35000)
            self.assertEqual(report["tunai"], 18000)
            self.assertEqual(report["qr"], 17000)
            self.assertEqual(report["refund_total"], 5000)
            self.assertEqual(report["net_sales"], 30000)
            self.assertEqual(report["transaction_count"], 3)

            charts = report["charts"]
            self.assertEqual(charts["timezone"], "Asia/Jakarta")
            self.assertEqual(charts["granularity"], "hour")
            self.assertEqual(len(charts["timeline"]), 24)
            self.assertEqual(self._sum_chart(charts, "gross"), report["gross_sales"])
            self.assertEqual(self._sum_chart(charts, "tunai"), report["tunai"])
            self.assertEqual(self._sum_chart(charts, "qr"), report["qr"])
            self.assertEqual(self._sum_chart(charts, "refund"), report["refund_total"])
            self.assertEqual(self._sum_chart(charts, "net"), report["net_sales"])
            self.assertEqual(self._sum_chart(charts, "transactions"), report["transaction_count"])

            hour9 = next(p for p in charts["timeline"] if p["label"] == "09:00")
            self.assertEqual((hour9["gross"], hour9["tunai"], hour9["qr"], hour9["transactions"]),
                             (30000, 18000, 12000, 2))
            hour10 = next(p for p in charts["timeline"] if p["label"] == "10:00")
            self.assertEqual((hour10["gross"], hour10["refund"], hour10["net"]), (0, 5000, -5000))
            hour14 = next(p for p in charts["timeline"] if p["label"] == "14:00")
            self.assertEqual((hour14["gross"], hour14["qr"]), (5000, 5000))

            self.assertEqual(charts["payment_composition"], {"tunai": 18000, "qr": 17000, "total": 35000})
            self.assertEqual(charts["gross_vs_net"], {"gross": 35000, "net": 30000})
            self.assertEqual(charts["top_products"][0]["name"], "Produk A")
            self.assertEqual(charts["top_products"][0]["quantity"], 3)
            self.assertEqual(charts["top_products"][0]["subtotal"], 30000)
            self.assertLessEqual(len(charts["top_products"]), 10)

    def test_monthly_daily_charts_zero_fill_and_empty_period(self):
        duty_id = self._duty("2026-12-18 08:00:00")
        self._sale("S1", duty_id, "Tunai", 10000, 10000, 0, "2026-12-18T09:00:00+07:00",
                   [(100, "Produk A", 1)])
        self._sale("S2", duty_id, "QRIS", 5000, 0, 5000, "2026-12-20T11:00:00+07:00",
                   [(101, "Produk B", 1)])
        with _site(self.db) as httpd:
            self._httpd = httpd
            owner = self._login(httpd, "owner")
            status, body, _ = self._call(owner, "report", {"period": "2026-12", "format": "f6"})
            self.assertEqual(status, 200, body)
            report = body["report"]
            charts = report["charts"]
            self.assertEqual(charts["granularity"], "day")
            self.assertEqual(len(charts["timeline"]), 31)
            by_label = {p["label"]: p for p in charts["timeline"]}
            self.assertEqual(by_label["18/12"]["gross"], 10000)
            self.assertEqual(by_label["19/12"]["gross"], 0)
            self.assertEqual(by_label["19/12"]["transactions"], 0)
            self.assertEqual(by_label["20/12"]["qr"], 5000)
            self.assertEqual(self._sum_chart(charts, "gross"), report["gross_sales"])
            self.assertEqual(self._sum_chart(charts, "net"), report["net_sales"])

            # Empty date: zero-filled buckets and zero totals.
            status, empty_body, _ = self._call(owner, "report", {"date": "2026-01-01", "format": "f6"})
            self.assertEqual(status, 200, empty_body)
            empty_report = empty_body["report"]
            self.assertEqual(empty_report["gross_sales"], 0)
            empty_charts = empty_report["charts"]
            self.assertEqual(empty_charts["granularity"], "hour")
            self.assertEqual(len(empty_charts["timeline"]), 24)
            self.assertEqual(self._sum_chart(empty_charts, "gross"), 0)
            self.assertEqual(self._sum_chart(empty_charts, "transactions"), 0)
            self.assertEqual(empty_charts["top_products"], [])
            self.assertEqual(empty_charts["payment_composition"], {"tunai": 0, "qr": 0, "total": 0})

    def test_date_range_includes_end_and_payment_methods_count_combined_once(self):
        duty_id = self._duty("2026-12-18 08:00:00")
        self._sale("S1", duty_id, "Kombinasi", 20000, 8000, 12000, "2026-12-18T09:00:00+07:00",
                   [(100, "Produk A", 2)])
        self._sale("S2", duty_id, "Tunai", 10000, 10000, 0, "2026-12-19T10:00:00+07:00",
                   [(100, "Produk A", 1)])
        self._sale("S3", duty_id, "QRIS", 5000, 0, 5000, "2026-12-20T11:00:00+07:00",
                   [(101, "Produk B", 1)])
        with _site(self.db) as httpd:
            self._httpd = httpd
            owner = self._login(httpd, "owner")
            status, body, _ = self._call(owner, "report", {
                "date_from": "2026-12-18", "date_to": "2026-12-19", "format": "f6",
            })
            self.assertEqual(status, 200, body)
            report = body["report"]
            self.assertEqual(report["gross_sales"], 30000)
            self.assertEqual(report["transaction_count"], 2)
            self.assertEqual(report["date"], None)
            charts = report["charts"]
            self.assertEqual(charts["granularity"], "day")
            self.assertEqual(len(charts["timeline"]), 2)
            self.assertEqual(sum(int(p["gross"]) for p in charts["timeline"]), 30000)

            methods = report["payment_methods"]
            self.assertEqual(methods["Tunai"]["count"], 1)
            self.assertEqual(methods["Tunai"]["total"], 10000)
            self.assertEqual(methods["Kombinasi"]["count"], 1)
            # Kombinasi dicatat sekali: 20000, bukan 20000 + 12000.
            self.assertEqual(methods["Kombinasi"]["total"], 20000)
            self.assertEqual(methods["Kombinasi"]["qr"], 12000)
            self.assertEqual(methods["Kombinasi"]["tunai"], 8000)
            self.assertEqual(methods["QRIS"]["count"], 0)
            self.assertEqual(sum(m["total"] for m in methods.values()), report["gross_sales"])
            self.assertEqual(sum(m["count"] for m in methods.values()), report["transaction_count"])
