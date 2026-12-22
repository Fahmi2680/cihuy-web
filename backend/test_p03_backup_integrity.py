"""P0-3 backup/restore/QRIS integrity hardening tests.

All databases and media are isolated temporary fixtures. The operational,
UAT, active testing, and demo databases are never opened or mutated.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import os
import subprocess
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from backend import f6, schema
from backend.database import connect_validated
from backend.test_f3_ext_migration import _ExtBase, _mode, _http_req
from backend.test_f8_api import _image_bytes, _http_upload as _product_upload


class P03BackupIntegrityTests(_ExtBase):
    def setUp(self):
        super().setUp()
        with _mode():
            schema.initialize_database(self.db, schema_version=7)
        self.owner = self._auth("owner")
        self.kasir = self._auth("kasir")
        self._last_sale_key = ""
        self._add_catalog(10, "Produk Uji P0-3", 10000, 0)

    def _auth(self, user: str) -> dict[str, str]:
        if self._httpd is None:
            from backend.test_f3_ext_migration import _site

            cm = _site(self.db)
            self._httpd = cm.__enter__()
            self.addCleanup(cm.__exit__, None, None, None)
        return self._login(self._httpd, user)

    def _add_catalog(self, catalog_id: int, name: str, price: int, is_internal: int) -> None:
        category = self._q("select id from product_category where is_active=1 limit 1")
        if category:
            category = category[0]
        if category:
            category_id = int(category["id"] if hasattr(category, "keys") else category[0])
        else:
            with closing(connect_validated(self.db)) as d, d:
                d.execute("insert into product_category(name,is_active) values('Lain',1)")
                category_id = int(d.execute("select max(id) from product_category").fetchone()[0])
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "insert into catalog(id,name,price,type,unit,branch_id,is_active,stock_mode,category_id,is_internal) "
                "values(?,?,1000,'eceran','pcs','PLAJU',1,'independent',?,?)",
                (catalog_id, name, category_id, is_internal),
            )

    def _insert_shift(self, user: str, opened: str) -> int:
        with closing(connect_validated(self.db)) as d:
            d.execute(
                "update duty set closed=coalesce(nullif(trim(closed),''),opened), "
                "sys_close=coalesce(sys_close,sys_open), phys_close=coalesce(phys_close,phys_open) "
                "where closed is null or trim(closed)=''"
            )
            cur = d.execute(
                "insert into duty(user,slot,opened,sys_open,phys_open,float_cash,closed,branch_id) "
                "values(?,?,?,?,?,?,?,?)",
                (user, "Pagi", opened, 100, 100, 0, None, "PLAJU"),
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
    ) -> None:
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
                    price,
                    method,
                    cash,
                    qr,
                    "aktif",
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

    def _set_sale_key(self, sale_key: str) -> None:
        self._last_sale_key = sale_key

    def _upload_qris(self, auth: dict[str, str], filename: str, content: bytes) -> tuple[int, dict, str]:
        boundary = "----P03Boundary7MA4YWxkTrZu0gW"
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"sale_key\"\r\n\r\n{self._last_sale_key}\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"content_type\"\r\n\r\nimage/jpeg\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n".encode(),
            b"Content-Type: image/jpeg\r\n\r\n",
            content,
            f"\r\n--{boundary}--\r\n".encode(),
        ]
        body = b"".join(parts)
        headers = {
            "Origin": "http://localhost:54173",
            "Cookie": auth["Cookie"],
            "X-CSRF-Token": auth["X-CSRF-Token"],
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
        }
        import http.client

        with closing(http.client.HTTPConnection(*self._httpd.server_address, timeout=20)) as conn:
            conn.request("POST", "/api/photo-upload", body, headers)
            res = conn.getresponse()
            raw = res.read()
        return res.status, json.loads(raw) if raw else {}, res.getheader("Set-Cookie") or ""

    def _create_backup(self) -> dict:
        status, body, _ = self._call(self.owner, "backup", {"action": "create"})
        self.assertEqual(status, 200, body)
        return body["backup"]

    def _manifest(self, backup: dict) -> dict:
        return json.loads(Path(backup["manifest_path"]).read_text(encoding="utf-8"))

    def _restore(self, backup: dict, target: Path, overwrite: bool = False) -> tuple[int, dict, str]:
        body = {"action": "restore", "backup_path": backup["backup_path"], "target_path": str(target)}
        if overwrite:
            body["overwrite_target"] = True
        return self._call(self.owner, "backup", body)

    def _media_root(self, backup: dict, key: str) -> Path:
        manifest = self._manifest(backup)
        return Path(backup["backup_path"]).parent / manifest[key]

    def test_p03_backup_manifest_v2_and_restore_all_media(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-MAIN", shift, "kasir", 0, 5000, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-P03-MAIN")
        jpeg = b"\xff\xd8\xff\xe0" + b"p03-qris-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        png = _image_bytes("PNG")
        status, body, _ = _product_upload(self._httpd, self.owner, 10, "produk.png", png, "image/png")
        self.assertEqual(status, 200, body)

        backup = self._create_backup()
        manifest = self._manifest(backup)
        self.assertEqual(manifest["manifest_version"], 2)
        self.assertEqual(manifest["photos_verified"], 1)
        self.assertEqual(manifest["product_photos_verified"], 1)
        self.assertGreaterEqual(manifest["photos_copied"], 1)
        self.assertGreaterEqual(manifest["product_photos_copied"], 1)
        self.assertEqual(manifest["manifest_sha256"], f6._manifest_sha256(manifest))
        self.assertIn("sale", manifest["counts"])
        self.assertIn("qr_payment_evidence", manifest["counts"])
        self.assertIn("catalog", manifest["counts"])
        self.assertGreaterEqual(len(manifest["counts"]), 10)
        self.assertTrue(manifest["photos_files"])
        self.assertTrue(manifest["product_photos_files"])
        self.assertEqual(
            manifest["photos_verified"],
            len(manifest["photos_files"]),
        )
        self.assertEqual(
            manifest["product_photos_verified"],
            len(manifest["product_photos_files"]),
        )

        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]}
        )
        self.assertEqual(status, 200, body)
        self.assertTrue(body["ok"])
        self.assertTrue(body["strict"])
        self.assertEqual(body["qr_count"], 1)
        self.assertEqual(body["product_ref_count"], 1)

        target = Path(self.db).parent / "backup" / "restore-main" / "restore.sqlite"
        status, body, _ = self._restore(backup, target)
        self.assertEqual(status, 200, body)
        self.assertTrue(body["smoke_ok"])
        self.assertEqual(body["photos_verified"], 1)
        self.assertEqual(body["product_photos_verified"], 1)
        self.assertEqual(body["counts"]["qr_payment_evidence"], 1)

        with closing(connect_validated(target)) as db:
            evidence = db.execute(
                "select photo_ref,size_bytes,sha256 from qr_payment_evidence"
            ).fetchall()
            catalog_ref = db.execute("select photo_ref from catalog where id=10").fetchone()[0]
        self.assertEqual(len(evidence), 1)
        photo_ref, size_bytes, sha256 = evidence[0]
        restored_photo = target.parent / "photos" / photo_ref.split("/", 1)[1]
        self.assertTrue(restored_photo.is_file())
        self.assertEqual(restored_photo.stat().st_size, size_bytes)
        self.assertEqual(hashlib.sha256(restored_photo.read_bytes()).hexdigest(), sha256)
        self.assertTrue((target.parent / "product_photos" / catalog_ref.split("/", 1)[1]).is_file())

    def _directory_alias(self, link, destination):
        if os.name == "nt":
            subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(link), str(destination)],
                           check=True, capture_output=True)
            self.assertTrue(link.is_junction())
        else:
            link.symlink_to(destination, target_is_directory=True)
        self.assertTrue(link.samefile(destination))

    def test_root_alias_roundtrip(self):
        root = self.db.parent / "backup"
        canonical = self.db.parent / "backups"
        canonical.mkdir()
        self._directory_alias(root, canonical)
        created = self._create_backup()
        status, body, _ = self._call(self.owner, "backup", {"action": "list"})
        self.assertEqual(status, 200)
        listed, = body["items"]
        name = Path(created["backup_path"]).name
        for key in ("backup_path", "manifest_path", "photos_path", "product_photos_path"):
            with self.subTest(key=key):
                self.assertEqual(Path(listed[key]), Path(created[key]).resolve())
                self.assertEqual(Path(created[key]), Path(created[key]).resolve())
        for source in (root, canonical):
            path = str(source / name)
            with self.subTest(verify=source.name):
                status, result, _ = self._call(self.owner, "backup", {"action": "verify", "backup_path": path})
                self.assertEqual(status, 200, result.get("code"))
                self.assertTrue(result["strict"])
            for dest in (root, canonical):
                with self.subTest(source=source.name, dest=dest.name):
                    target = dest / f"{source.name}-{dest.name}" / "new.sqlite"
                    status, result, _ = self._restore({"backup_path": path}, target)
                    self.assertEqual(status, 200, result.get("code"))
                    self.assertTrue(result["smoke_ok"])
                    self.assertEqual(target.read_bytes(), (canonical / name).read_bytes())

    def test_root_alias_reject_child_links_and_unknown_prefix(self):
        backup = self._create_backup()
        root = Path(backup["backup_path"]).parent
        for label, destination in (("inside", root / "real"), ("outside", self.db.parent / "other")):
            destination.mkdir()
            link = root / label
            self._directory_alias(link, destination)
            with self.subTest(link=label):
                status, body, _ = self._restore(backup, link / "new" / "target.sqlite")
                self.assertEqual((status, body.get("code")), (403, "RESTORE_FORBIDDEN"))
                self.assertEqual(list(destination.iterdir()), [])
            with self.subTest(source=label):
                status, body, _ = self._call(self.owner, "backup", {
                    "action": "verify", "backup_path": str(link / "missing.sqlite")})
                self.assertEqual((status, body.get("code")), (403, "RESTORE_FORBIDDEN"))
        unknown = self.db.parent / "unknown"
        self._directory_alias(unknown, root)
        status, body, _ = self._restore(backup, unknown / "new.sqlite")
        self.assertEqual((status, body.get("code")), (403, "RESTORE_FORBIDDEN"))
        self.assertFalse((root / "new.sqlite").exists())

    def test_root_alias_reject_unsafe_targets(self):
        backup = self._create_backup()
        root = Path(backup["backup_path"]).parent
        (root / "child").mkdir()
        active_link = root / "active.sqlite"
        active_link.hardlink_to(self.db)
        linked = root / "linked.sqlite"
        original = root.parent / "original.sqlite"
        original.write_bytes(b"preserve hardlink")
        linked.hardlink_to(original)
        existing = root / "existing.sqlite"
        existing.write_bytes(b"preserve")
        for target in (root / "child" / ".." / "new.sqlite", Path("../escape.sqlite"),
                       root.parent / "outside.sqlite", self.db, active_link, linked):
            with self.subTest(target=target):
                actual = target if target.is_absolute() else root / target
                before = actual.read_bytes() if actual.exists() else None
                status, body, _ = self._restore(backup, target, overwrite=True)
                self.assertEqual((status, body.get("code")), (403, "RESTORE_FORBIDDEN"))
                self.assertEqual(actual.read_bytes() if actual.exists() else None, before)
        self.assertTrue(linked.samefile(original))
        self.assertTrue(active_link.samefile(self.db))
        self.assertFalse((root.parent / "escape.sqlite").exists())
        status, body, _ = self._restore(backup, existing)
        self.assertEqual((status, body.get("code")), (409, "TARGET_EXISTS"))
        self.assertEqual(existing.read_bytes(), b"preserve")
        self.assertFalse(list(root.glob(".restore-*")))

    def test_p03_backup_list_returns_absolute_paths(self):
        backup = self._create_backup()
        status, body, _ = self._call(self.owner, "backup", {"action": "list"})
        self.assertEqual(status, 200, body)
        items = body["items"]
        self.assertTrue(items)
        item = next((entry for entry in items if entry.get("backup_id") == backup["backup_id"]), None)
        self.assertIsNotNone(item)
        self.assertEqual(item["backup_path"], backup["backup_path"])
        self.assertEqual(item["photos_path"], backup["photos_path"])
        self.assertEqual(item["product_photos_path"], backup["product_photos_path"])
        self.assertTrue(Path(item["manifest_path"]).is_file())
        self.assertTrue(Path(item["photos_path"]).is_dir())
        self.assertTrue(Path(item["product_photos_path"]).is_dir())

    def test_p03_missing_qris_file_fails_verify_and_restore(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-MISS", shift, "kasir", 0, 4000, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-P03-MISS")
        jpeg = b"\xff\xd8\xff\xe0" + b"p03-missing-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        backup = self._create_backup()
        manifest = self._manifest(backup)
        photo = self._media_root(backup, "photos_path") / manifest["photos_files"][0]["path"]
        self.assertTrue(photo.is_file())
        photo.unlink()

        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]}
        )
        self.assertNotEqual(status, 200)
        self.assertIn(body.get("code"), {"BACKUP_MEDIA_MISSING", "BACKUP_PHOTO_MISSING", "BACKUP_MEDIA_MISMATCH"})

        target = Path(self.db).parent / "backup" / "restore-missing-qris" / "restore.sqlite"
        status, body, _ = self._restore(backup, target)
        self.assertNotEqual(status, 200)
        self.assertFalse(target.exists())

    def test_p03_product_photo_tamper_fails_verify_and_restore(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-PROD", shift, "kasir", 1000, 2000, "Kombinasi", "2026-12-18T10:00:00+07:00")
        png = _image_bytes("PNG")
        status, body, _ = _product_upload(self._httpd, self.owner, 10, "produk.png", png, "image/png")
        self.assertEqual(status, 200, body)
        backup = self._create_backup()
        manifest = self._manifest(backup)
        photo = self._media_root(backup, "product_photos_path") / manifest["product_photos_files"][0]["path"]
        self.assertTrue(photo.is_file())
        photo.write_bytes(photo.read_bytes() + b"tamper")

        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]}
        )
        self.assertNotEqual(status, 200)
        self.assertIn(body.get("code"), {"BACKUP_MEDIA_MISMATCH", "BACKUP_PHOTO_MISMATCH", "BACKUP_MEDIA_MISSING"})

        target = Path(self.db).parent / "backup" / "restore-tampered-product" / "restore.sqlite"
        status, body, _ = self._restore(backup, target)
        self.assertNotEqual(status, 200)
        self.assertFalse(target.exists())

    def test_p03_database_checksum_mismatch_fails_verify_and_restore(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-DB", shift, "kasir", 0, 3000, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-P03-DB")
        jpeg = b"\xff\xd8\xff\xe0" + b"p03-db-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        backup = self._create_backup()
        with closing(connect_validated(backup["backup_path"])) as db:
            db.execute("update sale set cash_amount=cash_amount+1 where id='S-P03-DB'")
            db.commit()

        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]}
        )
        self.assertNotEqual(status, 200)
        self.assertEqual(body.get("code"), "BACKUP_CHECKSUM_MISMATCH")

        target = Path(self.db).parent / "backup" / "restore-tampered-db" / "restore.sqlite"
        status, body, _ = self._restore(backup, target)
        self.assertNotEqual(status, 200)
        self.assertFalse(target.exists())

    def test_p03_corrupt_or_missing_manifest_fails(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-MANIFEST", shift, "kasir", 0, 2500, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-P03-MANIFEST")
        jpeg = b"\xff\xd8\xff\xe0" + b"p03-manifest-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        backup = self._create_backup()
        manifest_path = Path(backup["manifest_path"])
        manifest_path.write_text("{not json", encoding="utf-8")

        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]}
        )
        self.assertNotEqual(status, 200)
        self.assertEqual(body.get("code"), "BACKUP_MANIFEST_INVALID")
        target = Path(self.db).parent / "backup" / "restore-corrupt-manifest" / "restore.sqlite"
        status, body, _ = self._restore(backup, target)
        self.assertNotEqual(status, 200)
        self.assertFalse(target.exists())

        backup2 = self._create_backup()
        manifest2 = Path(backup2["manifest_path"])
        manifest2.unlink()
        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": backup2["backup_path"]}
        )
        self.assertNotEqual(status, 200)
        self.assertEqual(body.get("code"), "BACKUP_MANIFEST_MISSING")
        target2 = Path(self.db).parent / "backup" / "restore-missing-manifest" / "restore.sqlite"
        status, body, _ = self._restore(backup2, target2)
        self.assertNotEqual(status, 200)
        self.assertFalse(target2.exists())

    def test_p03_manifest_count_mismatch_with_valid_hash_fails(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-COUNT", shift, "kasir", 0, 1500, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-P03-COUNT")
        jpeg = b"\xff\xd8\xff\xe0" + b"p03-count-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        backup = self._create_backup()
        manifest_path = Path(backup["manifest_path"])
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["counts"]["sale"] += 1
        manifest["manifest_sha256"] = f6._manifest_sha256(manifest)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")

        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]}
        )
        self.assertNotEqual(status, 200)
        self.assertEqual(body.get("code"), "BACKUP_COUNTS_MISMATCH")

    def test_p03_extra_media_file_fails_verify(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-EXTRA", shift, "kasir", 0, 1200, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-P03-EXTRA")
        jpeg = b"\xff\xd8\xff\xe0" + b"p03-extra-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        backup = self._create_backup()
        manifest = self._manifest(backup)
        photo_dir = self._media_root(backup, "photos_path")
        (photo_dir / "unlisted.jpg").write_bytes(b"unlisted")
        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]}
        )
        self.assertNotEqual(status, 200)
        self.assertIn(body.get("code"), {"BACKUP_MEDIA_UNEXPECTED", "BACKUP_MEDIA_MISMATCH"})

    def test_p03_legacy_manifest_with_qris_still_verifies_and_restores(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-LEGACY", shift, "kasir", 0, 2200, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-P03-LEGACY")
        jpeg = b"\xff\xd8\xff\xe0" + b"p03-legacy-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        backup = self._create_backup()
        manifest_path = Path(backup["manifest_path"])
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        legacy = {
            "backup_id": manifest["backup_id"],
            "created_at": manifest["created_at"],
            "created_by": manifest["created_by"],
            "source_database": manifest["source_database"],
            "backup_path": manifest["backup_path"],
            "photos_path": manifest["photos_path"],
            "photos_copied": manifest["photos_copied"],
            "photos_verified": manifest["photos_verified"],
            "product_photos_path": manifest["product_photos_path"],
            "product_photos_copied": manifest["product_photos_copied"],
            "product_photos_verified": manifest["product_photos_verified"],
            "product_photos_sha256": manifest["product_photos_sha256"],
            "schema_version": manifest["schema_version"],
            "integrity_check": manifest["integrity_check"],
            "foreign_key_check": manifest["foreign_key_check"],
            "counts": {
                key: value
                for key, value in manifest["counts"].items()
                if key in {
                    "sale",
                    "correction",
                    "stock_discrepancy",
                    "qr_reconciliation",
                    "qr_payment_evidence",
                }
            },
            "sha256": manifest["sha256"],
            "size_bytes": manifest["size_bytes"],
        }
        manifest_path.write_text(json.dumps(legacy, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")

        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]}
        )
        self.assertEqual(status, 200, body)
        self.assertFalse(body["strict"])

        target = Path(self.db).parent / "backup" / "restore-legacy-qris" / "restore.sqlite"
        status, body, _ = self._restore(backup, target)
        self.assertEqual(status, 200, body)
        with closing(connect_validated(target)) as db:
            evidence = db.execute("select photo_ref from qr_payment_evidence").fetchall()
        self.assertEqual(len(evidence), 1)
        self.assertTrue((target.parent / "photos" / evidence[0][0].split("/", 1)[1]).is_file())

    def test_p03_wal_backup_restore_evidence_complete(self):
        with closing(connect_validated(self.db)) as db:
            db.execute("pragma journal_mode=wal")
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-WAL", shift, "kasir", 0, 2600, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-P03-WAL")
        jpeg = b"\xff\xd8\xff\xe0" + b"p03-wal-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        backup = self._create_backup()
        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]}
        )
        self.assertEqual(status, 200, body)
        target = Path(self.db).parent / "backup" / "restore-wal" / "restore.sqlite"
        status, body, _ = self._restore(backup, target)
        self.assertEqual(status, 200, body)
        with closing(connect_validated(target)) as db:
            evidence = db.execute("select photo_ref,size_bytes,sha256 from qr_payment_evidence").fetchall()
        self.assertEqual(len(evidence), 1)
        photo = target.parent / "photos" / evidence[0][0].split("/", 1)[1]
        self.assertTrue(photo.is_file())
        self.assertEqual(photo.stat().st_size, evidence[0][1])
        self.assertEqual(hashlib.sha256(photo.read_bytes()).hexdigest(), evidence[0][2])

    def test_p03_overwrite_failure_before_replace_leaves_target_intact(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-OLD2", shift, "kasir", 1000, 0, "Tunai", "2026-12-18T09:00:00+07:00")
        old_backup = self._create_backup()
        target = Path(self.db).parent / "backup" / "restore-rollback2" / "restore.sqlite"
        status, body, _ = self._restore(old_backup, target)
        self.assertEqual(status, 200, body)
        before = target.read_bytes()

        self._insert_sale("S-P03-NEW2", shift, "kasir", 0, 2100, "QRIS", "2026-12-18T11:00:00+07:00")
        self._set_sale_key("S-P03-NEW2")
        jpeg = b"\xff\xd8\xff\xe0" + b"p03-new2-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        new_backup = self._create_backup()

        with patch.object(f6, "_verify_stage", side_effect=f6.F6Error(500, "RESTORE_VERIFICATION_FAILED", "forced")):
            status, body, _ = self._restore(new_backup, target, overwrite=True)
        self.assertNotEqual(status, 200)
        self.assertEqual(target.read_bytes(), before)

    def test_p03_restore_failure_leaves_no_partial_target(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-PARTIAL", shift, "kasir", 0, 1100, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-P03-PARTIAL")
        jpeg = b"\xff\xd8\xff\xe0" + b"p03-partial-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        backup = self._create_backup()
        target = Path(self.db).parent / "backup" / "restore-partial" / "restore.sqlite"
        with patch.object(f6, "_verify_stage", side_effect=[None, f6.F6Error(500, "RESTORE_VERIFICATION_FAILED", "forced")]):
            status, body, _ = self._restore(backup, target)
        self.assertNotEqual(status, 200)
        self.assertFalse(target.exists())
        self.assertFalse((target.parent / "photos").exists())
        self.assertFalse((target.parent / "product_photos").exists())

    def test_p03_overwrite_rollback_restores_previous_target(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-OLD", shift, "kasir", 1000, 0, "Tunai", "2026-12-18T09:00:00+07:00")
        self._insert_sale("S-P03-OLD-QRIS", shift, "kasir", 0, 1500, "QRIS", "2026-12-18T09:30:00+07:00")
        self._set_sale_key("S-P03-OLD-QRIS")
        old_jpeg = b"\xff\xd8\xff\xe0" + b"p03-old-qris" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "old.jpg", old_jpeg)
        self.assertEqual(status, 200, body)
        old_photo_ref = body["photo_ref"]
        status, body, _ = _product_upload(self._httpd, self.owner, 10, "old-product.png", _image_bytes("PNG"), "image/png")
        self.assertEqual(status, 200, body)
        old_product_ref = body["photo_ref"]
        self._add_catalog(11, "Produk Uji Baru P0-3", 12000, 0)
        old_backup = self._create_backup()
        target = Path(self.db).parent / "backup" / "restore-rollback" / "restore.sqlite"
        status, body, _ = self._restore(old_backup, target)
        self.assertEqual(status, 200, body)

        self._insert_sale("S-P03-NEW", shift, "kasir", 0, 2000, "QRIS", "2026-12-18T11:00:00+07:00")
        self._set_sale_key("S-P03-NEW")
        new_jpeg = b"\xff\xd8\xff\xe0" + b"p03-new-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "new.jpg", new_jpeg)
        self.assertEqual(status, 200, body)
        new_photo_ref = body["photo_ref"]
        status, body, _ = _product_upload(self._httpd, self.owner, 11, "new-product.png", _image_bytes("PNG"), "image/png")
        self.assertEqual(status, 200, body)
        new_product_ref = body["photo_ref"]
        new_backup = self._create_backup()
        before = target.read_bytes()

        with patch.object(f6, "_verify_stage", side_effect=[None, f6.F6Error(500, "RESTORE_VERIFICATION_FAILED", "forced")]):
            status, body, _ = self._restore(new_backup, target, overwrite=True)
        self.assertNotEqual(status, 200)
        self.assertEqual(target.read_bytes(), before)
        with closing(connect_validated(target)) as db:
            ids = {row[0] for row in db.execute("select id from sale")}
        self.assertIn("S-P03-OLD", ids)
        self.assertNotIn("S-P03-NEW", ids)
        self.assertTrue((target.parent / "photos" / old_photo_ref.split("/", 1)[1]).is_file())
        self.assertFalse((target.parent / "photos" / new_photo_ref.split("/", 1)[1]).exists())
        self.assertTrue((target.parent / "product_photos" / old_product_ref.split("/", 1)[1]).is_file())
        self.assertFalse((target.parent / "product_photos" / new_product_ref.split("/", 1)[1]).exists())

    def _media_refs(self, db_path: Path) -> tuple[set[str], set[str]]:
        with closing(connect_validated(db_path)) as db:
            qr = {row[0] for row in db.execute("select photo_ref from qr_payment_evidence")}
            product = {
                row[0]
                for row in db.execute(
                    "select photo_ref from catalog "
                    "where photo_ref is not null and trim(photo_ref) <> '' "
                    "and photo_ref like 'product_photos/%'"
                )
            }
        return qr, product

    def _media_path(self, root: Path, ref: str) -> Path:
        subdir = "photos" if ref.startswith("photo/") else "product_photos"
        return root / subdir / ref.split("/", 1)[1]

    def _seed_old_media(self, case: str) -> None:
        if case in ("photos_filled_product_empty", "photos_filled_product_filled"):
            shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
            self._insert_sale(
                f"S-P03-OLD-{case}", shift, "kasir", 0, 1500, "QRIS",
                "2026-12-18T09:00:00+07:00",
            )
            self._set_sale_key(f"S-P03-OLD-{case}")
            jpeg = b"\xff\xd8\xff\xe0" + f"p03-old-{case}".encode() * 20 + b"\xff\xd9"
            status, body, _ = self._upload_qris(self.owner, "old.jpg", jpeg)
            self.assertEqual(status, 200, body)
        if case in ("photos_empty_product_filled", "photos_filled_product_filled"):
            status, body, _ = _product_upload(
                self._httpd, self.owner, 10, "old-product.png",
                _image_bytes("PNG"), "image/png",
            )
            self.assertEqual(status, 200, body)

    def _make_old_target(self, case: str, target: Path) -> tuple[dict, bytes, set[str], set[str]]:
        self._seed_old_media(case)
        old_backup = self._create_backup()
        status, body, _ = self._restore(old_backup, target)
        self.assertEqual(status, 200, body)
        (target.parent / "photos").mkdir(parents=True, exist_ok=True)
        (target.parent / "product_photos").mkdir(parents=True, exist_ok=True)
        old_qr, old_product = self._media_refs(target)
        return old_backup, target.read_bytes(), old_qr, old_product

    def _make_new_backup(self, case: str) -> tuple[dict, str, str]:
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        sale_id = f"S-P03-INJ-{case}"
        self._insert_sale(sale_id, shift, "kasir", 0, 2000, "QRIS", "2026-12-18T11:00:00+07:00")
        self._set_sale_key(sale_id)
        jpeg = b"\xff\xd8\xff\xe0" + f"p03-new-{case}".encode() * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "new.jpg", jpeg)
        self.assertEqual(status, 200, body)
        new_qr = body["photo_ref"]
        with closing(connect_validated(self.db)) as d:
            if d.execute("select id from catalog where id=11").fetchone() is None:
                self._add_catalog(11, "Produk Uji Injeksi", 10000, 0)
        status, body, _ = _product_upload(
            self._httpd, self.owner, 11, f"new-{case}.png",
            _image_bytes("PNG"), "image/png",
        )
        self.assertEqual(status, 200, body)
        new_product = body["photo_ref"]
        new_backup = self._create_backup()
        return new_backup, new_qr, new_product

    def _inject_replace_failure(self, fail_at: str):
        real_replace = os.replace

        def flaky(source, destination):
            src, dst = str(source), str(destination)
            src_n = src.replace("\\", "/")
            dst_n = dst.replace("\\", "/")
            if ".restore-" in src_n:
                if (
                    fail_at == "photos"
                    and src_n.endswith("/photos")
                    and dst_n.endswith("/photos")
                ):
                    raise OSError("injected photos replace")
                if (
                    fail_at == "product_photos"
                    and src_n.endswith("/product_photos")
                    and dst_n.endswith("/product_photos")
                ):
                    raise OSError("injected product_photos replace")
                if fail_at == "db" and src_n.endswith("/db"):
                    raise OSError("injected db replace")
            return real_replace(source, destination)

        return patch("os.replace", side_effect=flaky)

    def _run_overwrite_injection(self, case: str, fail_at: str) -> None:
        target = (
            Path(self.db).parent
            / "backup"
            / f"restore-inj-{case}-{fail_at}"
            / "restore.sqlite"
        )
        old_backup, old_bytes, old_qr, old_product = self._make_old_target(case, target)
        new_backup, new_qr, new_product = self._make_new_backup(case)

        with self._inject_replace_failure(fail_at):
            status, body, _ = self._restore(new_backup, target, overwrite=True)

        self.assertNotEqual(status, 200, body)
        self.assertEqual(body.get("ok"), False)
        self.assertEqual(target.read_bytes(), old_bytes)
        self.assertEqual(self._media_refs(target), (old_qr, old_product))
        for ref in old_qr | old_product:
            self.assertTrue(self._media_path(target.parent, ref).is_file(), ref)
        for ref in (new_qr, new_product):
            self.assertFalse(self._media_path(target.parent, ref).exists(), ref)

        match = re.search(r"rollback (\S+)", body.get("error", ""))
        self.assertIsNotNone(match, body)
        assert match is not None
        rollback = Path(match.group(1))
        self.assertTrue((rollback / "snapshot" / "complete").exists(), rollback)
        rollback_qr, rollback_product = self._media_refs(rollback / "snapshot" / "target.sqlite")
        self.assertEqual((rollback_qr, rollback_product), (old_qr, old_product))
        for ref in old_qr | old_product:
            self.assertTrue(
                self._media_path(rollback / "snapshot", ref).is_file(),
                ref,
            )

    def _run_overwrite_rollback_failure(self, case: str) -> None:
        target = (
            Path(self.db).parent
            / "backup"
            / f"restore-rollbackfail-{case}"
            / "restore.sqlite"
        )
        old_backup, old_bytes, old_qr, old_product = self._make_old_target(case, target)
        new_backup, new_qr, new_product = self._make_new_backup(case)

        with patch.object(
            f6, "_restore_rollback", side_effect=OSError("injected rollback failure")
        ), self._inject_replace_failure("db"):
            status, body, _ = self._restore(new_backup, target, overwrite=True)

        self.assertEqual(status, 500, body)
        self.assertEqual(body.get("code"), "RESTORE_ROLLBACK_FAILED")
        self.assertIn("salinan disimpan di", body.get("error", ""))
        match = re.search(r"salinan disimpan di (\S+)", body.get("error", ""))
        self.assertIsNotNone(match, body)
        assert match is not None
        rollback = Path(match.group(1))
        self.assertTrue((rollback / "snapshot" / "complete").exists(), rollback)
        rollback_qr, rollback_product = self._media_refs(rollback / "snapshot" / "target.sqlite")
        self.assertEqual((rollback_qr, rollback_product), (old_qr, old_product))
        self.assertEqual(old_bytes, (rollback / "snapshot" / "target.sqlite").read_bytes())
        # Target mungkin masih partial; rollback copy harus utuh dan dapat dipakai.
        rollback_ids = self._dump_ids(rollback / "snapshot" / "target.sqlite")
        if old_qr:
            self.assertIn(f"S-P03-OLD-{case}", rollback_ids)
        self.assertNotIn(f"S-P03-INJ-{case}", rollback_ids)

    def _dump_ids(self, db_path: Path) -> set[str]:
        with closing(connect_validated(db_path)) as db:
            return {row[0] for row in db.execute("select id from sale")}

    def test_p03_path_traversal_and_outside_root_rejected(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-PATH", shift, "kasir", 0, 1800, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-P03-PATH")
        jpeg = b"\xff\xd8\xff\xe0" + b"p03-path-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        backup = self._create_backup()

        outside = Path(self.tmp.name) / "outside-restore.sqlite"
        status, body, _ = self._restore(backup, outside)
        self.assertEqual(status, 403, body)
        self.assertFalse(outside.exists())

        outside_backup = Path(self.tmp.name) / "outside-backups"
        shutil.copytree(Path(self.db).parent / "backup", outside_backup)
        outside_db = next(outside_backup.glob("cihuy-*.sqlite"))
        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": str(outside_db)}
        )
        self.assertEqual(status, 403, body)
        status, body, _ = self._restore(backup, outside / "restore.sqlite")
        self.assertEqual(status, 403, body)

        manifest_path = Path(backup["manifest_path"])
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["photos_path"] = "../photos"
        manifest["manifest_sha256"] = f6._manifest_sha256(manifest)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]}
        )
        self.assertNotEqual(status, 200)

    def test_p03_rbac_and_csrf_still_enforced(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-RBAC", shift, "kasir", 0, 900, "QRIS", "2026-12-18T10:00:00+07:00")
        status, body, _ = self._call(self.kasir, "backup", {"action": "create"})
        self.assertEqual(status, 403, body)
        status, body, _ = _http_req(
            self._httpd,
            "POST",
            "backup",
            {"action": "create"},
            cookie=self.owner["Cookie"],
        )
        self.assertEqual(status, 403, body)

    def test_p03_symlink_media_rejected(self):
        shift = self._insert_shift("kasir", "2026-12-18 08:00:00")
        self._insert_sale("S-P03-SYM", shift, "kasir", 0, 700, "QRIS", "2026-12-18T10:00:00+07:00")
        self._set_sale_key("S-P03-SYM")
        jpeg = b"\xff\xd8\xff\xe0" + b"p03-sym-proof" * 20 + b"\xff\xd9"
        status, body, _ = self._upload_qris(self.owner, "bukti.jpg", jpeg)
        self.assertEqual(status, 200, body)
        backup = self._create_backup()
        manifest = self._manifest(backup)
        photo_dir = self._media_root(backup, "photos_path")
        outside = Path(self.tmp.name) / "symlink-target.bin"
        outside.write_bytes(b"outside")
        try:
            (photo_dir / "link.jpg").symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation unavailable on this platform")
        status, body, _ = self._call(
            self.owner, "backup", {"action": "verify", "backup_path": backup["backup_path"]}
        )
        self.assertNotEqual(status, 200)
        self.assertIn(body.get("code"), {"BACKUP_MEDIA_UNSAFE", "BACKUP_MEDIA_UNEXPECTED", "BACKUP_MEDIA_MISMATCH"})



_CASES = (
    "photos_empty_product_empty",
    "photos_filled_product_empty",
    "photos_empty_product_filled",
    "photos_filled_product_filled",
)
_STEPS = ("photos", "product_photos", "db")

for _case in _CASES:
    for _step in _STEPS:
        def _test(self, _case=_case, _step=_step):
            self._run_overwrite_injection(_case, _step)

        _test.__name__ = f"test_p03_overwrite_injection_{_case}_{_step}"
        setattr(P03BackupIntegrityTests, _test.__name__, _test)

for _case in _CASES:
    def _test_rollback(self, _case=_case):
        self._run_overwrite_rollback_failure(_case)

    _test_rollback.__name__ = f"test_p03_overwrite_rollback_failure_{_case}"
    setattr(P03BackupIntegrityTests, _test_rollback.__name__, _test_rollback)

if __name__ == "__main__":
    unittest.main()