"""F-01/F-02 focused tests: delivery history scope/pagination/legacy and
read-only inventory calculations.

All databases are isolated synthetic fixtures under .local/test/.
"""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from backend import inventory, schema
from backend.database import DEFAULT_TEST_DIR, connect_validated

from backend.test_f3_ext_migration import _ExtBase, _mode, _site


class HistoryInventoryTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db)

    def _insert_duty(self, duty_id, user, closed=True):
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into duty(id,user,slot,opened,sys_open,phys_open,float_cash,closed) "
                "values(?,?,?,?,?,?,?,?)",
                (
                    duty_id,
                    user,
                    "Pagi",
                    "2026-12-16 08:00:00",
                    100,
                    100,
                    0,
                    "2026-12-16 17:00:00" if closed else None,
                ),
            )
            d.commit()

    def _insert_movement(self, catalog_id, quantity, actor, ref):
        with closing(connect_validated(self.db)) as d:
            cur = d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',?,'masuk',?,?,?,?)",
                (catalog_id, quantity, actor, ref, "Stok masuk kiriman"),
            )
            d.commit()
            return int(cur.lastrowid or 0)

    def _insert_new_delivery(self, duty_id, ref, user, items, operation_id="op-test-1"):
        with closing(connect_validated(self.db)) as d:
            cur = d.execute(
                "insert into delivery(duty_id,ref,receiver,source,received_at,operation_id,payload_fingerprint,note) "
                "values(?,?,?,?,CURRENT_TIMESTAMP,?,?,?)",
                (duty_id, ref, user, "Kiriman test", operation_id, "f" * 64, "catatan test"),
            )
            header_id = int(cur.lastrowid)
            for catalog_id, quantity in items:
                movement_id = self._insert_movement(catalog_id, quantity, user, ref)
                d.execute(
                    "insert into delivery_item(duty_id,ref,catalog_id,quantity,historical_name,unit_snapshot,stock_movement_id) "
                    "select ?,?,?,c.name,c.unit,? from catalog c where id=?",
                    (duty_id, ref, catalog_id, quantity, movement_id, catalog_id),
                )
            d.commit()
            return header_id

    def _insert_legacy_delivery(self, duty_id, ref, user, qty):
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into delivery_legacy(duty_id,receiver,ref,qty,source,received_at) "
                "values(?,?,?,?,'Kiriman lama',CURRENT_TIMESTAMP)",
                (duty_id, user, ref, qty),
            )
            d.commit()

    def _close_shift(self, auth, shift):
        stock_now = self._q("select remaining from stock")[0][0]
        status, body, _ = self._call(
            auth,
            "close",
            {
                "shift": shift,
                "physical": stock_now,
                "expenses": 0,
                "deposit": 0,
                "preview_expected": 0,
                "preview_stock": stock_now,
            },
        )
        self.assertEqual(status, 200, body)

    def test_delivery_history_reads_are_read_only(self):
        kasir = self._auth("kasir")
        kasir_shift = self._open_shift(kasir, incoming=0)
        ref = self._allocate(kasir, "op-readonly-01")
        status, received, _ = self._call(
            kasir,
            "delivery",
            {
                "action": "receive",
                "shift": kasir_shift,
                "ref": ref,
                "operation_id": "op-readonly-01",
                "items": [{"catalog_id": 5, "quantity": 10}],
            },
        )
        self.assertEqual(status, 200, received)

        def snapshot() -> dict:
            con = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
            con.row_factory = sqlite3.Row
            try:
                stock = {
                    str(r["catalog_id"]): int(r["balance"])
                    for r in con.execute(
                        "select catalog_id, coalesce(sum(case type when 'awal' then quantity "
                        "when 'masuk' then quantity else -quantity end),0) balance "
                        "from stock_movement group by catalog_id order by catalog_id"
                    )
                }
                delivery = [tuple(r) for r in con.execute("select * from delivery order by duty_id,ref")]
                items = [tuple(r) for r in con.execute("select * from delivery_item order by duty_id,ref,catalog_id")]
                movements = [tuple(r) for r in con.execute("select * from stock_movement order by id")]
                return {
                    "counts": {
                        "stock_movement": con.execute("select count(*) from stock_movement").fetchone()[0],
                        "delivery": con.execute("select count(*) from delivery").fetchone()[0],
                        "delivery_item": con.execute("select count(*) from delivery_item").fetchone()[0],
                    },
                    "stock": stock,
                    "delivery": delivery,
                    "items": items,
                    "movements": movements,
                }
            finally:
                con.close()

        before = snapshot()
        status, list_body, _ = self._call(kasir, "delivery", {"action": "list", "limit": 50, "offset": 0})
        self.assertEqual(status, 200, list_body)
        row = next(item for item in list_body["items"] if item["ref"] == ref)
        self.assertEqual(row["shift_id"], kasir_shift)
        self.assertEqual(row["operation_id"], "op-readonly-01")

        status, detail, _ = self._call(
            kasir, "delivery", {"action": "detail", "shift": kasir_shift, "ref": ref}
        )
        self.assertEqual(status, 200, detail)
        self.assertEqual(detail["header"]["ref"], ref)
        self.assertEqual(
            [(item["catalog_id"], item["quantity"]) for item in detail["items"]],
            [(5, 10)],
        )
        for _ in range(5):
            status, repeated, _ = self._call(
                kasir, "delivery", {"action": "detail", "shift": kasir_shift, "ref": ref}
            )
            self.assertEqual(status, 200, repeated)
            self.assertEqual(repeated, detail)
        status, list_after, _ = self._call(kasir, "delivery", {"action": "list", "limit": 50, "offset": 0})
        self.assertEqual(status, 200, list_after)
        self.assertEqual(list_after, list_body)
        self.assertEqual(snapshot(), before)

    def test_history_scope_pagination_and_legacy(self):
        owner = self._auth("owner")
        status, body, _ = self._call(
            owner,
            "catalog",
            {
                "action": "add",
                "name": "Bahan Uji",
                "price": 1000,
                "type": "eceran",
                "unit": "pcs",
                "stock_mode": "independent",
                "category_id": 1,
            },
        )
        self.assertEqual(status, 200, body)
        new_id = body["id"]
        kasir = self._auth("kasir")
        kasir_shift = self._open_shift(kasir, incoming=0)
        ref = self._allocate(kasir, "op-history-kasir-1")
        status, body, _ = self._call(
            kasir,
            "delivery",
            {
                "action": "receive",
                "shift": kasir_shift,
                "ref": ref,
                "operation_id": "op-history-kasir-1",
                "items": [{"catalog_id": 5, "quantity": 10}, {"catalog_id": new_id, "quantity": 5}],
            },
        )
        self.assertEqual(status, 200, body)
        self._insert_legacy_delivery(kasir_shift, "LEGACY-01", "kasir", 3)
        self.assertEqual(self._q("select count(*) from delivery_legacy")[0][0], 1)
        self._close_shift(kasir, kasir_shift)
        owner_shift = self._open_shift(owner, incoming=0)
        ref2 = self._allocate(owner, "op-history-owner-1")
        status, body, _ = self._call(
            owner,
            "delivery",
            {
                "action": "receive",
                "shift": owner_shift,
                "ref": ref2,
                "operation_id": "op-history-owner-1",
                "items": [{"catalog_id": 5, "quantity": 7}],
            },
        )
        self.assertEqual(status, 200, body)

        status, body, _ = self._call(owner, "delivery", {"action": "list", "limit": 10, "offset": 0})
        self.assertEqual(status, 200, body)
        refs = [r["ref"] for r in body["items"]]
        self.assertIn(ref, refs)
        self.assertIn(ref2, refs)
        self.assertIn("LEGACY-01", refs)
        self.assertEqual(body["total"], 3)

        status, body, _ = self._call(kasir, "delivery", {"action": "list", "limit": 10, "offset": 0})
        self.assertEqual(status, 200, body)
        refs = [r["ref"] for r in body["items"]]
        self.assertNotIn(ref2, refs)
        self.assertEqual(body["total"], 2)

        status, body, _ = self._call(kasir, "delivery", {"action": "list", "limit": 1, "offset": 1})
        self.assertEqual(status, 200, body)
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["total"], 2)

        status, body, _ = self._call(owner, "delivery", {"action": "detail", "shift": kasir_shift, "ref": ref})
        self.assertEqual(status, 200, body)
        self.assertFalse(body["legacy"])
        self.assertEqual([(i["catalog_id"], i["quantity"]) for i in body["items"]], [(5, 10), (new_id, 5)])

        status, body, _ = self._call(owner, "delivery", {"action": "detail", "shift": kasir_shift, "ref": "LEGACY-01"})
        self.assertEqual(status, 200, body)
        self.assertTrue(body["legacy"])
        self.assertEqual([(i["catalog_id"], i["quantity"]) for i in body["items"]], [(5, 3)])

        status, body, _ = self._call(kasir, "delivery", {"action": "detail", "shift": owner_shift, "ref": ref2})
        self.assertEqual(status, 404, body)

    def _auth(self, user):
        if self._httpd is None:
            cm = _site(self.db)
            self._httpd = cm.__enter__()
            self.addCleanup(cm.__exit__, None, None, None)
        return self._login(self._httpd, user)

    def test_inventory_independent_shared_pool_untracked(self):
        auth = self._auth("owner")
        status, body, _ = self._call(
            auth,
            "catalog",
            {
                "action": "add",
                "name": "Lain",
                "price": 1000,
                "type": "eceran",
                "unit": "pcs",
                "stock_mode": "untracked",
                "category_id": 1,
            },
        )
        self.assertEqual(status, 200, body)
        status, body, _ = self._call(
            auth,
            "catalog",
            {
                "action": "update",
                "id": body["id"],
                "name": "Lain",
                "price": 1000,
                "is_active": 0,
                "stock_mode": "untracked",
                "category_id": 1,
            },
        )
        self.assertEqual(status, 200, body)
        status, body, _ = self._call(auth, "inventory", {"action": "list"})
        self.assertEqual(status, 200, body)
        rows = {r["catalog_id"]: r for r in body["inventory"]}
        self.assertEqual(rows[5]["stock_mode"], "independent")
        self.assertEqual(rows[5]["system_quantity"], 75)
        self.assertEqual(rows[5]["safe_available"], 75)
        self.assertFalse(rows[5]["can_sell"])
        self.assertTrue(rows[5]["can_receive"])
        self.assertEqual(rows[0]["stock_mode"], "shared_pool")
        self.assertEqual(rows[0]["available_quantity"], 9)  # floor(75/8)
        self.assertIsNone(rows[0]["system_quantity"])
        self.assertIsNone(rows[6]["system_quantity"])
        self.assertIsNone(rows[6]["available_quantity"])
        self.assertFalse(rows[6]["can_sell"])
        self.assertFalse(rows[6]["can_receive"])

    def test_inventory_updates_after_receipt(self):
        owner = self._auth("owner")
        shift = self._open_shift(owner, incoming=0)
        ref = self._allocate(owner, "op-inventory-1")
        status, body, _ = self._call(
            owner,
            "delivery",
            {
                "action": "receive",
                "shift": shift,
                "ref": ref,
                "operation_id": "op-inventory-1",
                "items": [{"catalog_id": 5, "quantity": 100}],
            },
        )
        self.assertEqual(status, 200, body)
        status, body, _ = self._call(owner, "inventory", {"action": "list"})
        self.assertEqual(status, 200, body)
        rows = {r["catalog_id"]: r for r in body["inventory"]}
        self.assertEqual(rows[5]["system_quantity"], 175)
        self.assertEqual(rows[0]["available_quantity"], 21)  # floor(175/8)

    def test_inventory_pending_discrepancy_uses_safe_available(self):
        owner = self._auth("owner")
        self._insert_duty(1000, "kasir")
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into stock_discrepancy(duty_id,catalog_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,"
                "reporter,reported_at,check_status,checker,checked_at,decision_reason,correction_ref_id,idempotency_key,"
                "anchor_physical,anchor_book_stock,case_version) "
                "values(1000,5,75,70,-5,'uji','kasir',CURRENT_TIMESTAMP,'pending','owner',CURRENT_TIMESTAMP,NULL,NULL,NULL,70,75,1)"
                )
            d.commit()
        status, body, _ = self._call(owner, "inventory", {"action": "list"})
        self.assertEqual(status, 200, body)
        rows = {r["catalog_id"]: r for r in body["inventory"]}
        self.assertEqual(rows[5]["book_stock"], 75)
        self.assertEqual(rows[5]["projected_physical"], 70)
        self.assertEqual(rows[5]["safe_available"], 70)
        self.assertEqual(rows[5]["pending_delta"], -5)
        self.assertEqual(rows[5]["case_status"], "pending")


class SharedPoolComponentTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db)

    def _auth(self, user):
        if self._httpd is None:
            cm = _site(self.db)
            self._httpd = cm.__enter__()
            self.addCleanup(cm.__exit__, None, None, None)
        return self._login(self._httpd, user)

    def _insert_duty(self, duty_id, user, closed=True):
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into duty(id,user,slot,opened,sys_open,phys_open,float_cash,closed) "
                "values(?,?,?,?,?,?,?,?)",
                (
                    duty_id,
                    user,
                    "Pagi",
                    "2026-12-16 08:00:00",
                    100,
                    100,
                    0,
                    "2026-12-16 17:00:00" if closed else None,
                ),
            )
            d.commit()

    def _seed_independent(self, catalog_id: int, quantity: int) -> None:
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(?, 'Komponen Test', 1000, 'PLAJU', 'eceran', 'pcs', 1, 'independent', 0)",
                (catalog_id,),
            )
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',?,'awal',?,'seed','seed','seed')",
                (catalog_id, quantity),
            )
            d.commit()

    def _seed_package(self, package_id: int, components: list[tuple[int, int]]) -> None:
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(?, 'Paket Test', 1000, 'PLAJU', 'paket', 'pcs', 1, 'shared_pool', 0)",
                (package_id,),
            )
            for component_id, quantity in components:
                d.execute(
                    "insert into package_composition(package_id,component_id,quantity) values(?,?,?)",
                    (package_id, component_id, quantity),
                )
            d.commit()

    def _set_active(self, catalog_id: int, active: int) -> None:
        with closing(connect_validated(self.db)) as d:
            d.execute("update catalog set is_active=? where id=?", (active, catalog_id))
            d.commit()

    def test_shared_pool_all_components_active(self):
        self._seed_independent(7, 100)
        self._seed_package(6, [(5, 1), (7, 1)])
        auth = self._auth("owner")
        status, body, _ = self._call(auth, "inventory", {"action": "list"})
        self.assertEqual(status, 200, body)
        rows = {r["catalog_id"]: r for r in body["inventory"]}
        self.assertEqual(rows[6]["available_quantity"], 75)  # min(floor(75/1), floor(100/1))
        self.assertTrue(rows[6]["can_sell"])
        self.assertEqual(rows[7]["system_quantity"], 100)
        self.assertEqual(rows[7]["safe_available"], 100)

    def test_shared_pool_one_inactive_component_zero_and_ledger_preserved(self):
        self._seed_independent(7, 100)
        self._seed_package(6, [(5, 1), (7, 1)])
        self._set_active(7, 0)
        auth = self._auth("owner")
        status, body, _ = self._call(auth, "inventory", {"action": "list"})
        self.assertEqual(status, 200, body)
        rows = {r["catalog_id"]: r for r in body["inventory"]}
        self.assertEqual(rows[6]["available_quantity"], 0)
        self.assertFalse(rows[6]["can_sell"])
        self.assertEqual(rows[7]["system_quantity"], 100)  # ledger tetap
        self.assertEqual(rows[7]["safe_available"], 100)
        self.assertFalse(rows[7]["can_sell"])

    def test_shared_pool_multiple_inactive_components_and_reactivation(self):
        self._seed_independent(7, 100)
        self._seed_independent(8, 50)
        self._seed_package(13, [(7, 1), (8, 1)])
        self._set_active(7, 0)
        self._set_active(8, 0)
        auth = self._auth("owner")
        status, body, _ = self._call(auth, "inventory", {"action": "list"})
        self.assertEqual(status, 200, body)
        rows = {r["catalog_id"]: r for r in body["inventory"]}
        self.assertEqual(rows[13]["available_quantity"], 0)
        self.assertFalse(rows[13]["can_sell"])
        self._set_active(7, 1)
        status, body, _ = self._call(auth, "inventory", {"action": "list"})
        self.assertEqual(status, 200, body)
        rows = {r["catalog_id"]: r for r in body["inventory"]}
        self.assertEqual(rows[13]["available_quantity"], 0)
        self.assertFalse(rows[13]["can_sell"])
        self._set_active(8, 1)
        status, body, _ = self._call(auth, "inventory", {"action": "list"})
        self.assertEqual(status, 200, body)
        rows = {r["catalog_id"]: r for r in body["inventory"]}
        self.assertEqual(rows[13]["available_quantity"], 50)  # min(100, 50)
        self.assertTrue(rows[13]["can_sell"])

    def test_shared_pool_missing_component_zero(self):
        sub = Path(self.tmp.name) / "missing"
        sub.mkdir()
        db = sub / "missing.sqlite"
        with _mode():
            schema.initialize_database(db)
        with closing(connect_validated(db)) as d:
            d.execute("pragma foreign_keys=off")
            d.execute(
                "insert into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal) "
                "values(14, 'Paket Test', 1000, 'PLAJU', 'paket', 'pcs', 1, 'shared_pool', 0)"
            )
            d.execute(
                "insert into package_composition(package_id,component_id,quantity) values(14,999999,1)"
            )
            d.commit()
        with closing(connect_validated(db)) as d:
            self.assertEqual(inventory.shared_pool_available(d, 14), 0)

    def test_shared_pool_zero_stock_zero(self):
        self._seed_independent(7, 100)
        self._seed_independent(16, 0)
        self._seed_package(15, [(7, 1), (16, 1)])
        auth = self._auth("owner")
        status, body, _ = self._call(auth, "inventory", {"action": "list"})
        self.assertEqual(status, 200, body)
        rows = {r["catalog_id"]: r for r in body["inventory"]}
        self.assertEqual(rows[15]["available_quantity"], 0)
        self.assertFalse(rows[15]["can_sell"])
        self.assertEqual(rows[16]["safe_available"], 0)

    def test_shared_pool_pending_discrepancy_uses_safe_available(self):
        self._seed_independent(7, 100)
        self._seed_package(17, [(5, 1), (7, 1)])
        self._insert_duty(1000, "kasir")
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into stock_discrepancy(duty_id,catalog_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,"
                "reporter,reported_at,check_status,checker,checked_at,decision_reason,correction_ref_id,idempotency_key,"
                "anchor_physical,anchor_book_stock,case_version) "
                "values(1000,5,75,70,-5,'uji','kasir',CURRENT_TIMESTAMP,'pending','owner',CURRENT_TIMESTAMP,NULL,NULL,NULL,70,75,1)"
            )
            d.commit()
        auth = self._auth("owner")
        status, body, _ = self._call(auth, "inventory", {"action": "list"})
        self.assertEqual(status, 200, body)
        rows = {r["catalog_id"]: r for r in body["inventory"]}
        self.assertEqual(rows[5]["safe_available"], 70)
        self.assertEqual(rows[17]["available_quantity"], 70)
        self.assertTrue(rows[17]["can_sell"])


class RecoveryTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db)

    def _auth(self, user):
        if self._httpd is None:
            cm = _site(self.db)
            self._httpd = cm.__enter__()
            self.addCleanup(cm.__exit__, None, None, None)
        return self._login(self._httpd, user)

    def _movements(self, ref):
        return self._q("select count(*) from stock_movement where reference_id=?", (ref,))[0][0]

    def _header(self, shift, ref):
        return self._q(
            "select operation_id,payload_fingerprint from delivery where duty_id=? and ref=?",
            (shift, ref),
        )

    def _status(self, auth, shift, ref, operation_id):
        return self._call(auth, "delivery", {"action": "status", "shift": shift, "ref": ref, "operation_id": operation_id})

    def test_409_preserves_original_operation_and_recorded_status(self):
        owner = self._auth("owner")
        shift = self._open_shift(owner, incoming=0)
        ref = self._allocate(owner, "op-rec-409")
        status, body, _ = self._call(
            owner,
            "delivery",
            {
                "action": "receive",
                "shift": shift,
                "ref": ref,
                "operation_id": "op-rec-409",
                "items": [{"catalog_id": 5, "quantity": 10}],
            },
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(self._movements(ref), 1)
        header = self._header(shift, ref)
        self.assertEqual(len(header), 1)
        original_op, original_fp = header[0]

        status, body, _ = self._call(
            owner,
            "delivery",
            {
                "action": "receive",
                "shift": shift,
                "ref": ref,
                "operation_id": "op-rec-409",
                "items": [{"catalog_id": 5, "quantity": 11}],
            },
        )
        self.assertEqual(status, 409, body)
        self.assertEqual(self._movements(ref), 1)
        self.assertEqual(tuple(self._header(shift, ref)[0]), (original_op, original_fp))

        status, body, _ = self._status(owner, shift, ref, "op-rec-409")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["state"], "recorded")
        self.assertEqual([(i["catalog_id"], i["quantity"]) for i in body["items"]], [(5, 10)])

        status, body, _ = self._call(
            owner,
            "delivery",
            {
                "action": "receive",
                "shift": shift,
                "ref": ref,
                "operation_id": "op-rec-409",
                "items": [{"catalog_id": 5, "quantity": 10}],
            },
        )
        self.assertEqual(status, 200, body)
        self.assertTrue(body["duplicate"])
        self.assertEqual(self._movements(ref), 1)

    def test_definitive_rejection_creates_no_header_or_movement(self):
        owner = self._auth("owner")
        shift = self._open_shift(owner, incoming=0)
        ref = self._allocate(owner, "op-rec-400")
        status, body, _ = self._call(
            owner,
            "delivery",
            {
                "action": "receive",
                "shift": shift,
                "ref": ref,
                "operation_id": "op-rec-400",
                "items": [{"catalog_id": 0, "quantity": 5}],
            },
        )
        self.assertEqual(status, 400, body)
        self.assertEqual(self._header(shift, ref), [])
        self.assertEqual(self._movements(ref), 0)
        consumed = self._q("select consumed_at from delivery_reference_allocation where operation_id=?", ("op-rec-400",))[0][0]
        self.assertIsNone(consumed)
        status, body, _ = self._status(owner, shift, ref, "op-rec-400")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["state"], "not_recorded")

    def test_recorded_recovery_is_idempotent_without_duplicate_stock(self):
        owner = self._auth("owner")
        shift = self._open_shift(owner, incoming=0)
        ref = self._allocate(owner, "op-rec-recorded")
        status, body, _ = self._call(
            owner,
            "delivery",
            {
                "action": "receive",
                "shift": shift,
                "ref": ref,
                "operation_id": "op-rec-recorded",
                "items": [{"catalog_id": 5, "quantity": 25}],
            },
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(self._movements(ref), 1)

        status, body, _ = self._status(owner, shift, ref, "op-rec-recorded")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["state"], "recorded")
        self.assertEqual([(i["catalog_id"], i["quantity"]) for i in body["items"]], [(5, 25)])

        status, body, _ = self._call(
            owner,
            "delivery",
            {
                "action": "receive",
                "shift": shift,
                "ref": ref,
                "operation_id": "op-rec-recorded",
                "items": [{"catalog_id": 5, "quantity": 25}],
            },
        )
        self.assertEqual(status, 200, body)
        self.assertTrue(body["duplicate"])
        self.assertEqual(self._movements(ref), 1)