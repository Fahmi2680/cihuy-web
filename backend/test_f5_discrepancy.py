"""F5 targeted tests: discrepancy approve/reject/stale/concurrent/recount,
corrections/returns/refunds/idempotency/RBAC, and cashier account management.

All databases are isolated fixtures under .local/test/. The operational database
and the main UAT emulator are never touched.
"""

from __future__ import annotations

import json
import secrets
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from backend import f5, schema
from backend.database import connect_validated
from backend.test_f3_ext_migration import (
    _ExtBase, _get_cookie, _http_req, _mode, _site,
)


class F5DiscrepancyTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db, schema_version=6)
        self._seed_catalog(100, "Uji Habis", 10000, 100)
        self._seed_catalog(101, "Uji Tolak", 10000, 100)
        self._seed_catalog(102, "Uji Recount", 10000, 100)
        self._seed_catalog(103, "Uji Koncur", 10000, 100)
        self._seed_duty()
        self.case_100 = self._seed_case(100, 90, 100, 1)
        self.case_101 = self._seed_case(101, 90, 100, 1)
        self.case_102 = self._seed_case(102, 90, 100, 1)
        self.case_103 = self._seed_case(103, 90, 100, 1)

    # ---------- fixtures ----------
    def _seed_catalog(self, catalog_id: int, name: str, price: int, stock: int,
                     mode: str = "independent", is_internal: int = 0) -> None:
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(?,?,?,'PLAJU','eceran','pcs',1,?,?)",
                (int(catalog_id), name, int(price), mode, int(is_internal)),
            )
            if int(stock):
                d.execute(
                    "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                    "values('PLAJU',?,'awal',?,'sistem','setup','setup uji F5')",
                    (int(catalog_id), int(stock)),
                )

    def _seed_duty(self) -> int:
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into duty(user,slot,sys_open,phys_open,float_cash) "
                "values('kasir','Pagi',0,0,0)"
            )
            return int(d.execute("select max(id) from duty").fetchone()[0])

    def _seed_case(self, catalog_id: int, physical: int, book: int, version: int = 1) -> int:
        duty_id = int(self._q("select max(id) from duty")[0][0])
        with closing(connect_validated(self.db)) as d, d:
            cur = d.execute(
                "insert into stock_discrepancy("
                "duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,reporter,reported_at,"
                "check_status,catalog_id,anchor_physical,anchor_book_stock,case_version"
                ") values(?,?,?,?,?,?,?,'pending',?,?,?,?)",
                (
                    duty_id, int(book), int(physical), int(physical) - int(book),
                    "uji F5", "kasir", "2026-12-17T08:00:00",
                    int(catalog_id), int(physical), int(book), int(version),
                ),
            )
            return int(cur.lastrowid)

    def _stock(self, catalog_id: int) -> int:
        return int(self._q(
            "select coalesce(sum(case type when 'awal' then quantity "
            "when 'masuk' then quantity else -quantity end),0) "
            "from stock_movement where catalog_id=?",
            (int(catalog_id),),
        )[0][0])

    def _case(self, case_id: int) -> dict:
        row = self._q(
            "select check_status,case_version,anchor_physical,anchor_book_stock,"
            "resolved_by,resolved_at,resolution_reason,correction_ref_id "
            "from stock_discrepancy where id=?",
            (int(case_id),),
        )[0]
        return {
            "check_status": row[0], "case_version": row[1],
            "anchor_physical": row[2], "anchor_book_stock": row[3],
            "resolved_by": row[4], "resolved_at": row[5],
            "resolution_reason": row[6], "correction_ref_id": row[7],
        }

    def _movements(self, catalog_id: int) -> list[tuple]:
        return self._q(
            "select id,type,quantity,actor,reference_id from stock_movement "
            "where catalog_id=? order by id",
            (int(catalog_id),),
        )

    def _events(self, case_id: int) -> list[tuple]:
        return self._q(
            "select event,actor,case_version,book_snapshot,projected_snapshot,"
            "pending_delta,physical_snapshot,note,correction_ref_id "
            "from stock_discrepancy_event where discrepancy_id=? order by id",
            (int(case_id),),
        )

    def _server(self):
        httpd_cm = _site(self.db)
        httpd = httpd_cm.__enter__()
        self.addCleanup(httpd_cm.__exit__, None, None, None)
        self._httpd = httpd
        return httpd

    def _owner(self):
        return self._login(self._httpd, "owner")

    def _kasir(self):
        return self._login(self._httpd, "kasir")

    def _call(self, auth, op, body):
        status, body, _ = super()._call(auth, op, body)
        return status, body

    # ---------- approve / authorization / stale ----------
    def test_owner_approve_applies_one_adjustment_and_audit(self):
        self._server()
        owner = self._owner()
        status, body = self._call(owner, "stock-discrepancy", {"action": "list"})
        self.assertEqual(status, 200, body)
        row = next(x for x in body["discrepancies"] if int(x["id"]) == self.case_100)
        self.assertEqual(row["check_status"], "pending")
        self.assertEqual(row["book_stock"], 100)
        self.assertEqual(row["projected_physical"], 90)
        self.assertEqual(row["pending_delta"], -10)
        self.assertEqual(row["safe_available"], 90)

        status, body = self._call(owner, "stock-discrepancy", {"action": "get", "case_id": self.case_100})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["events"], [])

        status, body = self._call(owner, "stock-discrepancy", {
            "action": "approve",
            "case_id": self.case_100,
            "case_version": 1,
            "anchor_physical": 90,
            "anchor_book_stock": 100,
            "reason": "Selisih terbukti, setor ke kasir",
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["discrepancy"]["check_status"], "approved")
        self.assertEqual(body["discrepancy"]["book_stock"], 90)
        self.assertEqual(body["discrepancy"]["projected_physical"], 90)
        self.assertEqual(body["discrepancy"]["pending_delta"], 0)
        self.assertEqual(body["stock_movement_id"], int(body["discrepancy"]["correction_ref_id"]))
        self.assertEqual(self._stock(100), 90)
        moves = self._movements(100)
        self.assertEqual(len(moves), 2)  # initial 100 + one adjustment
        self.assertEqual(moves[-1][1], "penyesuaian")
        self.assertEqual(moves[-1][2], 10)
        self.assertEqual(moves[-1][3], "owner")
        events = self._events(self.case_100)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0][0], "approve")
        self.assertEqual(events[0][1], "owner")
        self.assertEqual(events[0][2], 1)
        self.assertEqual(events[0][6], 90)
        self.assertEqual(events[0][8], str(body["stock_movement_id"]))

    def test_kasir_cannot_approve_reject_or_recount(self):
        self._server()
        kasir = self._kasir()
        # The discrepancy workflow is owner-only, including read access.
        status, body = self._call(kasir, "stock-discrepancy", {"action": "list"})
        self.assertEqual(status, 403)
        status, body = self._call(kasir, "stock-discrepancy", {"action": "get", "case_id": self.case_100})
        self.assertEqual(status, 403)
        for action, payload in (
            ("approve", {"case_id": self.case_100, "case_version": 1,
                         "anchor_physical": 100, "anchor_book_stock": 100}),
            ("reject", {"case_id": self.case_100, "case_version": 1, "reason": "kasir"}),
            ("recount", {"case_id": self.case_100, "physical_quantity": 90}),
        ):
            status, body = self._call(kasir, "stock-discrepancy", {"action": action, **payload})
            self.assertEqual(status, 403, (action, body))
        self.assertEqual(self._stock(100), 100)
        self.assertEqual(self._case(self.case_100)["check_status"], "pending")

    def test_stale_version_and_anchor_do_not_mutate(self):
        self._server()
        owner = self._owner()
        status, body = self._call(owner, "stock-discrepancy", {
            "action": "approve", "case_id": self.case_100, "case_version": 0,
            "anchor_physical": 100, "anchor_book_stock": 100,
        })
        self.assertEqual(status, 409)
        self.assertEqual(body["code"], "STALE_CASE_VERSION")
        self.assertEqual(self._stock(100), 100)
        self.assertEqual(self._case(self.case_100)["check_status"], "pending")
        self.assertEqual(self._events(self.case_100), [])

        status, body = self._call(owner, "stock-discrepancy", {
            "action": "approve", "case_id": self.case_100, "case_version": 1,
            "anchor_physical": 999, "anchor_book_stock": 100,
        })
        self.assertEqual(status, 409)
        self.assertEqual(body["code"], "ANCHOR_CHANGED")
        self.assertEqual(self._stock(100), 100)
        self.assertEqual(self._case(self.case_100)["check_status"], "pending")
        # Failed stale/anchor attempts must not write audit rows.
        self.assertEqual(self._events(self.case_100), [])

        status, body = self._call(owner, "stock-discrepancy", {
            "action": "approve", "case_id": self.case_100, "case_version": 1,
            "anchor_physical": 90, "anchor_book_stock": 100,
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(self._stock(100), 90)
        self.assertEqual(len(self._events(self.case_100)), 1)
        self.assertEqual(self._events(self.case_100)[0][0], "approve")

    # ---------- reject / recount ----------
    def test_reject_no_movement_and_recount_outcomes(self):
        self._server()
        owner = self._owner()

        # reject requires a reason and must not mutate on a missing reason
        status, body = self._call(owner, "stock-discrepancy", {
            "action": "reject", "case_id": self.case_101, "case_version": 1, "reason": "",
        })
        self.assertEqual(status, 422)
        self.assertEqual(body["code"], "REASON_REQUIRED")
        self.assertEqual(self._stock(101), 100)
        self.assertEqual(self._case(self.case_101)["check_status"], "pending")

        # reject -> recount_required, no movement, safe unchanged
        status, body = self._call(owner, "stock-discrepancy", {
            "action": "reject", "case_id": self.case_101, "case_version": 1,
            "reason": "Barang rusak, perlu hitung ulang",
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["discrepancy"]["check_status"], "recount_required")
        self.assertEqual(body["discrepancy"]["pending_delta"], -10)
        self.assertEqual(body["discrepancy"]["safe_available"], 90)
        self.assertEqual(self._stock(101), 100)
        self.assertEqual(len(self._movements(101)), 1)  # only initial
        self.assertEqual(self._case(self.case_101)["resolved_by"], "owner")
        self.assertEqual(self._case(self.case_101)["resolution_reason"], "Barang rusak, perlu hitung ulang")
        self.assertEqual([e[0] for e in self._events(self.case_101)], ["reject"])

        # recount == book -> reconciled_without_adjustment, no movement
        status, body = self._call(owner, "stock-discrepancy", {
            "action": "recount", "case_id": self.case_101, "physical_quantity": 100,
            "note": "Hitung ulang sesuai buku",
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["discrepancy"]["check_status"], "reconciled_without_adjustment")
        self.assertEqual(body["discrepancy"]["anchor_physical"], 100)
        self.assertEqual(body["discrepancy"]["anchor_book_stock"], 100)
        self.assertEqual(body["discrepancy"]["pending_delta"], 0)
        self.assertEqual(self._stock(101), 100)
        self.assertEqual(len(self._movements(101)), 1)
        self.assertEqual(self._case(self.case_101)["case_version"], 2)
        self.assertEqual([e[0] for e in self._events(self.case_101)], ["reject", "recount_reconciled"])

        # recount == projected -> pending resubmit
        status, body = self._call(owner, "stock-discrepancy", {
            "action": "reject", "case_id": self.case_102, "case_version": 1,
            "reason": "Perlu hitung ulang",
        })
        self.assertEqual(status, 200, body)
        status, body = self._call(owner, "stock-discrepancy", {
            "action": "recount", "case_id": self.case_102, "physical_quantity": 90,
            "note": "Fisik 90",
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["discrepancy"]["check_status"], "pending")
        self.assertEqual(body["discrepancy"]["case_version"], 2)
        self.assertEqual(body["discrepancy"]["anchor_physical"], 90)
        self.assertEqual(body["discrepancy"]["anchor_book_stock"], 100)
        self.assertEqual(body["discrepancy"]["pending_delta"], -10)
        self.assertEqual(self._stock(102), 100)
        # recount only from recount_required in the canonical reject flow
        status, body = self._call(owner, "stock-discrepancy", {
            "action": "recount", "case_id": self.case_102, "physical_quantity": 90,
        })
        self.assertEqual(status, 409)
        self.assertEqual(body["code"], "RECOUNT_NOT_REQUIRED")

        # recount different -> anchor update, still pending
        status, body = self._call(owner, "stock-discrepancy", {
            "action": "reject", "case_id": self.case_103, "case_version": 1,
            "reason": "Perlu hitung ulang",
        })
        self.assertEqual(status, 200, body)
        status, body = self._call(owner, "stock-discrepancy", {
            "action": "recount", "case_id": self.case_103, "physical_quantity": 85,
            "note": "Fisik 85",
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["discrepancy"]["check_status"], "pending")
        self.assertEqual(body["discrepancy"]["anchor_physical"], 85)
        self.assertEqual(body["discrepancy"]["anchor_book_stock"], 100)
        self.assertEqual(body["discrepancy"]["pending_delta"], -15)
        self.assertEqual(body["discrepancy"]["safe_available"], 85)
        self.assertEqual(self._stock(103), 100)

        # resubmit with the new version
        status, body = self._call(owner, "stock-discrepancy", {
            "action": "approve", "case_id": self.case_103, "case_version": 2,
            "anchor_physical": 85, "anchor_book_stock": 100,
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(self._stock(103), 85)
        self.assertEqual(len(self._movements(103)), 2)  # initial + one adjustment

    # ---------- concurrency / atomicity ----------
    def test_concurrent_approval_only_one_adjustment(self):
        self._server()
        owner = self._owner()
        # Directly exercise the backend transaction with concurrent callers.
        case_id = self.case_103
        barrier = threading.Barrier(2)

        def attempt(_):
            barrier.wait()
            return f5.approve_discrepancy(
                str(self.db), {"user": "owner", "role": "owner"},
                case_id, 1, "konkuren", 90, 100,
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, range(2)))
        statuses = sorted(r[0] for r in results)
        self.assertEqual(statuses, [200, 409], results)
        self.assertEqual(self._stock(103), 90)
        self.assertEqual(len(self._movements(103)), 2)  # initial + exactly one adjustment
        self.assertEqual(self._case(case_id)["check_status"], "approved")
        # The loser must not append a second audit event or movement.
        events = self._events(case_id)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0][0], "approve")


class F5CorrectionTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db, schema_version=6)
        self._seed_catalog(100, "Uji Jual", 10000, 100)
        self._seed_catalog(200, "Uji Untracked", 5000, 50, mode="untracked")
        self._seed_duty()
        self.sale_1 = self._seed_sale("S1", 100, 2, 10000, 20000)
        self.sale_2 = self._seed_sale("S2", 100, 2, 10000, 10000, qr=10000)
        self.sale_3 = self._seed_sale("S3", 200, 1, 5000, 5000)
        self.sale_4 = self._seed_sale("S4", 0, 1, 50000, 50000)
        self.sale_5 = self._seed_sale("S5", 100, 2, 10000, 20000)
        self.sale_6 = self._seed_sale("S6", 200, 1, 5000, 5000)
        self.sale_7 = self._seed_sale("S7", 100, 1, 10000, 10000)
        self.sale_8 = self._seed_sale("S8", 100, 2, 10000, 20000)

    def _seed_catalog(self, catalog_id: int, name: str, price: int, stock: int,
                     mode: str = "independent", is_internal: int = 0) -> None:
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(?,?,?,'PLAJU','eceran','pcs',1,?,?)",
                (int(catalog_id), name, int(price), mode, int(is_internal)),
            )
            if int(stock):
                d.execute(
                    "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                    "values('PLAJU',?,'awal',?,'sistem','setup','setup uji F5')",
                    (int(catalog_id), int(stock)),
                )

    def _seed_duty(self) -> int:
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into duty(user,slot,sys_open,phys_open,float_cash) "
                "values('kasir','Pagi',0,0,0)"
            )
            return int(d.execute("select max(id) from duty").fetchone()[0])

    def _seed_sale(self, sale_id: str, catalog_id: int, qty: int, price: int,
                   cash: int, qr: int = 0) -> str:
        method = "QRIS" if cash == 0 and qr > 0 else ("Kombinasi" if qr > 0 else "Tunai")
        legacy_method = "QRIS" if method == "QRIS" else "Tunai"
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into sale(id,menu,qty,method,received,duty_id,seller,branch_id,"
                "payment_method,cash_amount,qr_amount,status) "
                "values(?,?,?,?,?,(select max(id) from duty),'kasir','PLAJU',?,?,?, 'aktif')",
                (sale_id, "uji", int(qty), legacy_method, int(cash + qr), method, int(cash), int(qr)),
            )
            d.execute(
                "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) "
                "values(?,?,?,?,?)",
                (sale_id, int(catalog_id), int(qty), int(price), int(price) * int(qty)),
            )
        return sale_id

    def _stock(self, catalog_id: int) -> int:
        return int(self._q(
            "select coalesce(sum(case type when 'awal' then quantity "
            "when 'masuk' then quantity else -quantity end),0) "
            "from stock_movement where catalog_id=?",
            (int(catalog_id),),
        )[0][0])

    def _corrections(self) -> list[tuple]:
        return self._q("select id,operation_id,act_koreksi,refund_method,refund_amount from correction order by id")

    def _movements(self, catalog_id: int) -> list[tuple]:
        return self._q(
            "select id,type,quantity,actor,reference_id from stock_movement "
            "where catalog_id=? order by id",
            (int(catalog_id),),
        )

    def _server(self):
        httpd_cm = _site(self.db)
        httpd = httpd_cm.__enter__()
        self.addCleanup(httpd_cm.__exit__, None, None, None)
        self._httpd = httpd
        return httpd

    def _owner(self):
        return self._login(self._httpd, "owner")

    def _kasir(self):
        return self._login(self._httpd, "kasir")

    def _call(self, auth, op, body):
        status, body, _ = super()._call(auth, op, body)
        return status, body

    def _return_body(self, operation_id: str, sale_id: str, qty: int,
                     method: str = "Tunai", act: str = "retur",
                     items: list[dict] | None = None,
                     catalog_id: int = 100) -> dict:
        return {
            "action": "add",
            "operation_id": operation_id,
            "reference_type": "sale",
            "reference_id": sale_id,
            "reason": "Retur pelanggan",
            "act_koreksi": act,
            "refund_method": method,
            "items": items if items is not None else [
                {"catalog_id": catalog_id, "qty": qty, "refund_method": method}
            ],
        }

    def _seed_packages_sale(
        self,
        sale_id: str,
        packages: list[tuple[int, int, int]],
        cash: int,
        component_qty: int,
        *,
        include_movement: bool = True,
        extra_items: list[tuple[int, int, int]] | None = None,
        extra_movements: list[tuple[int, int]] | None = None,
    ) -> None:
        with closing(connect_validated(self.db)) as d, d:
            total_qty = sum(qty for _, _, qty in packages) + sum(qty for _, _, qty in (extra_items or []))
            d.execute(
                "insert into sale(id,menu,qty,method,received,duty_id,seller,branch_id,"
                "payment_method,cash_amount,qr_amount,status) values("
                "?,1,?,'Tunai',?,(select max(id) from duty),'kasir','PLAJU',"
                "'Tunai',?,0,'aktif')",
                (sale_id, total_qty, cash, cash),
            )
            for catalog_id, price, qty in packages:
                d.execute(
                    "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) "
                    "values(?,?,?,?,?)",
                    (sale_id, catalog_id, qty, price, price * qty),
                )
            for catalog_id, price, qty in (extra_items or []):
                d.execute(
                    "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) "
                    "values(?,?,?,?,?)",
                    (sale_id, catalog_id, qty, price, price * qty),
                )
            if include_movement:
                d.execute(
                    "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                    "values('PLAJU',5,'keluar',?,'kasir',?,'Penjualan paket')",
                    (component_qty, sale_id),
                )
            for catalog_id, qty in (extra_movements or []):
                d.execute(
                    "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                    "values('PLAJU',?,'keluar',?,'kasir',?,'Penjualan eceran')",
                    (catalog_id, qty, sale_id),
                )

    def test_kasir_cannot_create_correction(self):
        self._server()
        kasir = self._kasir()
        status, body = self._call(kasir, "correction", self._return_body("op-kasir", "S1", 1))
        self.assertEqual(status, 403)
        status, body = self._call(kasir, "correction", {"action": "list"})
        self.assertEqual(status, 403)
        self.assertEqual(self._stock(100), 100)
        self.assertEqual(self._corrections(), [])

    def test_owner_return_cash_restores_stock_and_is_idempotent(self):
        self._server()
        owner = self._owner()
        status, body = self._call(owner, "correction", self._return_body("op-retur-1", "S1", 1))
        self.assertEqual(status, 200, body)
        corr = body["correction"]
        self.assertFalse(body["duplicate"])
        self.assertEqual(corr["act_koreksi"], "retur")
        self.assertEqual(corr["refund_method"], "Tunai")
        self.assertEqual(corr["refund_amount"], 10000)
        self.assertEqual(len(corr["items"]), 1)
        self.assertIsNotNone(corr["items"][0]["stock_movement_id"])
        self.assertEqual(self._stock(100), 101)
        self.assertEqual(self._corrections()[0][1], "op-retur-1")

        # The original sale and its items remain untouched.
        sale = tuple(self._q("select id,status,qty from sale where id='S1'")[0])
        self.assertEqual(sale, ("S1", "aktif", 2))
        items = [tuple(row) for row in self._q(
            "select catalog_id,quantity from sale_item where sale_id='S1' order by catalog_id"
        )]
        self.assertEqual(items, [(100, 2)])

        # replay with the same operation_id and payload returns the original
        status, body2 = self._call(owner, "correction", self._return_body("op-retur-1", "S1", 1))
        self.assertEqual(status, 200, body2)
        self.assertTrue(body2["duplicate"])
        self.assertEqual(body2["correction"]["id"], corr["id"])
        self.assertEqual(self._stock(100), 101)
        self.assertEqual(len(self._corrections()), 1)

        # same key, different payload is a conflict, not a second refund
        tampered = self._return_body("op-retur-1", "S1", 1)
        tampered["reason"] = "Alasan berbeda"
        status, body3 = self._call(owner, "correction", tampered)
        self.assertEqual(status, 409)
        self.assertEqual(body3["code"], "IDEMPOTENCY_CONFLICT")
        self.assertEqual(self._stock(100), 101)
        self.assertEqual(len(self._corrections()), 1)

        # stock-adjustment refund on an independent product restores stock without cash
        status, body = self._call(owner, "correction", self._return_body(
            "op-stockadj", "S7", 1, method="Penyesuaian stok",
        ))
        self.assertEqual(status, 200, body)
        self.assertEqual(body["correction"]["refund_method"], "Penyesuaian stok")
        self.assertEqual(body["correction"]["refund_amount"], 0)
        self.assertIsNotNone(body["correction"]["items"][0]["stock_movement_id"])
        self.assertEqual(self._stock(100), 102)

        status, body = self._call(owner, "correction", {"action": "list"})
        self.assertEqual(status, 200, body)
        ops = {row["operation_id"] for row in body["corrections"]}
        self.assertIn("op-retur-1", ops)
        self.assertIn("op-stockadj", ops)
        first = next(row for row in body["corrections"] if row["operation_id"] == "op-retur-1")
        self.assertEqual(first["items"][0]["refund_method"], "Tunai")
        self.assertIsNotNone(first["items"][0]["stock_movement_id"])
        self.assertEqual(first["items"][0]["catalog_name"], "Uji Jual")

    def test_correction_list_pagination_total_and_search(self):
        self._server()
        owner = self._owner()
        for sale_id in ("PS1", "PS2", "PS3"):
            self._seed_sale(sale_id, 100, 1, 10000, 10000)
        for index, sale_id in enumerate(("PS1", "PS2", "PS3"), start=1):
            status, body = self._call(owner, "correction", self._return_body(f"op-page-{index}", sale_id, 1))
            self.assertEqual(status, 200, body)

        status, body = self._call(owner, "correction", {"action": "list", "limit": 2, "offset": 0})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 3)
        self.assertEqual(body["limit"], 2)
        self.assertEqual(body["offset"], 0)
        self.assertEqual(len(body["corrections"]), 2)

        status, body = self._call(owner, "correction", {"action": "list", "limit": 2, "offset": 2})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 3)
        self.assertEqual(len(body["corrections"]), 1)

        status, body = self._call(owner, "correction", {"action": "list", "limit": 20, "offset": 0, "q": "op-page-2"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["corrections"][0]["operation_id"], "op-page-2")

        status, body = self._call(owner, "correction", {"action": "list", "limit": 20, "offset": 0, "act": "retur"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["total"], 3)
        self.assertEqual(len(body["corrections"]), 3)

    def test_concurrent_refunds_and_returns_are_capped(self):
        self._server()
        owner = self._owner()
        self._seed_sale("S10", 100, 1, 10000, 10000)
        self._seed_sale("S11", 100, 2, 10000, 10000, qr=10000)
        before_stock = self._stock(100)
        barrier = threading.Barrier(4)

        def run(operation_id: str, sale_id: str, qty: int):
            barrier.wait()
            return self._call(
                owner, "correction",
                self._return_body(operation_id, sale_id, qty, method="Tunai"),
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [
                pool.submit(run, "op-conc-refund-1", "S10", 1),
                pool.submit(run, "op-conc-refund-2", "S10", 1),
                pool.submit(run, "op-conc-return-1", "S11", 1),
                pool.submit(run, "op-conc-return-2", "S11", 1),
            ]
            results = [future.result() for future in futures]

        self.assertEqual(sum(1 for status, _ in results if status == 200), 2)
        self.assertEqual(self._stock(100), before_stock + 2)
        self.assertEqual(len(self._corrections()), 2)
        successes = [body for status, body in results if status == 200]
        self.assertEqual(sorted(body["correction"]["reference_id"] for body in successes), ["S10", "S11"])
        for body in successes:
            self.assertEqual(body["correction"]["refund_amount"], 10000)
            self.assertIsNotNone(body["correction"]["items"][0]["stock_movement_id"])
        codes = {body.get("code") for status, body in results if status != 200}
        self.assertIn("REFUND_EXCEEDS_PAID", codes)
        # A second return of the last unit may surface either the sold-quantity
        # guard or the already-empty remaining-items guard; both mean no
        # additional stock movement and no second correction.
        self.assertTrue(
            {"RETURN_EXCEEDS_SOLD", "NOTHING_TO_RETURN"} & codes,
            f"unexpected failure codes: {codes}",
        )
        # Original sales still exist and remain active; corrections are not deletes.
        sales = dict(self._q("select id,status from sale where id in ('S10','S11')"))
        self.assertEqual(sales, {"S10": "aktif", "S11": "aktif"})

    def test_return_limits_and_no_partial_stock(self):
        self._server()
        owner = self._owner()
        # return more than sold / not yet returned
        status, body = self._call(owner, "correction", self._return_body("op-over", "S1", 3))
        self.assertEqual(status, 422)
        self.assertEqual(body["code"], "RETURN_EXCEEDS_SOLD")
        self.assertEqual(self._stock(100), 100)
        self.assertEqual(self._corrections(), [])

        # refund above the cash actually paid (S2: 10000 cash + 10000 QR, 2 x 10000)
        status, body = self._call(owner, "correction", self._return_body("op-overcash", "S2", 2))
        self.assertEqual(status, 422)
        self.assertEqual(body["code"], "REFUND_EXCEEDS_PAID")
        self.assertEqual(self._stock(100), 100)
        self.assertEqual(self._corrections(), [])

        # full cancellation is allowed and marks the sale batal
        status, body = self._call(owner, "correction", self._return_body(
            "op-batal-1", "S5", 2, act="batal",
            items=[{"catalog_id": 100, "qty": 2, "refund_method": "Tunai"}],
        ))
        self.assertEqual(status, 200, body)
        self.assertEqual(body["correction"]["act_koreksi"], "batal")
        self.assertEqual(self._stock(100), 102)
        row = self._q("select status from sale where id='S5'")[0][0]
        self.assertEqual(row, "batal")

        # incomplete cancellation is refused without a partial stock movement
        status, body = self._call(owner, "correction", self._return_body(
            "op-batal-partial", "S8", 1, act="batal",
            items=[{"catalog_id": 100, "qty": 1, "refund_method": "Tunai"}],
        ))
        self.assertEqual(status, 422)
        self.assertEqual(body["code"], "INCOMPLETE_CANCELLATION")
        self.assertEqual(self._stock(100), 102)

    def test_batal_without_items_resolves_all_remaining_multi_product(self):
        self._server()
        owner = self._owner()
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into sale(id,menu,qty,method,received,duty_id,seller,branch_id,"
                "payment_method,cash_amount,qr_amount,status) values("
                "'S-BATAL',1,3,'Tunai',25000,(select max(id) from duty),'kasir','PLAJU',"
                "'Tunai',25000,0,'aktif')"
            )
            d.execute(
                "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) "
                "values('S-BATAL',100,2,10000,20000)"
            )
            d.execute(
                "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) "
                "values('S-BATAL',200,1,5000,5000)"
            )
        before_100 = self._stock(100)
        before_200 = self._stock(200)
        body = {
            "action": "add",
            "operation_id": "op-batal-auto-multi",
            "reference_type": "sale",
            "reference_id": "S-BATAL",
            "reason": "Batal transaksi penuh",
            "act_koreksi": "batal",
            "refund_method": "Tunai",
            "refund_confirmed": True,
        }
        status, res = self._call(owner, "correction", body)
        self.assertEqual(status, 200, res)
        self.assertEqual(res["correction"]["act_koreksi"], "batal")
        self.assertEqual(res["correction"]["refund_amount"], 25000)
        self.assertEqual(
            sorted((int(i["catalog_id"]), int(i["qty"])) for i in res["correction"]["items"]),
            [(100, 2), (200, 1)],
        )
        self.assertEqual(self._stock(100), before_100 + 2)
        self.assertEqual(self._stock(200), before_200)
        self.assertEqual(self._q("select status from sale where id='S-BATAL'")[0][0], "batal")

        # Replay with the same operation_id does not duplicate the cancellation.
        status, replay = self._call(owner, "correction", body)
        self.assertEqual(status, 200, replay)
        self.assertTrue(replay["duplicate"])
        self.assertEqual(self._stock(100), before_100 + 2)
        self.assertEqual(self._stock(200), before_200)
        self.assertEqual(len(self._corrections()), 1)

        # A second cancellation with a new key is refused.
        status, second = self._call(
            owner, "correction", {**body, "operation_id": "op-batal-auto-multi-2"}
        )
        self.assertEqual(status, 409, second)
        self.assertEqual(second["code"], "ALREADY_CANCELLED")
        self.assertEqual(self._stock(100), before_100 + 2)
        self.assertEqual(len(self._corrections()), 1)

    def test_batal_after_partial_return_and_all_returned(self):
        self._server()
        owner = self._owner()
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into sale(id,menu,qty,method,received,duty_id,seller,branch_id,"
                "payment_method,cash_amount,qr_amount,status) values("
                "'S-PARTBAT',1,5,'Tunai',40000,(select max(id) from duty),'kasir','PLAJU',"
                "'Tunai',40000,0,'aktif')"
            )
            d.execute(
                "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) "
                "values('S-PARTBAT',100,3,10000,30000)"
            )
            d.execute(
                "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) "
                "values('S-PARTBAT',200,2,5000,10000)"
            )
            d.execute(
                "insert into sale(id,menu,qty,method,received,duty_id,seller,branch_id,"
                "payment_method,cash_amount,qr_amount,status) values("
                "'S-ALLRET',1,1,'Tunai',10000,(select max(id) from duty),'kasir','PLAJU',"
                "'Tunai',10000,0,'aktif')"
            )
            d.execute(
                "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) "
                "values('S-ALLRET',100,1,10000,10000)"
            )
        before_100 = self._stock(100)
        before_200 = self._stock(200)
        # Return one of three units from S-PARTBAT first.
        status, retur = self._call(
            owner, "correction",
            self._return_body("op-part-retur", "S-PARTBAT", 1, catalog_id=100),
        )
        self.assertEqual(status, 200, retur)
        self.assertEqual(self._stock(100), before_100 + 1)

        # Full cancellation must use only the remaining quantities.
        status, res = self._call(
            owner, "correction",
            {
                "action": "add",
                "operation_id": "op-part-batal",
                "reference_type": "sale",
                "reference_id": "S-PARTBAT",
                "reason": "Batal setelah retur sebagian",
                "act_koreksi": "batal",
                "refund_method": "Tunai",
                "refund_confirmed": True,
            },
        )
        self.assertEqual(status, 200, res)
        self.assertEqual(res["correction"]["refund_amount"], 30000)
        self.assertEqual(
            sorted((int(i["catalog_id"]), int(i["qty"])) for i in res["correction"]["items"]),
            [(100, 2), (200, 2)],
        )
        self.assertEqual(self._stock(100), before_100 + 3)
        self.assertEqual(self._stock(200), before_200)
        self.assertEqual(self._q("select status from sale where id='S-PARTBAT'")[0][0], "batal")

        # If all units were already returned, cancellation has nothing to do.
        status, all_ret = self._call(
            owner, "correction",
            self._return_body("op-all-retur", "S-ALLRET", 1, catalog_id=100),
        )
        self.assertEqual(status, 200, all_ret)
        stock_after_retur = self._stock(100)
        status, nothing = self._call(
            owner, "correction",
            {
                "action": "add",
                "operation_id": "op-all-batal",
                "reference_type": "sale",
                "reference_id": "S-ALLRET",
                "reason": "Batal setelah semua diretur",
                "act_koreksi": "batal",
                "refund_method": "Tunai",
                "refund_confirmed": True,
            },
        )
        self.assertEqual(status, 422, nothing)
        self.assertEqual(nothing["code"], "NOTHING_TO_RETURN")
        self.assertEqual(self._stock(100), stock_after_retur)
        self.assertEqual(self._q("select status from sale where id='S-ALLRET'")[0][0], "aktif")

    def test_multi_shared_pool_full_cancel_aggregates_historical_movement(self):
        self._server()
        owner = self._owner()
        self._seed_packages_sale(
            "S-RET04",
            [(0, 22000, 1), (1, 27500, 1), (2, 31000, 1)],
            80500,
            24,
        )
        before = self._stock(5)
        body = {
            "action": "add",
            "operation_id": "op-ret04-batal",
            "reference_type": "sale",
            "reference_id": "S-RET04",
            "reason": "Batal transaksi tiga paket",
            "act_koreksi": "batal",
            "refund_method": "Tunai",
            "refund_confirmed": True,
        }
        status, res = self._call(owner, "correction", body)
        self.assertEqual(status, 200, res)
        self.assertEqual(res["correction"]["act_koreksi"], "batal")
        self.assertEqual(res["correction"]["refund_method"], "Tunai")
        self.assertEqual(res["correction"]["refund_amount"], 80500)
        items = sorted(
            (int(i["catalog_id"]), int(i["qty"]), i["refund_method"], int(i["refund_amount"]))
            for i in res["correction"]["items"]
        )
        self.assertEqual(items, [
            (0, 1, "Tunai", 22000),
            (1, 1, "Tunai", 27500),
            (2, 1, "Tunai", 31000),
            (5, 24, "Penyesuaian stok", 0),
        ])
        self.assertEqual(self._stock(5), before + 24)
        self.assertEqual(self._q("select status from sale where id='S-RET04'")[0][0], "batal")
        correction_id = int(res["correction"]["id"])
        restored = [tuple(row) for row in self._q(
            "select catalog_id,type,quantity from stock_movement "
            "where reference_id=? order by id",
            (str(correction_id),),
        )]
        self.assertEqual(restored, [(5, "masuk", 24)])

        # Replay the same operation_id: no second stock movement or refund.
        status, replay = self._call(owner, "correction", body)
        self.assertEqual(status, 200, replay)
        self.assertTrue(replay["duplicate"])
        self.assertEqual(self._stock(5), before + 24)
        self.assertEqual(len(self._corrections()), 1)

        # A second cancellation with a new key is refused.
        status, second = self._call(
            owner, "correction", {**body, "operation_id": "op-ret04-batal-2"}
        )
        self.assertEqual(status, 409, second)
        self.assertEqual(second["code"], "ALREADY_CANCELLED")
        self.assertEqual(self._stock(5), before + 24)
        self.assertEqual(len(self._corrections()), 1)

    def test_multi_shared_pool_full_cancel_mixed_independent_untracked(self):
        self._server()
        owner = self._owner()
        self._seed_packages_sale(
            "S-MIXSP",
            [(0, 22000, 1), (1, 27500, 1)],
            74500,
            16,
            extra_items=[(100, 10000, 2), (200, 5000, 1)],
            extra_movements=[(100, 2)],
        )
        before5 = self._stock(5)
        before100 = self._stock(100)
        before200 = self._stock(200)
        status, res = self._call(owner, "correction", {
            "action": "add",
            "operation_id": "op-mixsp-batal",
            "reference_type": "sale",
            "reference_id": "S-MIXSP",
            "reason": "Batal transaksi campuran",
            "act_koreksi": "batal",
            "refund_method": "Tunai",
            "refund_confirmed": True,
        })
        self.assertEqual(status, 200, res)
        self.assertEqual(res["correction"]["refund_amount"], 74500)
        items = sorted(
            (int(i["catalog_id"]), int(i["qty"]), i["refund_method"])
            for i in res["correction"]["items"]
        )
        self.assertEqual(items, [
            (0, 1, "Tunai"),
            (1, 1, "Tunai"),
            (5, 16, "Penyesuaian stok"),
            (100, 2, "Tunai"),
            (200, 1, "Tunai"),
        ])
        self.assertEqual(self._stock(5), before5 + 16)
        self.assertEqual(self._stock(100), before100 + 2)
        self.assertEqual(self._stock(200), before200)
        self.assertEqual(self._q("select status from sale where id='S-MIXSP'")[0][0], "batal")

    def test_multi_shared_pool_full_cancel_after_partial_independent_return_and_all_returned(self):
        self._server()
        owner = self._owner()
        self._seed_packages_sale(
            "S-MIXPART",
            [(0, 22000, 1), (1, 27500, 1)],
            74500,
            16,
            extra_items=[(100, 10000, 2), (200, 5000, 1)],
            extra_movements=[(100, 2)],
        )
        before5 = self._stock(5)
        before100 = self._stock(100)
        before200 = self._stock(200)
        status, retur = self._call(
            owner, "correction",
            self._return_body("op-mixpart-retur", "S-MIXPART", 1, catalog_id=100),
        )
        self.assertEqual(status, 200, retur)
        self.assertEqual(self._stock(100), before100 + 1)
        status, res = self._call(owner, "correction", {
            "action": "add",
            "operation_id": "op-mixpart-batal",
            "reference_type": "sale",
            "reference_id": "S-MIXPART",
            "reason": "Batal setelah retur sebagian produk lain",
            "act_koreksi": "batal",
            "refund_method": "Tunai",
            "refund_confirmed": True,
        })
        self.assertEqual(status, 200, res)
        self.assertEqual(res["correction"]["refund_amount"], 64500)
        items = sorted(
            (int(i["catalog_id"]), int(i["qty"]))
            for i in res["correction"]["items"]
        )
        self.assertEqual(items, [(0, 1), (1, 1), (5, 16), (100, 1), (200, 1)])
        self.assertEqual(self._stock(5), before5 + 16)
        self.assertEqual(self._stock(100), before100 + 2)
        self.assertEqual(self._stock(200), before200)
        self.assertEqual(self._q("select status from sale where id='S-MIXPART'")[0][0], "batal")

        # A shared_pool package returned completely first has nothing left to cancel.
        self._seed_packages_sale("S-ALLSP", [(0, 22000, 1)], 22000, 8)
        stock_before_retur = self._stock(5)
        status, retur_all = self._call(
            owner, "correction",
            self._return_body("op-allsp-retur", "S-ALLSP", 1, catalog_id=0),
        )
        self.assertEqual(status, 200, retur_all)
        stock_after_retur = self._stock(5)
        self.assertEqual(stock_after_retur, stock_before_retur + 8)
        status, nothing = self._call(owner, "correction", {
            "action": "add",
            "operation_id": "op-allsp-batal",
            "reference_type": "sale",
            "reference_id": "S-ALLSP",
            "reason": "Batal setelah semua diretur",
            "act_koreksi": "batal",
            "refund_method": "Tunai",
            "refund_confirmed": True,
        })
        self.assertEqual(status, 422, nothing)
        self.assertEqual(nothing["code"], "NOTHING_TO_RETURN")
        self.assertEqual(self._stock(5), stock_after_retur)
        self.assertEqual(self._q("select status from sale where id='S-ALLSP'")[0][0], "aktif")

    def test_multi_shared_pool_full_cancel_fail_closed(self):
        self._server()
        owner = self._owner()
        before = self._stock(5)

        # No historical movement evidence: full cancellation must remain fail-closed.
        self._seed_packages_sale(
            "S-NOEV",
            [(0, 22000, 1), (1, 27500, 1), (2, 31000, 1)],
            80500,
            24,
            include_movement=False,
        )
        status, missing = self._call(owner, "correction", {
            "action": "add",
            "operation_id": "op-noev-batal",
            "reference_type": "sale",
            "reference_id": "S-NOEV",
            "reason": "Batal tanpa bukti historis",
            "act_koreksi": "batal",
            "refund_method": "Tunai",
            "refund_confirmed": True,
        })
        self.assertEqual(status, 422, missing)
        self.assertEqual(missing["code"], "SHARED_POOL_STOCK_ADJUSTMENT_REQUIRED")
        self.assertEqual(self._stock(5), before)
        self.assertEqual(self._q("select status from sale where id='S-NOEV'")[0][0], "aktif")

        # Ambiguous partial return of a multi-package sale remains refused.
        self._seed_packages_sale(
            "S-AMBRET",
            [(0, 22000, 1), (1, 27500, 1), (2, 31000, 1)],
            80500,
            24,
        )
        before_ambret = self._stock(5)
        status, ambiguous = self._call(
            owner, "correction",
            self._return_body("op-ambret", "S-AMBRET", 1, catalog_id=0),
        )
        self.assertEqual(status, 422, ambiguous)
        self.assertEqual(ambiguous["code"], "SHARED_POOL_STOCK_ADJUSTMENT_REQUIRED")
        self.assertEqual(self._stock(5), before_ambret)

        # A prior shared_pool component restore without a package line makes
        # remaining package/refund quantities ambiguous: fail closed.
        self._seed_packages_sale(
            "S-AMBCORR",
            [(0, 22000, 1), (1, 27500, 1)],
            49500,
            16,
        )
        with closing(connect_validated(self.db)) as d, d:
            cur = d.execute(
                "insert into correction(operation_id,reference_type,reference_id,reason,"
                "actor,time,act_koreksi,refund_method,refund_amount) "
                "values('op-prior-adj','sale','S-AMBCORR','Penyesuaian lama',"
                "'owner','2026-12-19T09:00:00+07:00','retur','Penyesuaian stok',0)"
            )
            corr_id = int(cur.lastrowid)
            cur2 = d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,"
                "reference_id,reason) values('PLAJU',5,'masuk',8,'owner',?,"
                "'Koreksi stok (correction #' || ? || ')')",
                (str(corr_id), corr_id),
            )
            d.execute(
                "insert into correction_item(correction_id,sale_id,catalog_id,qty,"
                "refund_method,refund_amount,stock_movement_id) "
                "values(?,?,5,8,'Penyesuaian stok',0,?)",
                (corr_id, "S-AMBCORR", int(cur2.lastrowid)),
            )
        stock_after_prior = self._stock(5)
        status, blocked = self._call(owner, "correction", {
            "action": "add",
            "operation_id": "op-ambcorr-batal",
            "reference_type": "sale",
            "reference_id": "S-AMBCORR",
            "reason": "Batal dengan riwayat ambigu",
            "act_koreksi": "batal",
            "refund_method": "Tunai",
            "refund_confirmed": True,
        })
        self.assertEqual(status, 422, blocked)
        self.assertEqual(self._stock(5), stock_after_prior)
        self.assertEqual(self._q("select status from sale where id='S-AMBCORR'")[0][0], "aktif")

    def test_refund_header_method_aggregation(self):
        cases = [
            ([{"refund_method": "Tunai"}], "Tunai"),
            ([{"refund_method": "Tunai"}, {"refund_method": "Penyesuaian stok"}], "Tunai"),
            ([{"refund_method": "QRIS"}], "QRIS"),
            ([{"refund_method": "QRIS"}, {"refund_method": "Penyesuaian stok"}], "QRIS"),
            ([{"refund_method": "Tunai"}, {"refund_method": "QRIS"}], "Campuran"),
            (
                [
                    {"refund_method": "Tunai"},
                    {"refund_method": "QRIS"},
                    {"refund_method": "Penyesuaian stok"},
                ],
                "Campuran",
            ),
            ([{"refund_method": "Penyesuaian stok"}], "Penyesuaian stok"),
        ]
        for lines, expected in cases:
            self.assertEqual(f5._refund_header_method(lines), expected, lines)

    def test_untracked_and_shared_pool_rules(self):
        self._server()
        owner = self._owner()
        # untracked cash return: no stock movement, but refund is recorded
        status, body = self._call(owner, "correction", self._return_body("op-untracked", "S3", 1, catalog_id=200))
        self.assertEqual(status, 200, body)
        self.assertEqual(self._stock(200), 50)
        self.assertIsNone(body["correction"]["items"][0]["stock_movement_id"])
        self.assertEqual(body["correction"]["refund_amount"], 5000)

        # untracked stock adjustment is refused
        status, body = self._call(owner, "correction", self._return_body(
            "op-untracked-stock", "S6", 1, method="Penyesuaian stok", catalog_id=200,
        ))
        self.assertEqual(status, 422)
        self.assertEqual(body["code"], "UNTRACKED_NO_STOCK_MUTATION")
        self.assertEqual(self._stock(200), 50)

        # shared_pool package return requires historical movement evidence.
        before_pkg = self._stock(0)
        before_component = self._stock(5)
        status, body = self._call(owner, "correction", self._return_body(
            "op-package", "S4", 1, catalog_id=0, method="Penyesuaian stok",
        ))
        self.assertEqual(status, 422)
        self.assertEqual(body["code"], "PACKAGE_COMPOSITION_REVIEW")
        self.assertEqual(self._stock(0), before_pkg)
        self.assertEqual(self._stock(5), before_component)
        self.assertNotIn("op-package", [row[1] for row in self._corrections()])

        # A cash refund for a shared_pool package has no historical component
        # price and must not be guessed either.
        status, body = self._call(owner, "correction", self._return_body(
            "op-package-cash", "S4", 1, catalog_id=0, method="Tunai",
        ))
        self.assertEqual(status, 422)
        self.assertEqual(body["code"], "SHARED_POOL_STOCK_ADJUSTMENT_REQUIRED")
        self.assertEqual(self._stock(0), before_pkg)
        self.assertEqual(self._stock(5), before_component)
        self.assertNotIn("op-package-cash", [row[1] for row in self._corrections()])

    def test_shared_pool_return_uses_historical_movement_not_current_composition(self):
        self._server()
        owner = self._owner()
        before_component = self._stock(5)
        self._seed_sale("S9", 0, 1, 50000, 50000)
        # Historical sale deducted 8 units of the shared component.
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',5,'keluar',8,'kasir','S9','Penjualan paket')"
            )
            # The current catalog recipe has changed; the sale must still
            # restore the historical 8, not the new 7.
            d.execute(
                "update package_composition set quantity=7 "
                "where package_id=0 and component_id=5"
            )
        self.assertEqual(self._stock(5), before_component - 8)
        status, body = self._call(owner, "correction", self._return_body(
            "op-shared-historical", "S9", 1, catalog_id=0, method="Penyesuaian stok",
        ))
        self.assertEqual(status, 200, body)
        corr = body["correction"]
        self.assertEqual(corr["refund_method"], "Penyesuaian stok")
        self.assertEqual(corr["refund_amount"], 0)
        self.assertEqual(len(corr["items"]), 1)
        item = corr["items"][0]
        self.assertEqual(item["catalog_id"], 5)
        self.assertEqual(item["qty"], 8)
        self.assertIsNotNone(item["stock_movement_id"])
        self.assertEqual(item["sale_id"], "S9")
        self.assertEqual(self._stock(5), before_component)
        # The original sale remains and is not deleted.
        sale = self._q("select id,status from sale where id='S9'")[0]
        self.assertEqual(sale[0], "S9")
        self.assertEqual(sale[1], "aktif")

    def test_stock_movement_correction_and_idempotency(self):
        self._server()
        self._seed_catalog(104, "Uji Koreksi", 10000, 100)
        with closing(connect_validated(self.db)) as d, d:
            cur = d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',104,'keluar',10,'kasir','setup','keluaran manual uji')"
            )
            movement_id = int(cur.lastrowid)
        self.assertEqual(self._stock(104), 90)
        owner = self._owner()
        body = {
            "action": "add",
            "operation_id": "op-mov-1",
            "reference_type": "stock_movement",
            "reference_id": str(movement_id),
            "reason": "Koreksi stok kasir",
            "act_koreksi": "penyesuaian",
            "direction": "masuk",
            "qty_kembali": 5,
        }
        status, res = self._call(owner, "correction", body)
        self.assertEqual(status, 200, res)
        self.assertFalse(res["duplicate"])
        corr = res["correction"]
        self.assertEqual(corr["act_koreksi"], "penyesuaian")
        self.assertEqual(corr["refund_method"], "Penyesuaian stok")
        self.assertEqual(corr["refund_amount"], 0)
        self.assertEqual(len(corr["items"]), 1)
        self.assertIsNone(corr["items"][0]["sale_id"])
        self.assertEqual(corr["items"][0]["direction"], "masuk")
        self.assertIsNotNone(corr["items"][0]["stock_movement_id"])
        self.assertEqual(self._stock(104), 95)
        moves = self._movements(104)
        self.assertEqual(moves[-1][1], "masuk")
        self.assertEqual(moves[-1][2], 5)

        status, res2 = self._call(owner, "correction", body)
        self.assertEqual(status, 200, res2)
        self.assertTrue(res2["duplicate"])
        self.assertEqual(res2["correction"]["id"], corr["id"])
        self.assertEqual(self._stock(104), 95)

        body["direction"] = "salah"
        body["operation_id"] = "op-mov-bad"
        status, res3 = self._call(owner, "correction", body)
        self.assertEqual(status, 422)
        self.assertEqual(res3["code"], "INVALID_DIRECTION")
        self.assertEqual(self._stock(104), 95)

    def _seed_catalog_zero_sale(self, sale_id: str = "S-CAT0") -> None:
        self._seed_sale(sale_id, 0, 2, 20000, 15000, 25000)
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',5,'keluar',16,'kasir',?,'Penjualan')",
                (sale_id,),
            )

    def test_catalog_zero_partial_return_cash_refund_replay_and_history(self):
        self._server()
        owner = self._owner()
        self._seed_catalog_zero_sale()
        before_component = self._stock(5)
        body = self._return_body(
            "op-cat0-refund", "S-CAT0", 1, method="Tunai", catalog_id=0,
            items=[{"catalog_id": 0, "qty": 1, "refund_method": "Tunai", "refund_amount": 5000}],
        )
        status, res = self._call(owner, "correction", body)
        self.assertEqual(status, 200, res)
        self.assertFalse(res["duplicate"])
        corr = res["correction"]
        self.assertEqual(corr["reference_id"], "S-CAT0")
        self.assertEqual(corr["refund_amount"], 5000)
        self.assertEqual(corr["refund_method"], "Tunai")
        by_catalog = {int(item["catalog_id"]): item for item in corr["items"]}
        self.assertEqual(by_catalog[0]["refund_method"], "Tunai")
        self.assertEqual(by_catalog[0]["refund_amount"], 5000)
        self.assertEqual(by_catalog[0]["qty"], 1)
        self.assertIsNone(by_catalog[0]["stock_movement_id"])
        self.assertEqual(by_catalog[5]["qty"], 8)
        self.assertEqual(by_catalog[5]["refund_method"], "Penyesuaian stok")
        self.assertIsNotNone(by_catalog[5]["stock_movement_id"])
        self.assertEqual(self._stock(5), before_component + 8)
        self.assertEqual(self._q("select status from sale where id='S-CAT0'")[0][0], "aktif")
        self.assertEqual(self._corrections()[0][3:], ("Tunai", 5000))

        moves_before = len(self._movements(5))
        status, replay = self._call(owner, "correction", body)
        self.assertEqual(status, 200, replay)
        self.assertTrue(replay["duplicate"])
        self.assertEqual(replay["correction"]["id"], corr["id"])
        self.assertEqual(len(self._corrections()), 1)
        self.assertEqual(len(self._movements(5)), moves_before)
        self.assertEqual(self._stock(5), before_component + 8)

        tampered = dict(body, items=[{"catalog_id": 0, "qty": 2, "refund_method": "Tunai", "refund_amount": 5000}])
        status, conflict = self._call(owner, "correction", tampered)
        self.assertEqual(status, 409, conflict)
        self.assertEqual(conflict["code"], "IDEMPOTENCY_CONFLICT")
        self.assertEqual(len(self._corrections()), 1)

    def test_catalog_zero_partial_stock_adjustment_keeps_inactive_history_correctable(self):
        self._server()
        owner = self._owner()
        self._seed_catalog_zero_sale()
        with closing(connect_validated(self.db)) as d, d:
            d.execute("update catalog set is_active=0 where id=0")
        before_component = self._stock(5)
        body = self._return_body(
            "op-cat0-stock", "S-CAT0", 1, method="Penyesuaian stok", catalog_id=0,
        )
        status, res = self._call(owner, "correction", body)
        self.assertEqual(status, 200, res)
        corr = res["correction"]
        self.assertEqual(corr["refund_method"], "Penyesuaian stok")
        self.assertEqual(corr["refund_amount"], 0)
        by_catalog = {int(item["catalog_id"]): item for item in corr["items"]}
        self.assertEqual(list(by_catalog), [5])
        self.assertEqual(by_catalog[5]["qty"], 8)
        self.assertEqual(self._stock(5), before_component + 8)
        self.assertEqual(self._q("select status from sale where id='S-CAT0'")[0][0], "aktif")

    def test_catalog_zero_repeated_partial_returns_restore_exact_historical_stock(self):
        self._server()
        owner = self._owner()
        # 3 paket asli, historis 7 unit komponen; pembagian tidak bulat.
        self._seed_sale("S-PART", 0, 3, 20000, 0, 60000)
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',5,'keluar',7,'kasir','S-PART','Penjualan')"
            )
        before = self._stock(5)
        quantities = []
        for index in range(3):
            status, res = self._call(
                owner,
                "correction",
                self._return_body(
                    f"op-cat0-part-{index}", "S-PART", 1,
                    method="Penyesuaian stok", catalog_id=0,
                ),
            )
            self.assertEqual(status, 200, res)
            item = next(i for i in res["correction"]["items"] if int(i["catalog_id"]) == 5)
            quantities.append(int(item["qty"]))
        self.assertEqual(quantities, [2, 3, 2], quantities)
        self.assertEqual(self._stock(5), before + 7)
        self.assertEqual(len(self._corrections()), 3)

    def test_catalog_zero_mixed_sale_shared_package_is_fail_closed(self):
        self._server()
        owner = self._owner()
        self._seed_sale("S-MIX", 0, 1, 50000, 50000)
        self._seed_catalog(300, "Uji Campuran", 10000, 100)
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) "
                "values('S-MIX',300,1,10000,10000)"
            )
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',5,'keluar',8,'kasir','S-MIX','Penjualan')"
            )
        before = self._stock(5)
        status, res = self._call(
            owner,
            "correction",
            self._return_body(
                "op-cat0-mixed", "S-MIX", 1,
                method="Penyesuaian stok", catalog_id=0,
            ),
        )
        self.assertEqual(status, 200, res)
        self.assertEqual(
            [int(item["catalog_id"]) for item in res["correction"]["items"]],
            [5],
        )
        self.assertEqual(self._stock(5), before + 8)
        self.assertEqual(self._stock(300), 100)
        self.assertEqual(self._corrections()[0][1], "op-cat0-mixed")

    def test_catalog_zero_multiple_package_lines_are_fail_closed(self):
        self._server()
        owner = self._owner()
        self._seed_sale("S-MULTI", 0, 1, 50000, 50000)
        self._seed_catalog(400, "Paket Lain", 50000, 0, mode="shared_pool")
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) "
                "values('S-MULTI',400,1,50000,50000)"
            )
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',5,'keluar',16,'kasir','S-MULTI','Penjualan')"
            )
        before = self._stock(5)
        status, res = self._call(
            owner,
            "correction",
            self._return_body(
                "op-cat0-multi", "S-MULTI", 1,
                method="Penyesuaian stok", catalog_id=0,
            ),
        )
        self.assertEqual(status, 422, res)
        self.assertEqual(res["code"], "PACKAGE_COMPOSITION_REVIEW")
        self.assertEqual(self._stock(5), before)
        self.assertEqual(self._corrections(), [])

    def test_catalog_zero_invalid_ids_and_limits_are_rejected(self):
        self._server()
        owner = self._owner()
        self._seed_catalog_zero_sale()
        before_component = self._stock(5)
        for index, bad in enumerate((-1, "abc", "", 1.5, True, None)):
            body = self._return_body(
                f"op-cat0-invalid-{index}", "S-CAT0", 1, method="Tunai", catalog_id=0,
                items=[{"catalog_id": bad, "qty": 1, "refund_method": "Tunai"}],
            )
            status, res = self._call(owner, "correction", body)
            self.assertEqual(status, 422, (bad, res))
            self.assertEqual(res["code"], "INVALID_INPUT", (bad, res))
        self.assertEqual(self._corrections(), [])
        self.assertEqual(self._stock(5), before_component)

        over_qty = self._return_body("op-cat0-over", "S-CAT0", 3, method="Tunai", catalog_id=0)
        status, res = self._call(owner, "correction", over_qty)
        self.assertEqual(status, 422, res)
        self.assertEqual(res["code"], "RETURN_EXCEEDS_SOLD")

        over_paid = self._return_body(
            "op-cat0-overpaid", "S-CAT0", 1, method="Tunai", catalog_id=0,
            items=[{"catalog_id": 0, "qty": 1, "refund_method": "Tunai", "refund_amount": 16000}],
        )
        status, res = self._call(owner, "correction", over_paid)
        self.assertEqual(status, 422, res)
        self.assertEqual(res["code"], "REFUND_EXCEEDS_PAID")

        over_value = self._return_body(
            "op-cat0-overvalue", "S-CAT0", 1, method="Tunai", catalog_id=0,
            items=[{"catalog_id": 0, "qty": 1, "refund_method": "Tunai", "refund_amount": 25000}],
        )
        status, res = self._call(owner, "correction", over_value)
        self.assertEqual(status, 422, res)
        self.assertEqual(res["code"], "REFUND_AMOUNT_MISMATCH")
        self.assertEqual(self._corrections(), [])
        self.assertEqual(self._stock(5), before_component)

    def test_correction_atomicity_rolls_back_failed_attempt(self):
        self._server()
        owner = self._owner()
        before = len(self._q("select id from correction"))
        before_moves = len(self._movements(100))
        status, body = self._call(owner, "correction", self._return_body("op-rollback", "S1", 3))
        self.assertEqual(status, 422)
        self.assertEqual(len(self._q("select id from correction")), before)
        self.assertEqual(len(self._movements(100)), before_moves)
        self.assertEqual(self._stock(100), 100)


