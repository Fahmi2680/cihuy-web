"""F4 POS integration tests: /api/sale payments, inventory aggregation,
atomicity, idempotency, rejection metadata, and recovery status.

All databases are isolated synthetic fixtures under .local/test/. The production
server path is initialized at schema v6; tests never touch operational data.
"""

from __future__ import annotations

import http.client
import json
import secrets
import threading
import time
import unittest
import uuid
from contextlib import closing, contextmanager

from backend import schema
from backend.auth import password_hash
from backend.database import connect_validated
from backend.test_f3_ext_migration import _ExtBase, _mode, _site


class SaleF4Tests(_ExtBase):
    @contextmanager
    def _site_db(self):
        with _site(self.db) as httpd:
            self._httpd = httpd
            yield httpd

    def setUp(self):
        super().setUp()
        self._kasir_passwords = {}
        with _mode():
            schema.initialize_database(self.db, schema_version=6)

    # ---------- fixture helpers ----------
    def _add_product(self, owner, name, price, mode, stock=0, active=1):
        status, body, _ = self._call(
            owner,
            "catalog",
            {
                "action": "add",
                "name": name,
                "price": price,
                "type": "eceran",
                "unit": "pcs",
                "stock_mode": mode,
                "category_id": 1,
            },
        )
        self.assertEqual(status, 200, body)
        catalog_id = int(body["id"])
        if active == 0:
            with closing(connect_validated(self.db)) as d, d:
                d.execute("update catalog set is_active=0 where id=?", (catalog_id,))
        if stock:
            self._add_stock(catalog_id, stock)
        return catalog_id

    def _stock_qty(self, catalog_id):
        return int(
            self._q(
                "select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity else -quantity end),0) "
                "from stock_movement where catalog_id=?",
                (int(catalog_id),),
            )[0][0]
        )

    def _add_stock(self, catalog_id, quantity):
        quantity = int(quantity)
        kind = "masuk" if quantity >= 0 else "keluar"
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) "
                "values('PLAJU',?, ?,?,?,?,?)",
                (int(catalog_id), kind, abs(quantity), "setup", "setup", "Stok uji F4"),
            )

    def _set_shared_stock(self, quantity):
        current = int(self._q("select remaining from stock")[0][0])
        delta = int(quantity) - current
        if delta == 0:
            return
        self._add_stock(5, delta if delta > 0 else delta)

    def _sale_body(self, shift, key, items, method, cash, qr, received, confirmed=True, expected_total=None):
        if expected_total is None:
            expected_total = sum(
                int(self._q("select price from catalog where id=?", (int(item["catalog_id"]),))[0][0])
                * int(item["qty"])
                for item in items
            )
        return {
            "key": key,
            "shift": int(shift),
            "items": items,
            "payment_method": method,
            "cash_amount": int(cash),
            "qr_amount": int(qr),
            "received": int(received),
            "confirmed": confirmed,
            "expected_total": int(expected_total),
        }

    def _fingerprint(self, shift, items, method, cash, qr, received, confirmed=True, actor="kasir"):
        # Reuse the server canonical fingerprint for status tests.
        from backend.server import _sale_fingerprint, _normalize_sale_items

        return _sale_fingerprint(
            int(shift),
            _normalize_sale_items(items),
            method,
            int(cash),
            int(qr),
            int(received),
            confirmed,
            actor,
            None,
        )

    def _stored_fingerprint(self, key):
        return self._q("select fingerprint from replay where id=?", (key,))[0][0]

    def _fingerprint_for_key(self, key):
        row = self._q("select fingerprint from replay where id=?", (key,))
        if row:
            return row[0][0]
        return self._q("select fingerprint from rejected_uuid where idempotency_key=?", (key,))[0][0]

    def _insert_kasir(self, username):
        salt = secrets.token_bytes(16)
        password = secrets.token_urlsafe(32)
        self._kasir_passwords[username] = password
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into cashier(user,salt,hash,role,is_active) values(?,?,?,?,1)",
                (username, salt, password_hash(password, salt), "kasir"),
            )
        rows = self._q("select user,role,is_active,hash from cashier where user=?", (username,))
        self.assertEqual(len(rows), 1, rows)
        expected = password_hash(password, salt)
        self.assertEqual(rows[0][3], expected, (rows[0][3], expected))

    def _add_kasir(self, httpd, username):
        self._insert_kasir(username)
        return self._login(httpd, username)

    def _login(self, httpd, user="kasir", password=None):
        if password is None:
            password = self._kasir_passwords.get(user)
        return super()._login(httpd, user, password)

    def _exec(self, sql, args=()):
        with closing(connect_validated(self.db)) as d, d:
            d.execute(sql, args)

    def _count_sales_for_key(self, key):
        return int(self._q("select count(*) from sale where id=?", (key,))[0][0])

    def _replay_or_rejection(self, key):
        replay_rows = self._q("select fingerprint from replay where id=?", (key,))
        rejected_rows = self._q(
            "select idempotency_key from rejected_uuid where idempotency_key=?",
            (key,),
        )
        return bool(replay_rows), bool(rejected_rows)

    # ---------- P1: payments and inventory ----------
    def test_cash_sale_atomic_stock_and_receipt(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan Cash", 10000, "independent", stock=5)
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            total = 20000
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, key, [{"catalog_id": product, "qty": 2}], "Tunai", total + 5000, 0, total + 5000),
            )
            self.assertEqual(status, 200, body)
            self.assertFalse(body["duplicate"])
            self.assertEqual(body["sale"]["total"], total)
            self.assertEqual(body["sale"]["change_due"], 5000)
            self.assertEqual(body["sale"]["payment_method"], "Tunai")
            self.assertEqual(self._stock_qty(product), 3)
            self.assertEqual(self._q("select count(*) from sale_item where sale_id=?", (key,))[0][0], 1)
            self.assertEqual(
                self._q("select quantity from stock_movement where reference_id=? and catalog_id=?", (key, product))[0][0],
                2,
            )
            receipt = self._q(
                "select name,qty,total,change_due,cash_amount,qr_amount,method from receipt where id=?",
                (key,),
            )[0]
            self.assertEqual(tuple(receipt), ("Bahan Cash", 2, 20000, 5000, 25000, 0, "Tunai"))
            self.assertEqual(self._q("select count(*) from rejected_uuid")[0][0], 0)

    def test_price_change_after_confirmation_is_rejected_without_sale(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan Harga", 10000, "independent", stock=5)
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            old_total = 10000

            with closing(connect_validated(self.db)) as d, d:
                d.execute("update catalog set price=? where id=?", (12000, product))

            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(
                    shift,
                    key,
                    [{"catalog_id": product, "qty": 1}],
                    "Tunai",
                    old_total,
                    0,
                    old_total,
                    expected_total=old_total,
                ),
            )
            self.assertEqual(status, 409, body)
            self.assertEqual(body["code"], "PRICE_CHANGED")
            self.assertEqual(self._count_sales_for_key(key), 0)
            self.assertEqual(
                self._q("select count(*) from stock_movement where reference_id=?", (key,))[0][0],
                0,
            )
            rejection = self._q(
                "select error_code from rejected_uuid where idempotency_key=?", (key,)
            )[0]
            self.assertEqual(rejection[0], "PRICE_CHANGED")
            self.assertEqual(self._stock_qty(product), 5)

            new_key = str(uuid.uuid4())
            status2, body2, _ = self._call(
                kasir,
                "sale",
                self._sale_body(
                    shift,
                    new_key,
                    [{"catalog_id": product, "qty": 1}],
                    "Tunai",
                    12000,
                    0,
                    12000,
                    expected_total=12000,
                ),
            )
            self.assertEqual(status2, 200, body2)
            self.assertEqual(body2["sale"]["total"], 12000)
            self.assertEqual(self._stock_qty(product), 4)

    def test_qris_and_combination_payment(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            qris_product = self._add_product(owner, "Bahan QRIS", 12000, "independent", stock=3)
            combo_product = self._add_product(owner, "Bahan Kombinasi", 15000, "independent", stock=3)
            shift = self._open_shift(kasir)

            qris_key = str(uuid.uuid4())
            qris_total = 12000
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(
                    shift,
                    qris_key,
                    [{"catalog_id": qris_product, "qty": 1}],
                    "QRIS",
                    0,
                    qris_total,
                    qris_total,
                ),
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["sale"]["qr_amount"], qris_total)
            self.assertEqual(body["sale"]["change_due"], 0)

            combo_key = str(uuid.uuid4())
            combo_total = 15000
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(
                    shift,
                    combo_key,
                    [{"catalog_id": combo_product, "qty": 1}],
                    "Kombinasi",
                    6000,
                    9000,
                    15000,
                ),
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["sale"]["cash_amount"], 6000)
            self.assertEqual(body["sale"]["qr_amount"], 9000)
            self.assertEqual(body["sale"]["change_due"], 0)
            self.assertEqual(self._stock_qty(qris_product), 2)
            self.assertEqual(self._stock_qty(combo_product), 2)

    def test_insufficient_stock_is_definitive_and_atomic(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan Habis", 10000, "independent", stock=1)
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, key, [{"catalog_id": product, "qty": 2}], "Tunai", 30000, 0, 30000),
            )
            self.assertEqual(status, 409, body)
            self.assertEqual(body["code"], "INSUFFICIENT_STOCK")
            self.assertEqual(body["detail"]["required"], 2)
            self.assertEqual(body["detail"]["safe_available"], 1)
            rejection = self._q(
                "select idempotency_key,fingerprint,owner,rejection_status,error_code from rejected_uuid where idempotency_key=?",
                (key,),
            )[0]
            self.assertEqual(rejection[0], key)
            self.assertEqual(rejection[3], "definitive_rejection")
            self.assertEqual(rejection[4], "INSUFFICIENT_STOCK")
            self.assertEqual(self._q("select count(*) from sale where id=?", (key,))[0][0], 0)
            self.assertEqual(self._q("select count(*) from stock_movement where reference_id=?", (key,))[0][0], 0)

    def test_shared_pool_without_composition_rejected_without_sale(self):
        with self._site_db() as httpd:
            kasir = self._login(httpd, "kasir")
            with closing(connect_validated(self.db)) as d, d:
                invalid_id = d.execute(
                    "INSERT INTO catalog(name,price,type,unit,branch_id,is_active,stock_mode,category_id) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    ("Eceran Shared Invalid", 12000, "eceran", "pcs", "PLAJU", 1, "shared_pool", 1),
                ).lastrowid
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, key, [{"catalog_id": invalid_id, "qty": 1}], "Tunai", 12000, 0, 12000),
            )
            self.assertEqual(status, 422, body)
            self.assertEqual(body.get("code"), "INVALID_PRODUCT")
            self.assertEqual(body.get("detail", {}).get("catalog_id"), invalid_id)
            self.assertEqual(self._count_sales_for_key(key), 0)
            self.assertEqual(
                self._q("select count(*) from stock_movement where reference_id=?", (key,))[0][0],
                0,
            )

    def test_invalid_payment_and_quantity_do_not_write_sale(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan Nominal Salah", 10000, "independent", stock=5)
            shift = self._open_shift(kasir)

            short_key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, short_key, [{"catalog_id": product, "qty": 1}], "Tunai", 9999, 0, 9999),
            )
            self.assertEqual(status, 422, body)
            self.assertEqual(body["code"], "INVALID_PAYMENT")
            self.assertEqual(self._q("select count(*) from sale where id=?", (short_key,))[0][0], 0)
            self.assertEqual(self._q("select count(*) from stock_movement where reference_id=?", (short_key,))[0][0], 0)

            qty_key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, qty_key, [{"catalog_id": product, "qty": 0}], "Tunai", 10000, 0, 10000),
            )
            self.assertEqual(status, 422, body)
            self.assertEqual(body["code"], "INVALID_ITEM")
            self.assertEqual(self._q("select count(*) from sale where id=?", (qty_key,))[0][0], 0)
            self.assertEqual(self._stock_qty(product), 5)

    def test_inactive_component_makes_package_unavailable(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            package = self._q(
                "select pc.package_id from package_composition pc "
                "join catalog p on p.id=pc.package_id "
                "join catalog c on c.id=pc.component_id "
                "where p.id>0 and p.stock_mode='shared_pool' and p.is_internal=0 and p.is_active=1 "
                "and c.is_active=1 limit 1"
            )
            self.assertEqual(len(package), 1, "kasus komponen nonaktif butuh paket")
            package_id = int(package[0][0])
            component_id = int(
                self._q(
                    "select component_id from package_composition where package_id=? limit 1",
                    (package_id,),
                )[0][0]
            )
            shift = self._open_shift(kasir)
            with closing(connect_validated(self.db)) as d, d:
                d.execute("update catalog set is_active=0 where id=?", (component_id,))
            key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, key, [{"catalog_id": package_id, "qty": 1}], "Tunai", 100000, 0, 100000),
            )
            self.assertEqual(status, 422, body)
            self.assertEqual(body["code"], "INVALID_PRODUCT")
            self.assertEqual(body["detail"]["catalog_id"], package_id)
            self.assertEqual(self._q("select count(*) from sale where id=?", (key,))[0][0], 0)
            self.assertEqual(self._q("select count(*) from stock_movement where reference_id=?", (key,))[0][0], 0)

    def test_pending_discrepancy_uses_safe_available(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan Selisih", 10000, "independent", stock=5)
            shift = self._open_shift(kasir)
            # Kas fisik 3 vs book 5 -> pending_delta -2, safe_available 3.
            with closing(connect_validated(self.db)) as d, d:
                d.execute(
                    "insert into stock_discrepancy(duty_id,catalog_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,"
                    "reporter,reported_at,check_status,idempotency_key,anchor_physical,anchor_book_stock,case_version) "
                    "values(?,?,5,3,-2,'selisih uji','kasir','2026-12-17T08:00:00+07:00','pending','disc-f4-safe',3,5,1)",
                    (shift, product),
                )
            blocked_key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, blocked_key, [{"catalog_id": product, "qty": 4}], "Tunai", 40000, 0, 40000),
            )
            self.assertEqual(status, 409, body)
            self.assertEqual(body["code"], "INSUFFICIENT_STOCK")
            self.assertEqual(body["detail"]["safe_available"], 3)
            self.assertEqual(self._q("select count(*) from sale where id=?", (blocked_key,))[0][0], 0)
            self.assertEqual(self._q("select count(*) from stock_movement where reference_id=?", (blocked_key,))[0][0], 0)

            allowed_key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, allowed_key, [{"catalog_id": product, "qty": 3}], "Tunai", 30000, 0, 30000),
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["sale"]["total"], 30000)
            self.assertEqual(self._stock_qty(product), 2)
            self.assertEqual(self._q("select count(*) from stock_movement where reference_id=?", (allowed_key,))[0][0], 1)

    def test_definitive_rejection_metadata_is_complete(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan Metadata", 10000, "independent", stock=1)
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, key, [{"catalog_id": product, "qty": 2}], "Tunai", 20000, 0, 20000),
            )
            self.assertEqual(status, 409, body)
            status, body, _ = self._call(
                kasir,
                "sale",
                {"action": "status", "key": key, "fingerprint": self._fingerprint_for_key(key)},
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["state"], "definitive_rejection")
            rejection = body["rejection"]
            self.assertEqual(rejection["idempotency_key"], key)
            self.assertEqual(rejection["fingerprint"], self._fingerprint_for_key(key))
            self.assertEqual(rejection["owner"], "kasir")
            self.assertEqual(rejection["rejection_status"], "definitive_rejection")
            self.assertEqual(rejection["error_code"], "INSUFFICIENT_STOCK")
            self.assertTrue(rejection["rejected_at"])

    def test_inactive_and_internal_products_rejected(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            inactive = self._add_product(owner, "Produk Mati", 5000, "independent", stock=5, active=0)
            internal = 5
            shift = self._open_shift(kasir)
            for product in (inactive, internal):
                key = str(uuid.uuid4())
                status, body, _ = self._call(
                    kasir,
                    "sale",
                    self._sale_body(shift, key, [{"catalog_id": product, "qty": 1}], "Tunai", 5000, 0, 5000),
                )
                self.assertEqual(status, 422, body)
                self.assertEqual(body["code"], "INVALID_PRODUCT")
                self.assertEqual(
                    self._q("select count(*) from rejected_uuid where idempotency_key=?", (key,))[0][0],
                    1,
                )
            self.assertEqual(self._q("select count(*) from sale")[0][0], 0)

    def test_untracked_sells_without_stock_or_movement(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Minuman Tanpa Stok", 5000, "untracked", stock=0)
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, key, [{"catalog_id": product, "qty": 4}], "Tunai", 20000, 0, 20000),
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["sale"]["total"], 20000)
            self.assertEqual(self._q("select count(*) from sale_item where sale_id=?", (key,))[0][0], 1)
            self.assertEqual(
                self._q("select count(*) from stock_movement where reference_id=? and catalog_id=?", (key, product))[0][0],
                0,
            )

    def test_shared_package_aggregation_across_lines(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            packages = self._q(
                "select id from catalog where stock_mode='shared_pool' and id>0 and is_internal=0 and is_active=1 order by id limit 2"
            )
            self.assertEqual(len(packages), 2, "seed shared packages missing")
            self._set_shared_stock(16)
            shift = self._open_shift(kasir)
            first_key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(
                    shift,
                    first_key,
                    [{"catalog_id": packages[0][0], "qty": 1}, {"catalog_id": packages[1][0], "qty": 1}],
                    "Tunai",
                    100000,
                    0,
                    100000,
                ),
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(self._q("select remaining from stock")[0][0], 0)
            second_key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, second_key, [{"catalog_id": packages[0][0], "qty": 1}], "Tunai", 30000, 0, 30000),
            )
            self.assertEqual(status, 409, body)
            self.assertEqual(body["code"], "INSUFFICIENT_STOCK")

    def test_cart_aggregation_prevents_partial_stock_consumption(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            package = self._q(
                "select id from catalog where stock_mode='shared_pool' and id>0 and is_internal=0 and is_active=1 order by id limit 1"
            )[0][0]
            independent = self._add_product(owner, "Bahan Rollback", 10000, "independent", stock=5)
            self._set_shared_stock(100)
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            # Package 1 needs 8 shared units; independent qty 100 exceeds 5.
            # Aggregation must reject the whole cart before any movement.
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(
                    shift,
                    key,
                    [
                        {"catalog_id": package, "qty": 1},
                        {"catalog_id": independent, "qty": 100},
                    ],
                    "Tunai",
                    1000000,
                    0,
                    1000000,
                ),
            )
            self.assertEqual(status, 409, body)
            self.assertEqual(body["code"], "INSUFFICIENT_STOCK")
            self.assertEqual(self._q("select count(*) from sale where id=?", (key,))[0][0], 0)
            self.assertEqual(self._q("select count(*) from stock_movement where reference_id=?", (key,))[0][0], 0)
            self.assertEqual(self._q("select remaining from stock")[0][0], 100)

    # ---------- P3: idempotency and recovery ----------
    def test_idempotent_replay_and_fingerprint_conflict(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan Idem", 10000, "independent", stock=5)
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            body = self._sale_body(shift, key, [{"catalog_id": product, "qty": 1}], "Tunai", 10000, 0, 10000)
            status, first, _ = self._call(kasir, "sale", body)
            self.assertEqual(status, 200, first)
            status, replay, _ = self._call(kasir, "sale", body)
            self.assertEqual(status, 200, replay)
            self.assertTrue(replay["duplicate"])
            self.assertEqual(replay["sale"]["id"], key)
            self.assertEqual(self._q("select count(*) from sale where id=?", (key,))[0][0], 1)
            self.assertEqual(
                self._q("select count(*) from stock_movement where reference_id=?", (key,))[0][0],
                1,
            )
            conflict_body = dict(body)
            conflict_body["cash_amount"] = 11000
            conflict_body["received"] = 11000
            status, body, _ = self._call(kasir, "sale", conflict_body)
            self.assertEqual(status, 409, body)
            self.assertEqual(body["code"], "IDEMPOTENCY_CONFLICT")
            self.assertEqual(self._q("select count(*) from sale where id=?", (key,))[0][0], 1)

    def test_status_outcomes_recorded_conflict_not_recorded_definitive(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan Status", 10000, "independent", stock=5)
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            body = self._sale_body(shift, key, [{"catalog_id": product, "qty": 1}], "Tunai", 10000, 0, 10000)
            status, _, _ = self._call(kasir, "sale", body)
            self.assertEqual(status, 200)
            fingerprint = self._stored_fingerprint(key)
            status, body, _ = self._call(
                kasir, "sale", {"action": "status", "key": key, "fingerprint": fingerprint}
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["state"], "recorded")
            self.assertEqual(body["sale"]["id"], key)

            status, body, _ = self._call(
                kasir, "sale", {"action": "status", "key": key, "fingerprint": "0" * 64}
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["state"], "conflict")

            status, body, _ = self._call(
                kasir,
                "sale",
                {"action": "status", "key": str(uuid.uuid4()), "fingerprint": "1" * 64},
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["state"], "not_recorded")

            short_key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(shift, short_key, [{"catalog_id": product, "qty": 99}], "Tunai", 990000, 0, 990000),
            )
            self.assertEqual(status, 409, body)
            status, body, _ = self._call(
                kasir,
                "sale",
                {"action": "status", "key": short_key, "fingerprint": self._fingerprint_for_key(short_key)},
            )
            # The rejection tombstone has the same fingerprint as the failed request.
            self.assertEqual(status, 200, body)
            self.assertEqual(body["state"], "definitive_rejection")
            self.assertEqual(body["rejection"]["error_code"], "INSUFFICIENT_STOCK")

    def _send_sale_without_reading_response(self, auth, body):
        conn = http.client.HTTPConnection(*self._httpd.server_address, timeout=5)
        headers = {
            "Origin": "http://localhost:54173",
            "Content-Type": "application/json",
            "Cookie": auth["Cookie"],
            "X-CSRF-Token": auth["X-CSRF-Token"],
        }
        conn.request("POST", "/api/sale", json.dumps(body).encode(), headers)
        time.sleep(0.5)
        conn.close()

    def test_timeout_after_commit_recovers_recorded_without_duplicate(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan Timeout", 10000, "independent", stock=5)
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            body = self._sale_body(shift, key, [{"catalog_id": product, "qty": 1}], "Tunai", 10000, 0, 10000)
            self._send_sale_without_reading_response(kasir, body)
            deadline = time.time() + 5
            while time.time() < deadline:
                if self._q("select count(*) from sale where id=?", (key,))[0][0] == 1:
                    break
                time.sleep(0.05)
            self.assertEqual(self._q("select count(*) from sale where id=?", (key,))[0][0], 1)
            self.assertEqual(self._q("select count(*) from stock_movement where reference_id=?", (key,))[0][0], 1)
            status, body, _ = self._call(
                kasir,
                "sale",
                {"action": "status", "key": key, "fingerprint": self._stored_fingerprint(key)},
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["state"], "recorded")
            self.assertEqual(body["sale"]["id"], key)

    def test_concurrent_same_key_single_sale(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan Konkurensi", 10000, "independent", stock=10)
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            body = self._sale_body(shift, key, [{"catalog_id": product, "qty": 1}], "Tunai", 10000, 0, 10000)
            results = []
            barrier = threading.Barrier(2)

            def worker():
                barrier.wait()
                results.append(self._call(kasir, "sale", body)[:2])

            threads = [threading.Thread(target=worker) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=20)
            statuses = sorted(status for status, _ in results)
            self.assertEqual(statuses, [200, 200], results)
            self.assertEqual(self._q("select count(*) from sale where id=?", (key,))[0][0], 1)
            self.assertEqual(
                self._q("select count(*) from stock_movement where reference_id=?", (key,))[0][0],
                1,
            )

    def test_kasir_cannot_sell_on_owner_shift(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan RBAC", 10000, "independent", stock=5)
            owner_shift = self._open_shift(owner)
            key = str(uuid.uuid4())
            status, body, _ = self._call(
                kasir,
                "sale",
                self._sale_body(owner_shift, key, [{"catalog_id": product, "qty": 1}], "Tunai", 10000, 0, 10000),
            )
            self.assertEqual(status, 403, body)
            self.assertEqual(body["code"], "FORBIDDEN")
            self.assertEqual(
                self._q("select count(*) from rejected_uuid where idempotency_key=?", (key,))[0][0],
                1,
            )
            self.assertEqual(self._q("select count(*) from sale where id=?", (key,))[0][0], 0)


    def test_other_kasir_cannot_read_or_replay_transaction_metadata(self):
        self._insert_kasir("kasir1")
        self._insert_kasir("kasir2")
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir1 = self._login(httpd, "kasir1")
            kasir2 = self._login(httpd, "kasir2")
            product = self._add_product(owner, "Bahan Otorisasi", 10000, "independent", stock=5)
            shift = self._open_shift(kasir1)
            key = str(uuid.uuid4())
            items = [{"catalog_id": product, "qty": 1}]
            total = 10000
            request = self._sale_body(shift, key, items, "Tunai", total + 5000, 0, total + 5000)
            status, response, _ = self._call(kasir1, "sale", request)
            self.assertEqual(status, 200, response)
            fingerprint = self._stored_fingerprint(key)

            # A different kasir cannot replay the owner's sale: the fingerprint
            # is bound to the actor, so this is a conflict with no metadata.
            status, body, _ = self._call(kasir2, "sale", request)
            self.assertEqual(status, 409, body)
            self.assertEqual(body["code"], "IDEMPOTENCY_CONFLICT")
            self.assertNotIn("sale", body)
            self.assertNotIn("rejection", body)
            self.assertEqual(self._count_sales_for_key(key), 1)

            status, body, _ = self._call(
                kasir2, "sale", {"action": "status", "key": key, "fingerprint": fingerprint}
            )
            self.assertEqual(status, 403, body)
            self.assertNotIn("sale", body)
            self.assertEqual(self._count_sales_for_key(key), 1)

            status, body, _ = self._call(
                kasir1, "sale", {"action": "status", "key": key, "fingerprint": fingerprint}
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["state"], "recorded")
            self.assertEqual(body["sale"]["id"], key)

            # A definitive rejection owned by kasir1 must not leak metadata to kasir2.
            rejection_key = str(uuid.uuid4())
            rejection_items = [{"catalog_id": product, "qty": 5}]
            rejection_total = 50000
            rejection_body = self._sale_body(
                shift,
                rejection_key,
                rejection_items,
                "Tunai",
                rejection_total + 5000,
                0,
                rejection_total + 5000,
            )
            status, response, _ = self._call(kasir1, "sale", rejection_body)
            self.assertEqual(status, 409, response)
            self.assertEqual(response["code"], "INSUFFICIENT_STOCK")
            rejection_fingerprint = self._fingerprint(
                shift,
                rejection_items,
                "Tunai",
                rejection_total + 5000,
                0,
                rejection_total + 5000,
                actor="kasir1",
            )

            status, body, _ = self._call(kasir2, "sale", rejection_body)
            self.assertEqual(status, 409, body)
            self.assertEqual(body["code"], "IDEMPOTENCY_CONFLICT")
            self.assertNotIn("rejection", body)
            self.assertEqual(self._count_sales_for_key(rejection_key), 0)

            status, body, _ = self._call(
                kasir2,
                "sale",
                {"action": "status", "key": rejection_key, "fingerprint": rejection_fingerprint},
            )
            self.assertEqual(status, 403, body)
            self.assertNotIn("rejection", body)

            status, body, _ = self._call(
                kasir1,
                "sale",
                {"action": "status", "key": rejection_key, "fingerprint": rejection_fingerprint},
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["state"], "definitive_rejection")
            self.assertEqual(body["rejection"]["owner"], "kasir1")
            self.assertEqual(body["rejection"]["error_code"], "INSUFFICIENT_STOCK")

            # A mismatched fingerprint on a rejected key is conflict, not metadata.
            status, body, _ = self._call(
                kasir1,
                "sale",
                {"action": "status", "key": rejection_key, "fingerprint": "0" * 64},
            )
            self.assertEqual(status, 200, body)
            self.assertEqual(body["state"], "conflict")
            self.assertNotIn("rejection", body)
            self.assertEqual(body["stored_fingerprint"], rejection_fingerprint)

    def test_database_lock_on_session_validation_returns_503_and_retry_uses_original_key(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan Lock", 10000, "independent", stock=5)
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            items = [{"catalog_id": product, "qty": 1}]
            total = 10000
            body = self._sale_body(shift, key, items, "Tunai", total + 5000, 0, total + 5000)

            blocker = connect_validated(self.db)
            blocker.execute("BEGIN EXCLUSIVE")
            try:
                status, resp, _ = self._call(kasir, "sale", body)
                self.assertEqual(status, 503, resp)
                self.assertEqual(resp.get("code"), "DB_UNAVAILABLE")
                self.assertTrue(resp.get("retryable"))
                self.assertNotIn("Traceback", json.dumps(resp))
            finally:
                blocker.execute("ROLLBACK")
                blocker.close()

            status, body, _ = self._call(kasir, "sale", body)
            self.assertEqual(status, 200, body)
            self.assertFalse(body.get("duplicate"))
            self.assertEqual(self._count_sales_for_key(key), 1)
            self.assertEqual(
                self._q("select count(*) from stock_movement where reference_id=?", (key,))[0][0], 1
            )
            self.assertEqual(self._q("select count(*) from replay where id=?", (key,))[0][0], 1)
            self.assertEqual(
                self._q("select count(*) from rejected_uuid where idempotency_key=?", (key,))[0][0], 0
            )

    def test_database_error_inside_sale_returns_503_no_partial_and_retry(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            product = self._add_product(owner, "Bahan Error", 10000, "independent", stock=5)
            shift = self._open_shift(kasir)
            key = str(uuid.uuid4())
            items = [{"catalog_id": product, "qty": 1}]
            total = 10000
            body = self._sale_body(shift, key, items, "Tunai", total + 5000, 0, total + 5000)

            self._exec(
                "CREATE TRIGGER probe_sale_error BEFORE INSERT ON sale "
                "BEGIN SELECT no_such_function(); END"
            )
            try:
                status, resp, _ = self._call(kasir, "sale", body)
                self.assertEqual(status, 503, resp)
                self.assertEqual(resp.get("code"), "DB_UNAVAILABLE")
                self.assertEqual(self._count_sales_for_key(key), 0)
                self.assertEqual(
                    self._q("select count(*) from stock_movement where reference_id=?", (key,))[0][0], 0
                )
                self.assertEqual(self._q("select count(*) from replay where id=?", (key,))[0][0], 0)
                self.assertEqual(
                    self._q("select count(*) from rejected_uuid where idempotency_key=?", (key,))[0][0], 0
                )
            finally:
                self._exec("DROP TRIGGER IF EXISTS probe_sale_error")

            status, body, _ = self._call(kasir, "sale", body)
            self.assertEqual(status, 200, body)
            self.assertFalse(body.get("duplicate"))
            self.assertEqual(self._count_sales_for_key(key), 1)
            self.assertEqual(
                self._q("select count(*) from stock_movement where reference_id=?", (key,))[0][0], 1
            )

    def test_tombstone_and_replay_race_never_both(self):
        with self._site_db() as httpd:
            owner = self._login(httpd, "owner")
            kasir = self._login(httpd, "kasir")
            ok_product = self._add_product(owner, "Bahan Race Sukses", 10000, "independent", stock=50)
            bad_product = self._add_product(owner, "Bahan Race Gagal", 10000, "independent", stock=1)
            shift = self._open_shift(kasir)
            recorded = 0

            for _ in range(20):
                key = str(uuid.uuid4())
                ok_items = [{"catalog_id": ok_product, "qty": 1}]
                bad_items = [{"catalog_id": bad_product, "qty": 2}]
                ok_body = self._sale_body(shift, key, ok_items, "Tunai", 15000, 0, 15000)
                bad_body = self._sale_body(shift, key, bad_items, "Tunai", 25000, 0, 25000)
                barrier = threading.Barrier(2)
                results = {}

                def worker(name, payload):
                    barrier.wait()
                    results[name] = self._call(kasir, "sale", payload)[:2]

                threads = [
                    threading.Thread(target=worker, args=("ok", ok_body)),
                    threading.Thread(target=worker, args=("bad", bad_body)),
                ]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(timeout=20)

                replay, rejected = self._replay_or_rejection(key)
                self.assertFalse(replay and rejected, f"key {key} has both replay and tombstone")
                if replay or rejected:
                    recorded += 1

            self.assertGreater(recorded, 0)


if __name__ == "__main__":
    unittest.main()