"""F6 migration tests: F5/F4 v6 -> F6 additive marker, legacy reconciliation
backfill, idempotent startup, and preserved historical data.

All databases are isolated fixtures under .local/test/.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
import tempfile
import unittest

from backend import schema
from backend.auth import password_hash
from backend.database import connect_validated


class F6MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="f6mig-", dir=".local/test")
        Path(".local/test").mkdir(parents=True, exist_ok=True)
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "f6.db"

    def _upgrade(self, target: int) -> None:
        with closing(connect_validated(self.db)) as d:
            schema.upgrade(d, schema.ASSETS_DIR, target)

    def test_v6_to_v7_adds_f6_marker_and_backfills_legacy_reconciliation(self):
        schema.initialize_database(self.db, schema_version=6)
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into qr_reconciliation(branch_id,period,pos_qr_total,merchant_qr_total,"
                "difference,note,created_at) values('PLAJU','2026-11',5000,4800,200,'lama','2026-11-30 23:00:00')"
            )
            d.commit()
            before = [
                tuple(r)
                for r in d.execute(
                    "select id,period,pos_qr_total,merchant_qr_total,difference,note "
                    "from qr_reconciliation order by id"
                )
            ]

        self._upgrade(7)

        with closing(connect_validated(self.db)) as d:
            self.assertEqual(d.execute("pragma user_version").fetchone()[0], 7)
            self.assertEqual(d.execute("select revision from f6_schema_marker").fetchone()[0], 1)
            columns = {r[1] for r in d.execute("pragma table_info(qr_reconciliation)")}
            self.assertTrue(
                {"created_by", "updated_by", "updated_at"} <= columns,
                columns,
            )
            after = d.execute(
                "select id,period,pos_qr_total,merchant_qr_total,difference,note,"
                "created_by,updated_by,updated_at from qr_reconciliation order by id"
            ).fetchall()
            self.assertEqual(before, [row[:6] for row in after])
            self.assertEqual(after[0][6:], ("sistem", "sistem", "2026-11-30 23:00:00"))
            self.assertEqual(d.execute("pragma integrity_check").fetchone()[0], "ok")
            self.assertEqual(d.execute("pragma foreign_key_check").fetchall(), [])

        # Startup/idempotent upgrade must not duplicate the marker or alter rows.
        with closing(connect_validated(self.db)) as d:
            dump = "\n".join(sorted(d.iterdump()))
        self._upgrade(7)
        with closing(connect_validated(self.db)) as d:
            self.assertEqual("\n".join(sorted(d.iterdump())), dump)
            self.assertEqual(d.execute("select count(*) from f6_schema_marker").fetchone()[0], 1)

    def test_v5_to_v7_preserves_sales_and_adds_f6(self):
        # Ensure the fixture is a genuinely new v5 database; a stale file must
        # never leak a cashier row into this isolated migration test.
        self.db.unlink(missing_ok=True)
        schema.initialize_database(self.db, schema_version=5)
        salt = secrets.token_bytes(16)
        kasir_password = secrets.token_urlsafe(32)
        with closing(connect_validated(self.db)) as d:
            d.execute("delete from cashier where user='kasir'")
            d.execute(
                "insert into cashier(user,salt,hash,is_active,role) values(?,?,?,1,'kasir')",
                ("kasir", salt, password_hash(kasir_password, salt)),
            )
            d.execute(
                "insert into duty(user,slot,opened,sys_open,phys_open,float_cash,branch_id) "
                "values('kasir','Pagi','2026-12-18 08:00:00',100,100,0,'PLAJU')"
            )
            duty_id = d.execute("select max(id) from duty").fetchone()[0]
            d.execute(
                "insert into sale(id,duty_id,seller,branch_id,menu,qty,method,received,"
                "payment_method,cash_amount,qr_amount,status,created) "
                "values('SALE-OLD',?,'kasir','PLAJU',0,1,'Tunai',10000,'Tunai',10000,0,"
                "'aktif','2026-12-18T10:00:00+07:00')",
                (duty_id,),
            )
            d.commit()
            before = d.execute("select id,cash_amount,qr_amount from sale").fetchall()

        self._upgrade(7)

        with closing(connect_validated(self.db)) as d:
            self.assertEqual(d.execute("pragma user_version").fetchone()[0], 7)
            self.assertEqual(
                d.execute("select id,cash_amount,qr_amount from sale").fetchall(),
                before,
            )
            self.assertEqual(d.execute("select revision from f6_schema_marker").fetchone()[0], 1)
            self.assertEqual(d.execute("select count(*) from qr_payment_evidence").fetchone()[0], 0)

    def test_v6_f5_to_v7_preserves_discrepancy_correction_refund_stock_movement(self):
        schema.initialize_database(self.db, schema_version=6)
        with closing(connect_validated(self.db)) as d:
            d.execute("insert or ignore into branch(id,name,is_active) values('PLAJU','PLAJU',1)")
            salt = secrets.token_bytes(16)
            kasir_password = secrets.token_urlsafe(32)
            d.execute("delete from cashier where user='kasir'")
            d.execute(
                "insert into cashier(user,salt,hash,is_active,role) "
                "values('kasir',?,?,1,'kasir')",
                (salt, password_hash(kasir_password, salt)),
            )
            d.execute(
                "insert into duty(user,slot,sys_open,phys_open,float_cash,branch_id) "
                "values('kasir','Pagi',100,100,0,'PLAJU')"
            )
            duty_id = d.execute("select max(id) from duty").fetchone()[0]
            d.execute(
                "insert into sale(id,duty_id,seller,branch_id,menu,qty,method,received,"
                "payment_method,cash_amount,qr_amount,status,created) "
                "values('S-OLD',?,'kasir','PLAJU',0,1,'Tunai',10000,'Tunai',10000,0,"
                "'aktif','2026-12-18T10:00:00+07:00')",
                (duty_id,),
            )
            d.execute(
                "insert into stock_movement(branch_id,catalog_id,type,quantity,time,actor,reference_id,reason) "
                "values('PLAJU',5,'keluar',1,'2026-12-18T10:00:00+07:00','kasir','S-OLD','Penjualan')"
            )
            movement_id = d.execute("select last_insert_rowid()").fetchone()[0]
            d.execute(
                "insert into stock_discrepancy(duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,"
                "reporter,reported_at,check_status,checker,checked_at,decision_reason,correction_ref_id,"
                "idempotency_key,catalog_id,inventory_count_id,anchor_physical,anchor_book_stock,case_version,"
                "resolved_by,resolved_at,resolution_reason,superseded_by_id) "
                "values(?,100,90,-10,'selisih','kasir','2026-12-18T12:00:00+07:00','rejected',"
                "'owner','2026-12-18T12:01:00+07:00',NULL,NULL,'disc-v6',5,NULL,NULL,NULL,1,"
                "NULL,NULL,NULL,NULL)",
                (duty_id,),
            )
            d.execute(
                "insert into correction(reference_type,reference_id,reason,actor,time,operation_id,"
                "act_koreksi,refund_method,refund_amount,payload_fingerprint) "
                "values('sale','S-OLD','Retur','owner','2026-12-18T12:00:00+07:00','corr-v6',"
                "'Retur','Tunai',2000,'fp-v6')"
            )
            correction_id = d.execute("select last_insert_rowid()").fetchone()[0]
            d.execute(
                "insert into correction_item(correction_id,sale_id,catalog_id,qty,refund_method,"
                "refund_amount,stock_movement_id,direction) "
                "values(?, 'S-OLD', 5, 1, 'Tunai', 2000, ?, 'keluar')",
                (correction_id, movement_id),
            )
            d.commit()
            before = {
                "sale": d.execute(
                    "select id,cash_amount,qr_amount from sale order by id"
                ).fetchall(),
                "correction": d.execute(
                    "select id,reference_type,reference_id,reason,actor,time,operation_id,"
                    "act_koreksi,refund_method,refund_amount,payload_fingerprint "
                    "from correction order by id"
                ).fetchall(),
                "correction_item": d.execute(
                    "select id,correction_id,sale_id,catalog_id,qty,refund_method,refund_amount,"
                    "stock_movement_id,direction from correction_item order by id"
                ).fetchall(),
                "stock_movement": d.execute(
                    "select id,branch_id,catalog_id,type,quantity,time,actor,reference_id,reason "
                    "from stock_movement order by id"
                ).fetchall(),
                "stock_discrepancy": d.execute(
                    "select id,duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,check_status,"
                    "catalog_id,case_version,idempotency_key from stock_discrepancy order by id"
                ).fetchall(),
            }

        self._upgrade(7)

        with closing(connect_validated(self.db)) as d:
            self.assertEqual(d.execute("pragma user_version").fetchone()[0], 7)
            self.assertEqual(d.execute("select revision from f5_schema_marker").fetchone()[0], 1)
            self.assertEqual(d.execute("select revision from f6_schema_marker").fetchone()[0], 1)
            after = {
                "sale": d.execute("select id,cash_amount,qr_amount from sale order by id").fetchall(),
                "correction": d.execute(
                    "select id,reference_type,reference_id,reason,actor,time,operation_id,"
                    "act_koreksi,refund_method,refund_amount,payload_fingerprint "
                    "from correction order by id"
                ).fetchall(),
                "correction_item": d.execute(
                    "select id,correction_id,sale_id,catalog_id,qty,refund_method,refund_amount,"
                    "stock_movement_id,direction from correction_item order by id"
                ).fetchall(),
                "stock_movement": d.execute(
                    "select id,branch_id,catalog_id,type,quantity,time,actor,reference_id,reason "
                    "from stock_movement order by id"
                ).fetchall(),
                "stock_discrepancy": d.execute(
                    "select id,duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,check_status,"
                    "catalog_id,case_version,idempotency_key from stock_discrepancy order by id"
                ).fetchall(),
            }
            self.assertEqual(before, after)
            dump = "\n".join(sorted(d.iterdump()))

        self._upgrade(7)
        with closing(connect_validated(self.db)) as d:
            self.assertEqual("\n".join(sorted(d.iterdump())), dump)
            self.assertEqual(d.execute("select count(*) from f6_schema_marker").fetchone()[0], 1)

    def test_f6_schema_validation_rejects_bad_difference(self):
        schema.initialize_database(self.db, schema_version=7)
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into qr_reconciliation(branch_id,period,pos_qr_total,merchant_qr_total,"
                "difference,note,created_by,updated_by) values('PLAJU','2026-12',5000,4800,999,'x','owner','owner')"
            )
            d.commit()
        with self.assertRaises(schema.MigrationError):
            schema.initialize_database(self.db, schema_version=7)


class F6EvidenceStartupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="f6evidence-", dir=".local/test")
        Path(".local/test").mkdir(parents=True, exist_ok=True)
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "evidence.db"

    def _fresh(self):
        schema.initialize_database(self.db, schema_version=7)
        with closing(connect_validated(self.db)) as d:
            d.execute("insert or ignore into branch(id,name,is_active) values('PLAJU','PLAJU',1)")
            salt = secrets.token_bytes(16)
            kasir_password = secrets.token_urlsafe(32)
            d.execute("delete from cashier where user='kasir'")
            d.execute(
                "insert into cashier(user,salt,hash,is_active,role) "
                "values('kasir',?,?,1,'kasir')",
                (salt, password_hash(kasir_password, salt)),
            )
            d.commit()
            self._insert_sale("S-START", "photo/a.png")

    def _insert_sale(self, sale_id, photo_ref):
        with closing(connect_validated(self.db)) as d:
            existing = d.execute(
                "select id from duty where user='kasir' and closed is null order by id desc limit 1"
            ).fetchone()
            if existing is None:
                d.execute(
                    "insert into duty(user,slot,opened,sys_open,phys_open,float_cash,branch_id) "
                    "values('kasir','Pagi','2026-12-18T10:00:00+07:00',100,100,0,'PLAJU')"
                )
            duty_id = d.execute("select max(id) from duty").fetchone()[0]
            d.execute(
                "insert into sale(id,duty_id,seller,menu,qty,method,received,branch_id,payment_method,"
                "cash_amount,qr_amount,qr_photo_ref,status) "
                "values(?,?, 'kasir',0,1,'Tunai',0,'PLAJU','QRIS',0,5000,?, 'aktif')",
                (sale_id, duty_id, photo_ref),
            )
            d.commit()

    def _insert_evidence(self, sale_id, photo_ref, content_type, data, sha256=None, size=None):
        if sha256 is None:
            sha256 = hashlib.sha256(data).hexdigest()
        if size is None:
            size = len(data)
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "insert into qr_payment_evidence(sale_id,photo_ref,original_name,content_type,"
                "size_bytes,sha256,uploaded_by) "
                "values(?, ?, 'bukti.pdf', ?, ?, ?, 'kasir')",
                (sale_id, photo_ref, content_type, size, sha256),
            )
            d.commit()

    def _drop_evidence_nullable_content_type(self):
        with closing(connect_validated(self.db)) as d:
            d.execute("drop table qr_payment_evidence")
            d.execute(
                "create table qr_payment_evidence("
                "sale_id text primary key references sale(id) on delete cascade,"
                "photo_ref text not null unique,"
                "original_name text not null,"
                "content_type text,"
                "size_bytes integer not null check(size_bytes > 0),"
                "sha256 text not null,"
                "uploaded_by text not null,"
                "uploaded_at text not null default current_timestamp,"
                "review_status text not null default 'menunggu'"
                " check(review_status in ('menunggu','disetujui','ditolak')),"
                "reviewed_by text, reviewed_at text)"
            )
            d.commit()

    def _drop_evidence_without_size_check(self):
        with closing(connect_validated(self.db)) as d:
            d.execute("drop table qr_payment_evidence")
            d.execute(
                "create table qr_payment_evidence("
                "sale_id text primary key references sale(id) on delete cascade,"
                "photo_ref text not null unique,"
                "original_name text not null,"
                "content_type text not null,"
                "size_bytes integer not null,"
                "sha256 text not null,"
                "uploaded_by text not null,"
                "uploaded_at text not null default current_timestamp,"
                "review_status text not null default 'menunggu'"
                " check(review_status in ('menunggu','disetujui','ditolak')),"
                "reviewed_by text, reviewed_at text)"
            )
            d.commit()

    def test_startup_accepts_jpeg_png_pdf_evidence(self):
        self._fresh()
        self._insert_sale("S-PNG", "photo/b.png")
        self._insert_sale("S-PDF", "photo/c.pdf")
        self._insert_evidence(
            "S-START", "photo/a.jpg", "image/jpeg", b"\xff\xd8\xff\xe0jpeg\xff\xd9"
        )
        self._insert_evidence(
            "S-PNG", "photo/b.png", "image/png", b"png"
        )
        self._insert_evidence(
            "S-PDF", "photo/c.pdf", "application/pdf", b"%PDF-1.7\nproof\n%%EOF\n"
        )
        schema.initialize_database(self.db, schema_version=7)
        with closing(connect_validated(self.db)) as d:
            self.assertEqual(d.execute("select count(*) from qr_payment_evidence").fetchone()[0], 3)
            self.assertEqual(d.execute("pragma integrity_check").fetchone()[0], "ok")
            self.assertEqual(d.execute("pragma foreign_key_check").fetchall(), [])

    def test_startup_rejects_invalid_qr_evidence_metadata(self):
        cases = [
            ("mime_unsupported", {"content_type": "text/plain"}),
            ("mime_null", {"content_type": None, "nullable_mime": True}),
            ("sha_not_hex", {"sha256": "g" * 64}),
            ("sha_wrong_length", {"sha256": "a" * 63}),
            ("size_zero", {"size": 0}),
            ("size_negative", {"size": -1}),
            ("photo_ref_empty", {"photo_ref": ""}),
        ]
        for case_name, case in cases:
            with self.subTest(case=case_name):
                self.db = Path(self.tmp.name) / f"evidence-{case_name}.db"
                self._fresh()
                kwargs = dict(case)
                nullable = kwargs.pop("nullable_mime", False)
                if nullable:
                    self._drop_evidence_nullable_content_type()
                if case_name in ("size_zero", "size_negative"):
                    self._drop_evidence_without_size_check()
                self._insert_evidence(
                    "S-START",
                    kwargs.pop("photo_ref", "photo/a.png"),
                    kwargs.pop("content_type", "image/png"),
                    b"png",
                    **kwargs,
                )
                with self.assertRaises(schema.MigrationError):
                    schema.initialize_database(self.db, schema_version=7)


if __name__ == "__main__":
    unittest.main()