class F5CashierTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db, schema_version=6)
        self._seed_duty()

    def _seed_duty(self) -> None:
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into duty(user,slot,sys_open,phys_open,float_cash) "
                "values('kasir','Pagi',0,0,0)"
            )

    def _server(self):
        httpd_cm = _site(self.db)
        httpd = httpd_cm.__enter__()
        self.addCleanup(httpd_cm.__exit__, None, None, None)
        self._httpd = httpd
        return httpd

    def _owner(self):
        return self._login(self._httpd, "owner")

    def _kasir(self):
        return self._login(self._httpd, "kasir")

    def _call(self, auth, op, body):
        status, body, _ = super()._call(auth, op, body)
        return status, body

    def _login_password(self, httpd, user: str, password: str):
        status, pre_body, preauth = _http_req(httpd, "GET", "csrf-token")
        self.assertEqual(status, 200)
        preauth_cookie = _get_cookie(preauth, "csrf_preauth").split(";")[0]
        status, _, session_cookie = _http_req(
            httpd, "POST", "login",
            {"user": user, "password": password},
            cookie=preauth_cookie, token=pre_body["csrf_token"],
        )
        self.assertEqual(status, 200)
        cookie = _get_cookie(session_cookie, "session_token").split(";")[0]
        status, body, _ = _http_req(httpd, "GET", "csrf-token", cookie=cookie)
        self.assertEqual(status, 200)
        return {"Cookie": cookie, "X-CSRF-Token": body["csrf_token"]}

    def test_list_add_update_and_last_owner_protection(self):
        self._server()
        owner = self._owner()
        kasir = self._kasir()
        baru_password = secrets.token_urlsafe(32)
        owner2_password = secrets.token_urlsafe(32)

        status, body = self._call(kasir, "cashier", {"action": "list"})
        self.assertEqual(status, 403)
        status, body = self._call(owner, "cashier", {"action": "list"})
        self.assertEqual(status, 200, body)
        self.assertEqual({x["user"] for x in body["cashiers"]}, {"owner", "kasir"})

        status, body = self._call(owner, "cashier", {
            "action": "add", "user": "baru", "password": baru_password, "role": "kasir",
        })
        self.assertEqual(status, 200, body)
        status, body = self._call(owner, "cashier", {"action": "list"})
        self.assertEqual(status, 200, body)
        self.assertIn("baru", {x["user"] for x in body["cashiers"]})

        # kasir cannot add/update
        status, body = self._call(kasir, "cashier", {
            "action": "add", "user": "ilegal", "password": baru_password, "role": "kasir",
        })
        self.assertEqual(status, 403)
        status, body = self._call(kasir, "cashier", {"action": "update", "user": "baru", "is_active": 0})
        self.assertEqual(status, 403)

        # last active owner cannot be deactivated
        status, body = self._call(owner, "cashier", {"action": "update", "user": "owner", "is_active": 0})
        self.assertEqual(status, 409)
        self.assertEqual(body["code"], "LAST_OWNER")

        # kasir with an active shift cannot be deactivated
        status, body = self._call(owner, "cashier", {"action": "update", "user": "kasir", "is_active": 0})
        self.assertEqual(status, 409)
        self.assertEqual(body["code"], "ACTIVE_SHIFT")

        # Account payloads must not expose credentials or password hashes.
        blob = json.dumps(body).lower()
        self.assertNotIn("password", blob)
        self.assertNotIn("hash", blob)

        # a second owner can take over and the first can be deactivated
        status, body = self._call(owner, "cashier", {
            "action": "add", "user": "owner2", "password": owner2_password, "role": "owner",
        })
        self.assertEqual(status, 200, body)
        status, body = self._call(owner, "cashier", {"action": "update", "user": "owner", "is_active": 0})
        self.assertEqual(status, 200, body)
        owner2 = self._login_password(self._httpd, "owner2", owner2_password)
        status, body = self._call(owner2, "cashier", {"action": "list"})
        self.assertEqual(status, 200, body)
        self.assertIn("owner2", {x["user"] for x in body["cashiers"]})

    def test_concurrent_active_shift_protection(self):
        self._server()
        owner = self._owner()
        barrier = threading.Barrier(2)

        def deactivate(_):
            barrier.wait()
            return self._call(
                owner, "cashier", {"action": "update", "user": "kasir", "is_active": 0}
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(deactivate, range(2)))
        self.assertEqual([status for status, _ in results], [409, 409])
        for status, body in results:
            self.assertEqual(body["code"], "ACTIVE_SHIFT")
        status, body = self._call(owner, "cashier", {"action": "list"})
        self.assertEqual(status, 200, body)
        kasir = next(x for x in body["cashiers"] if x["user"] == "kasir")
        self.assertEqual(kasir["is_active"], 1)
        self.assertEqual(kasir["active_shift"], 1)

    def test_concurrent_last_owner_protection(self):
        self._server()
        owner = self._owner()
        owner2_password = secrets.token_urlsafe(32)
        status, body = self._call(
            owner, "cashier",
            {"action": "add", "user": "owner2", "password": owner2_password, "role": "owner"},
        )
        self.assertEqual(status, 200, body)
        owner2 = self._login_password(self._httpd, "owner2", owner2_password)
        barrier = threading.Barrier(2)

        def deactivate(auth, user):
            barrier.wait()
            return self._call(
                auth, "cashier", {"action": "update", "user": user, "is_active": 0}
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(deactivate, owner, "owner"),
                pool.submit(deactivate, owner2, "owner2"),
            ]
            results = [future.result() for future in futures]

        self.assertEqual(sorted(status for status, _ in results), [200, 409])
        for status, body in results:
            if status != 200:
                self.assertEqual(body["code"], "LAST_OWNER")
        # The winning request may have deactivated its own account, so try
        # both live sessions and use the one that can still list accounts.
        list_responses = [
            self._call(auth, "cashier", {"action": "list"})
            for auth in (owner, owner2)
        ]
        live = [body for status, body in list_responses if status == 200]
        self.assertEqual(len(live), 1, list_responses)
        body = live[0]
        active_owners = [
            x["user"] for x in body["cashiers"]
            if x["role"] == "owner" and x["is_active"] == 1
        ]
        self.assertEqual(len(active_owners), 1)


if __name__ == "__main__":
    unittest.main()