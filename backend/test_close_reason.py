"""Targeted tests for close-shift difference reason policy (FIX-05).

Contract: reason is required only when there is a stock difference against the
projected audit quantity or a cash difference. The reason is traceable to
duty_inventory_count / stock_discrepancy; no automatic stock adjustment is
created by closing a shift with a difference.
"""

from __future__ import annotations

from contextlib import closing

from backend import schema
from backend.database import connect_validated
from backend.test_f3_ext_migration import _ExtBase, _mode, _site


class CloseReasonTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db, schema_version=7)
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert or ignore into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(5,'Stok Gabungan Dimsum',0,'PLAJU','paket','pcs',1,'independent',1)"
            )
            d.execute(
                "insert or ignore into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(400,'Produk Holder Uji',10000,'PLAJU','eceran','porsi',1,'independent',0)"
            )
            if not d.execute("select 1 from stock_movement where catalog_id=5 and type='awal'").fetchone():
                d.execute(
                    "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                    "values('PLAJU',5,'awal',75,'sistem',NULL,'Stok awal uji')"
                )
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',400,'awal',50,'sistem',NULL,'Stok awal uji')"
            )

    def _balance(self, cid: int) -> int:
        return int(
            self._q(
                "select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity else -quantity end),0) "
                "from stock_movement where branch_id='PLAJU' and catalog_id=?",
                (cid,),
            )[0][0]
        )

    def _open(self, auth, counts: dict[int, int], float_cash: int = 0) -> int:
        status, body, _ = self._call(
            auth,
            "open",
            {
                "slot": "Pagi",
                "incoming": 0,
                "inventory_counts": [
                    {"catalog_id": cid, "physical_quantity": qty}
                    for cid, qty in sorted(counts.items())
                ],
                "float_cash": float_cash,
            },
        )
        self.assertEqual(status, 200, body)
        return int(self._q("select max(id) from duty")[0][0])

    def _preview(self, auth, duty_id: int, expenses: int = 0) -> dict:
        status, preview, _ = self._call(auth, "preview-close", {"shift": duty_id, "expenses": expenses})
        self.assertEqual(status, 200, preview)
        return preview

    def _close(self, auth, duty_id: int, preview: dict, counts: dict[int, int], *, deposit: int = 0, expenses: int = 0, reason=None, key="close-reason-test"):
        body = {
            "shift": duty_id,
            "physical": counts[5],
            "expenses": expenses,
            "deposit": deposit,
            "idempotency_key": key,
            "preview_expected": preview["expected"],
            "preview_stock": preview["stock"],
            "inventory_counts": [
                {"catalog_id": cid, "physical_quantity": qty}
                for cid, qty in sorted(counts.items())
            ],
            "preview_inventory": [
                {"catalog_id": row["catalog_id"], "system_quantity": row["system_quantity"]}
                for row in preview["inventory"]
            ],
        }
        if reason is not None:
            body["reason"] = reason
        return self._call(auth, "close", body)

    def test_no_difference_allows_empty_reason(self):
        with _site(self.db) as httpd:
            self._httpd = httpd
            kasir = self._login(httpd, "kasir")
            balance5, balance400 = self._balance(5), self._balance(400)
            duty_id = self._open(kasir, {5: balance5, 400: balance400})
            preview = self._preview(kasir, duty_id)
            status, closed, _ = self._close(
                kasir, duty_id, preview, {5: balance5, 400: balance400}, reason="   ", key="close-no-diff"
            )
            self.assertEqual(status, 200, closed)
            self.assertEqual(closed["cash_diff"], 0)
            self.assertEqual(closed["phys_diff"], 0)
            self.assertEqual([d["difference"] for d in closed["inventory_diffs"]], [0, 0])
            self.assertEqual(self._q("select count(*) from stock_discrepancy where duty_id=?", (duty_id,))[0][0], 0)
            rows = self._q(
                "select catalog_id,difference,reason from duty_inventory_count where duty_id=? and stage='close' order by catalog_id",
                (duty_id,),
            )
            self.assertEqual([tuple(r) for r in rows], [(5, 0, None), (400, 0, None)])
            self.assertIsNone(self._q("select cash_diff_reason from duty where id=?", (duty_id,))[0][0])

    def test_positive_stock_difference_requires_reason_and_records_pending_discrepancy(self):
        with _site(self.db) as httpd:
            self._httpd = httpd
            kasir = self._login(httpd, "kasir")
            balance5, balance400 = self._balance(5), self._balance(400)
            duty_id = self._open(kasir, {5: balance5, 400: balance400})
            preview = self._preview(kasir, duty_id)
            movement_before = self._q("select count(*) from stock_movement")[0][0]

            status, rejected, _ = self._close(
                kasir, duty_id, preview, {5: balance5 + 5, 400: balance400}, reason="   ", key="close-pos-diff"
            )
            self.assertEqual(status, 400, rejected)
            self.assertIn("Alasan", rejected["error"])
            self.assertEqual(self._q("select closed from duty where id=?", (duty_id,))[0][0], None)

            status, closed, _ = self._close(
                kasir, duty_id, preview, {5: balance5 + 5, 400: balance400}, reason="  Selisih lebih hitung fisik  ", key="close-pos-diff"
            )
            self.assertEqual(status, 200, closed)
            self.assertEqual(closed["phys_diff"], 5)
            self.assertEqual(closed["cash_diff"], 0)
            diffs = {d["catalog_id"]: d for d in closed["inventory_diffs"]}
            self.assertEqual(diffs[5]["difference"], 5)
            self.assertEqual(diffs[5]["name"], "Stok Gabungan Dimsum")
            self.assertEqual(diffs[400]["difference"], 0)
            self.assertEqual(self._q("select count(*) from stock_movement")[0][0], movement_before)
            self.assertEqual(self._balance(5), balance5)  # no automatic adjustment

            row = self._q(
                "select catalog_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,check_status "
                "from stock_discrepancy where duty_id=?",
                (duty_id,),
            )
            self.assertEqual(len(row), 1)
            self.assertEqual(tuple(row[0]), (5, balance5, balance5 + 5, 5, "Selisih lebih hitung fisik", "pending"))
            counts = self._q(
                "select catalog_id,difference,reason from duty_inventory_count where duty_id=? and stage='close' order by catalog_id",
                (duty_id,),
            )
            self.assertEqual([tuple(r) for r in counts], [(5, 5, "Selisih lebih hitung fisik"), (400, 0, None)])

    def test_negative_stock_difference_and_cash_difference_store_reason(self):
        with _site(self.db) as httpd:
            self._httpd = httpd
            kasir = self._login(httpd, "kasir")
            balance5, balance400 = self._balance(5), self._balance(400)
            duty_id = self._open(kasir, {5: balance5, 400: balance400}, float_cash=50000)
            preview = self._preview(kasir, duty_id)
            self.assertEqual(preview["expected"], 50000)

            status, rejected, _ = self._close(
                kasir, duty_id, preview, {5: balance5 - 4, 400: balance400}, deposit=45000, reason="\t\n", key="close-neg-diff"
            )
            self.assertEqual(status, 400, rejected)

            reason = "Kurang 4 porsi dan kas kurang 5000"
            status, closed, _ = self._close(
                kasir, duty_id, preview, {5: balance5 - 4, 400: balance400}, deposit=45000, reason=f"  {reason}  ", key="close-neg-diff"
            )
            self.assertEqual(status, 200, closed)
            self.assertEqual(closed["cash_diff"], -5000)
            self.assertEqual(closed["phys_diff"], -4)
            self.assertEqual(self._q("select cash_diff_reason from duty where id=?", (duty_id,))[0][0], reason)
            disc = self._q(
                "select catalog_id,diff,reason,check_status from stock_discrepancy where duty_id=?",
                (duty_id,),
            )
            self.assertEqual([tuple(r) for r in disc], [(5, -4, reason, "pending")])
            counts = self._q(
                "select catalog_id,difference,reason from duty_inventory_count where duty_id=? and stage='close' order by catalog_id",
                (duty_id,),
            )
            self.assertEqual([tuple(r) for r in counts], [(5, -4, reason), (400, 0, None)])
            self.assertEqual(self._balance(5), balance5)

    def test_cash_only_difference_requires_reason_and_creates_no_stock_discrepancy(self):
        with _site(self.db) as httpd:
            self._httpd = httpd
            kasir = self._login(httpd, "kasir")
            balance5, balance400 = self._balance(5), self._balance(400)
            duty_id = self._open(kasir, {5: balance5, 400: balance400}, float_cash=50000)
            preview = self._preview(kasir, duty_id)
            self.assertEqual(preview["expected"], 50000)
            movement_before = self._q("select count(*) from stock_movement")[0][0]

            status, rejected, _ = self._close(
                kasir, duty_id, preview,
                {5: balance5, 400: balance400}, deposit=55000, reason="   ", key="close-cash-only-whitespace",
            )
            self.assertEqual(status, 400, rejected)
            self.assertIn("Alasan", rejected["error"])

            reason = "Kurang setoran kas; penyebab belum diketahui"
            status, closed, _ = self._close(
                kasir, duty_id, preview,
                {5: balance5, 400: balance400}, deposit=55000, reason=f"  {reason}  ", key="close-cash-only",
            )
            self.assertEqual(status, 200, closed)
            self.assertEqual(closed["cash_diff"], 5000)
            self.assertEqual(closed["phys_diff"], 0)
            self.assertEqual(
                self._q("select cash_diff_reason from duty where id=?", (duty_id,))[0][0],
                reason,
            )
            self.assertEqual(self._q("select count(*) from stock_discrepancy where duty_id=?", (duty_id,))[0][0], 0)
            counts = self._q(
                "select catalog_id,difference,reason from duty_inventory_count where duty_id=? and stage='close' order by catalog_id",
                (duty_id,),
            )
            self.assertEqual([tuple(r) for r in counts], [(5, 0, None), (400, 0, None)])
            self.assertEqual(self._balance(5), balance5)
            self.assertEqual(self._balance(400), balance400)
            self.assertEqual(self._q("select count(*) from stock_movement")[0][0], movement_before)

    def test_multiple_holders_each_have_traceable_reason(self):
        with _site(self.db) as httpd:
            self._httpd = httpd
            kasir = self._login(httpd, "kasir")
            balance5, balance400 = self._balance(5), self._balance(400)
            duty_id = self._open(kasir, {5: balance5, 400: balance400})
            preview = self._preview(kasir, duty_id)
            reason = "Dua holder selisih; perlu pemeriksaan Owner"
            status, closed, _ = self._close(
                kasir, duty_id, preview,
                {5: balance5 - 3, 400: balance400 + 5},
                reason=reason, key="close-multi-holder-diff",
            )
            self.assertEqual(status, 200, closed)
            diffs = {d["catalog_id"]: d for d in closed["inventory_diffs"]}
            self.assertEqual((diffs[5]["difference"], diffs[400]["difference"]), (-3, 5))
            self.assertEqual((diffs[5]["name"], diffs[400]["name"]), ("Stok Gabungan Dimsum", "Produk Holder Uji"))
            disc = self._q(
                "select catalog_id,diff,reason,check_status from stock_discrepancy where duty_id=? order by catalog_id",
                (duty_id,),
            )
            self.assertEqual(
                [tuple(r) for r in disc],
                [(5, -3, reason, "pending"), (400, 5, reason, "pending")],
            )
            counts = self._q(
                "select catalog_id,difference,reason from duty_inventory_count where duty_id=? and stage='close' order by catalog_id",
                (duty_id,),
            )
            self.assertEqual([tuple(r) for r in counts], [(5, -3, reason), (400, 5, reason)])
            self.assertEqual(self._balance(5), balance5)
            self.assertEqual(self._balance(400), balance400)
