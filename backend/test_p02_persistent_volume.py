"""P0-2 persistent-volume and production database path tests.

All databases and media live under a temporary directory inside
``.local/test/``. The real ``/data`` path is only used for resolver policy
checks; nothing is created there. Operational, UAT, and existing testing
databases are never touched.
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from backend import schema
from backend.database import (
    DEFAULT_DEMO_DIR,
    DEFAULT_TEST_DIR,
    DEFAULT_TESTING_DIR,
    DEFAULT_UAT_DIR,
    connect_validated,
    resolve_database_path,
    resolve_production_root,
)

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None  # type: ignore[assignment]


ORIGIN = "http://127.0.0.1:0"


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _http(
    port: int,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    headers: dict[str, str] | None = None,
):
    merged = {"Origin": f"http://127.0.0.1:{port}", "Accept": "application/json"}
    if headers:
        merged.update(headers)
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        merged["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request(method, path, body=data, headers=merged)
        response = conn.getresponse()
        raw = response.read()
        return response.status, raw, response.getheaders()
    finally:
        conn.close()


def _request_full(
    port: int,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
    token: str | None = None,
):
    headers = {}
    if cookie:
        headers["Cookie"] = cookie
    if token:
        headers["X-CSRF-Token"] = token
    status, raw, header_list = _http(
        port, method, path, body=body, headers=headers
    )
    return status, raw, dict(header_list)


def _request(
    port: int,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    auth: dict[str, str] | None = None,
):
    cookie = auth["Cookie"] if auth else None
    token = auth["X-CSRF-Token"] if auth else None
    status, raw, headers = _request_full(
        port, method, path, body=body, cookie=cookie, token=token
    )
    return status, json.loads(raw) if raw else {}, headers


def _get_cookie(set_cookie: str | list[tuple[str, str]], name: str) -> str:
    values = (
        [value for _key, value in set_cookie]
        if isinstance(set_cookie, list)
        else [set_cookie]
    )
    for value in values:
        for part in value.split(","):
            part = part.strip()
            if part.startswith(name + "="):
                return part.split(";")[0]
    raise LookupError(f"cookie not found: {name}")


def _login(port: int, user: str, db: Path | None = None) -> dict[str, str]:
    status, raw, headers = _http(port, "GET", "/api/csrf-token")
    assert status == 200, raw
    pre_body = json.loads(raw)
    preauth = _get_cookie(headers, "csrf_preauth").split(";")[0]
    status, raw, headers = _http(
        port,
        "POST",
        "/api/login",
        body={"user": user, "password": schema._fixture_password(db, user)},
        headers={"Cookie": preauth, "X-CSRF-Token": pre_body["csrf_token"]},
    )
    assert status == 200, raw
    cookie = _get_cookie(headers, "session_token").split(";")[0]
    status, raw, _ = _http(
        port, "GET", "/api/csrf-token", headers={"Cookie": cookie}
    )
    assert status == 200, raw
    body = json.loads(raw)
    return {"Cookie": cookie, "X-CSRF-Token": body["csrf_token"]}


def _multipart(
    fields: dict[str, str], filename: str, data: bytes, content_type: str
) -> tuple[bytes, str]:
    boundary = "----p02-boundary-20261220"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        )
        chunks.append(str(value).encode())
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}\r\n".encode())
    chunks.append(
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode()
    )
    chunks.append(data)
    chunks.append(f"\r\n--{boundary}--\r\n".encode())
    return b"".join(chunks), boundary


def _upload(
    port: int,
    auth: dict[str, str],
    path: str,
    fields: dict[str, str],
    filename: str,
    data: bytes,
    content_type: str,
) -> tuple[int, dict]:
    body, boundary = _multipart(fields, filename, data, content_type)
    headers = {
        "Origin": f"http://127.0.0.1:{port}",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Cookie": auth["Cookie"],
        "X-CSRF-Token": auth["X-CSRF-Token"],
    }
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        conn.request("POST", path, body=body, headers=headers)
        response = conn.getresponse()
        raw = response.read()
        return response.status, json.loads(raw) if raw else {}
    finally:
        conn.close()


def _image_bytes(fmt: str, size=(120, 90), color=(20, 120, 200)) -> bytes:
    assert Image is not None
    buffer = __import__("io").BytesIO()
    Image.new("RGB", size, color).save(buffer, format=fmt)
    return buffer.getvalue()


class P02PersistentVolumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repo = Path(__file__).resolve().parents[1]
        cls.dist = cls.repo / "frontend" / "dist"
        if not (cls.dist / "index.html").is_file():
            raise unittest.SkipTest("frontend/dist is missing; run npm run build first")

        cls.tmp = Path(tempfile.mkdtemp(prefix="p02-", dir=str(DEFAULT_TEST_DIR)))
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        cls.root = cls.tmp / "volume"
        cls.root.mkdir()
        cls.db = cls.root / "cihuy.sqlite"
        cls.log_path = cls.tmp / "production.log"

        with patch.dict(
            os.environ,
            {
                "CIHUY_DATA_ROOT": str(cls.root),
                "CIHUY_DEV_MODE": "true",
                "CIHUY_TEST_MODE": "false",
            },
        ):
            schema.initialize_database(cls.db, schema_version=7)

        cls.port = _free_port()
        cls.env = os.environ.copy()
        cls.env.update(
            {
                "CIHUY_DATA_ROOT": str(cls.root),
                "CIHUY_DB_PATH": str(cls.db),
                "CIHUY_STATIC_DIR": str(cls.dist),
                "CIHUY_ALLOWED_ORIGINS": f"http://127.0.0.1:{cls.port}",
                "CIHUY_DEV_MODE": "false",
                "CIHUY_TEST_MODE": "false",
                "PYTHONUNBUFFERED": "1",
            }
        )
        cls.log_handle = cls.log_path.open("ab")
        cls.proc = cls._start_server()
        cls.owner = _login(cls.port, "owner", cls.db)
        cls.kasir = _login(cls.port, "kasir", cls.db)

    @classmethod
    def tearDownClass(cls) -> None:
        if getattr(cls, "proc", None) and cls.proc.poll() is None:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
                cls.proc.wait(timeout=5)
        handle = getattr(cls, "log_handle", None)
        if handle is not None:
            handle.close()

    @classmethod
    def _start_server(cls) -> subprocess.Popen:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "backend.production",
                "--host",
                "127.0.0.1",
                "--port",
                str(cls.port),
                "--db",
                str(cls.db),
                "--data-root",
                str(cls.root),
                "--static-dir",
                str(cls.dist),
            ],
            cwd=cls.repo,
            env=cls.env,
            stdout=cls.log_handle,
            stderr=subprocess.STDOUT,
        )
        deadline = time.time() + 12
        last = ""
        while time.time() < deadline:
            if proc.poll() is not None:
                raise AssertionError(
                    "production server exited early: "
                    + cls.log_path.read_text(errors="replace")[-2000:]
                )
            try:
                status, body, _ = _request(cls.port, "GET", "/api/health")
                if status == 200 and body.get("ok"):
                    return proc
                last = json.dumps(body)[:500]
            except OSError as exc:
                last = str(exc)
            time.sleep(0.1)
        raise AssertionError(f"production server not ready: {last}")

    @classmethod
    def _restart_server(cls) -> None:
        if cls.proc.poll() is None:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
                cls.proc.wait(timeout=5)
        cls.proc = cls._start_server()
        cls.owner = _login(cls.port, "owner", cls.db)
        cls.kasir = _login(cls.port, "kasir", cls.db)

    def _q(self, sql: str, args=()):
        with closing(connect_validated(self.db)) as conn:
            return conn.execute(sql, args).fetchall()

    def _execute(self, sql: str, args=()):
        with closing(connect_validated(self.db)) as conn, conn:
            conn.execute(sql, args)

    def _ensure_catalog(self) -> int:
        with closing(connect_validated(self.db)) as conn, conn:
            category = conn.execute(
                "select id from product_category where is_active=1 limit 1"
            ).fetchone()
            if category is None:
                cur = conn.execute(
                    "insert into product_category(name,is_active) values('Lain P0-2',1)"
                )
                category_id = int(cur.lastrowid)
            else:
                category_id = int(category[0])
            existing = conn.execute(
                "select id from catalog where id=10"
            ).fetchone()
            if existing is None:
                conn.execute(
                    "insert into catalog(id,name,price,type,unit,branch_id,is_active,"
                    "stock_mode,category_id,is_internal) "
                    "values(10,'Produk P0-2',10000,'eceran','pcs','PLAJU',1,"
                    "'independent',?,0)",
                    (category_id,),
                )
            return category_id

    def _ensure_qris_sale(self, sale_id: str = "S-P02-QRIS") -> None:
        with closing(connect_validated(self.db)) as conn, conn:
            duty = conn.execute(
                "select id from duty where closed is null limit 1"
            ).fetchone()
            if duty is None:
                cur = conn.execute(
                    "insert into duty(user,slot,opened,sys_open,phys_open,float_cash,closed,branch_id) "
                    "values('kasir','Pagi','2026-12-20 08:00:00',100,100,0,NULL,'PLAJU')"
                )
                duty_id = int(cur.lastrowid)
            else:
                duty_id = int(duty[0])
            conn.execute(
                "insert or replace into sale(id,duty_id,seller,branch_id,menu,qty,method,"
                "received,payment_method,cash_amount,qr_amount,status,confirmed,created) "
                "values(?,?,'kasir','PLAJU',0,1,'QRIS',5000,'QRIS',0,5000,'aktif',1,?"
                ")",
                (sale_id, duty_id, "2026-12-20T10:00:00+07:00"),
            )
            conn.execute(
                "insert or replace into sale_item(sale_id,catalog_id,quantity,"
                "historical_price,subtotal,historical_name) "
                "values(?,5,1,5000,5000,'Paket P0-2')",
                (sale_id,),
            )
            conn.execute(
                "insert or replace into stock_movement(branch_id,catalog_id,type,quantity,"
                "actor,reference_id,reason) "
                "values('PLAJU',5,'keluar',1,'kasir',?,'Penjualan')",
                (sale_id,),
            )

    # ------------------------------------------------------------------
    # Path policy
    # ------------------------------------------------------------------
    def test_01_data_path_accepted_with_explicit_root(self) -> None:
        resolved = resolve_database_path(
            "/data/cihuy.sqlite", production_root="/data"
        )
        self.assertEqual(resolved.name, "cihuy.sqlite")
        self.assertEqual(resolved.parent.name, "data")

        with patch.dict(
            os.environ,
            {"CIHUY_DATA_ROOT": "/data", "CIHUY_DEV_MODE": "false", "CIHUY_TEST_MODE": "false"},
        ):
            self.assertEqual(
                resolve_database_path("/data/cihuy.sqlite"),
                Path("/data/cihuy.sqlite").resolve(),
            )

    def test_02_path_outside_mount_rejected(self) -> None:
        outside = self.tmp / "outside"
        outside.mkdir()
        with patch.dict(
            os.environ,
            {"CIHUY_DEV_MODE": "false", "CIHUY_TEST_MODE": "false"},
        ):
            with self.assertRaises(ValueError):
                resolve_database_path(
                    str(outside / "cihuy.sqlite"), production_root=self.root
                )
            with self.assertRaises(ValueError):
                resolve_database_path(
                    str(self.root / "cihuy.sqlite"), production_root="/data"
                )

    def test_03_path_traversal_rejected(self) -> None:
        with patch.dict(
            os.environ,
            {"CIHUY_DEV_MODE": "false", "CIHUY_TEST_MODE": "false"},
        ):
            with self.assertRaises(ValueError):
                resolve_database_path(
                    str(self.root / ".." / "outside.sqlite"), production_root=self.root
                )
            with self.assertRaises(ValueError):
                resolve_database_path(
                    str(self.root / "sub" / ".." / ".." / "outside.sqlite"),
                    production_root=self.root,
                )

    def test_04_symlink_escape_rejected(self) -> None:
        with patch.dict(
            os.environ,
            {"CIHUY_DEV_MODE": "false", "CIHUY_TEST_MODE": "false"},
        ):
            self._assert_symlink_escape_rejected()

    def _assert_symlink_escape_rejected(self) -> None:
        outside_target = self.tmp / "outside-target"
        outside_target.mkdir()
        (outside_target / "db.sqlite").write_bytes(b"not a database")
        link = self.root / "link"
        try:
            link.symlink_to(outside_target, target_is_directory=True)
        except OSError:
            # Windows without symlink privilege: exercise the same pre-resolution
            # rejection deterministically instead of following the link.
            with patch(
                "backend.database._reject_symlink_components",
                side_effect=ValueError("symbolic links"),
            ):
                with self.assertRaises(ValueError):
                    resolve_database_path(
                        str(link / "db.sqlite"), production_root=self.root
                    )
            return
        try:
            with self.assertRaises(ValueError):
                resolve_database_path(
                    str(link / "db.sqlite"), production_root=self.root
                )
        finally:
            link.unlink(missing_ok=True)

        file_link = self.root / "file-link.sqlite"
        try:
            file_link.symlink_to(outside_target / "db.sqlite")
        except OSError:
            with patch(
                "backend.database._reject_symlink_components",
                side_effect=ValueError("symbolic links"),
            ):
                with self.assertRaises(ValueError):
                    resolve_database_path(
                        str(file_link), production_root=self.root
                    )
            return
        try:
            with self.assertRaises(ValueError):
                resolve_database_path(str(file_link), production_root=self.root)
        finally:
            file_link.unlink(missing_ok=True)

    def test_05_unauthorized_root_and_testing_db_as_production_rejected(self) -> None:
        with patch.dict(
            os.environ,
            {"CIHUY_DEV_MODE": "false", "CIHUY_TEST_MODE": "false"},
        ):
            with self.assertRaises(ValueError):
                resolve_database_path(
                    str(DEFAULT_TEST_DIR / "p02-test.sqlite"),
                    production_root=self.root,
                )
            with self.assertRaises(ValueError):
                resolve_database_path(
                    str(self.tmp / "outside.sqlite"),
                    production_root=self.root,
                )
            with self.assertRaises(ValueError):
                resolve_production_root("/")
            with self.assertRaises(ValueError):
                resolve_production_root("relative/path")

        with patch.dict(
            os.environ,
            {
                "CIHUY_DATA_ROOT": str(self.root),
                "CIHUY_DEV_MODE": "false",
                "CIHUY_TEST_MODE": "false",
            },
        ):
            self.assertEqual(
                resolve_database_path(str(self.root / "cihuy.sqlite")),
                self.root / "cihuy.sqlite",
            )
            with self.assertRaises(ValueError):
                resolve_database_path(str(DEFAULT_TEST_DIR / "p02-test.sqlite"))

    # ------------------------------------------------------------------
    # Persistence / schema / WAL
    # ------------------------------------------------------------------
    def test_06_database_create_reopen_and_idempotent_startup(self) -> None:
        created = self.root / "created.sqlite"
        with patch.dict(
            os.environ,
            {
                "CIHUY_DATA_ROOT": str(self.root),
                "CIHUY_DEV_MODE": "false",
                "CIHUY_TEST_MODE": "false",
            },
        ):
            schema.initialize_database(created, schema_version=7)
            with connect_validated(created) as conn, conn:
                conn.execute(
                    "create table p02_marker(id integer primary key, value text)"
                )
                conn.execute(
                    "insert into p02_marker(value) values('survives-idempotent-startup')"
                )
            before = "\n".join(sorted(conn_dump(created)))
            schema.initialize_database(created, schema_version=7)
            after = "\n".join(sorted(conn_dump(created)))
            self.assertEqual(before, after)
            with connect_validated(created) as conn:
                self.assertEqual(
                    conn.execute(
                        "select value from p02_marker where id=1"
                    ).fetchone()[0],
                    "survives-idempotent-startup",
                )
                self.assertEqual(
                    conn.execute("pragma user_version").fetchone()[0], 7
                )

    def test_07_data_persists_after_production_restart(self) -> None:
        self._execute(
            "create table if not exists p02_restart_marker(id integer primary key, value text)"
        )
        self._execute(
            "insert or replace into p02_restart_marker(id,value) values(1,'after-restart')"
        )
        self._restart_server()
        self.assertEqual(
            self._q(
                "select value from p02_restart_marker where id=1"
            )[0][0],
            "after-restart",
        )

    def test_08_wal_shm_and_busy_timeout(self) -> None:
        wal_db = self.root / "wal.sqlite"
        with patch.dict(
            os.environ,
            {
                "CIHUY_DATA_ROOT": str(self.root),
                "CIHUY_DEV_MODE": "false",
                "CIHUY_TEST_MODE": "false",
            },
        ):
            schema.initialize_database(wal_db, schema_version=7)
            writer = connect_validated(wal_db)
            reader = connect_validated(wal_db)
            try:
                self.assertEqual(
                    writer.execute("pragma journal_mode").fetchone()[0].lower(),
                    "wal",
                )
                self.assertEqual(
                    writer.execute("pragma busy_timeout").fetchone()[0], 5000
                )
                writer.execute(
                    "create table p02_wal_marker(id integer primary key, value text)"
                )
                writer.execute("insert into p02_wal_marker(value) values('wal')")
                writer.commit()
                wal_file = Path(str(wal_db) + "-wal")
                shm_file = Path(str(wal_db) + "-shm")
                self.assertTrue(wal_file.exists(), "SQLite -wal file not created")
                self.assertTrue(shm_file.exists(), "SQLite -shm file not created")
                self.assertEqual(
                    reader.execute(
                        "select value from p02_wal_marker where id=1"
                    ).fetchone()[0],
                    "wal",
                )
            finally:
                writer.close()
                reader.close()

            with connect_validated(wal_db) as conn:
                self.assertEqual(
                    conn.execute("pragma journal_mode").fetchone()[0].lower(), "wal"
                )
                self.assertEqual(
                    conn.execute("pragma busy_timeout").fetchone()[0], 5000
                )
                self.assertEqual(
                    conn.execute(
                        "select value from p02_wal_marker where id=1"
                    ).fetchone()[0],
                    "wal",
                )

    # ------------------------------------------------------------------
    # Media upload/download/delete and restart
    # ------------------------------------------------------------------
    def test_09_media_persistence_upload_delete_and_restart(self) -> None:
        self._ensure_catalog()
        self._ensure_qris_sale()
        qris_bytes = b"\xff\xd8\xff\xe0" + b"p02-qris-evidence" + b"\xff\xd9"
        status, body = _upload(
            self.port,
            self.kasir,
            "/api/photo-upload",
            {"sale_key": "S-P02-QRIS", "content_type": "image/jpeg"},
            "bukti.jpg",
            qris_bytes,
            "image/jpeg",
        )
        self.assertEqual(status, 200, body)
        qris_ref = body["photo_ref"]
        self.assertTrue(qris_ref.startswith("photo/"))
        qris_file = self.root / "photos" / qris_ref.split("/", 1)[1]
        self.assertEqual(qris_file.read_bytes(), qris_bytes)

        png = _image_bytes("PNG")
        status, body = _upload(
            self.port,
            self.owner,
            "/api/catalog-photo-upload",
            {"catalog_id": "10"},
            "produk.png",
            png,
            "image/png",
        )
        self.assertEqual(status, 200, body)
        product_ref = body["photo_ref"]
        self.assertTrue(product_ref.startswith("product_photos/"))
        product_file = self.root / "product_photos" / product_ref.split("/", 1)[1]
        self.assertEqual(product_file.read_bytes(), png)
        self.assertEqual(
            self._q("select photo_ref from catalog where id=10")[0][0],
            product_ref,
        )

        status, raw, _ = self._download(
            "/api/photo/" + qris_ref, self.kasir
        )
        self.assertEqual(status, 200)
        self.assertEqual(raw, qris_bytes)
        status, raw, _ = self._download(
            "/api/catalog-photo/" + product_ref, self.owner
        )
        self.assertEqual(status, 200)
        self.assertEqual(raw, png)

        backup_file = self.root / "backup" / "p02-backup.json"
        backup_file.write_text('{"p02":"backup-persists"}', encoding="utf-8")
        self._restart_server()
        status, raw, _ = self._download(
            "/api/photo/" + qris_ref, self.kasir
        )
        self.assertEqual(status, 200)
        self.assertEqual(raw, qris_bytes)
        status, raw, _ = self._download(
            "/api/catalog-photo/" + product_ref, self.owner
        )
        self.assertEqual(status, 200)
        self.assertEqual(raw, png)

        status, body, _ = self._request_json(
            "POST",
            "/api/catalog-photo-delete",
            {"catalog_id": 10},
            self.owner,
        )
        self.assertEqual(status, 200, body)
        self.assertTrue(body.get("deleted"))
        self.assertFalse(product_file.exists())
        self.assertIsNone(self._q("select photo_ref from catalog where id=10")[0][0])
        status, _, _ = self._download(
            "/api/catalog-photo/" + product_ref, self.owner
        )
        self.assertEqual(status, 404)
        # QRIS evidence remains after product deletion and restart.
        status, raw, _ = self._download(
            "/api/photo/" + qris_ref, self.kasir
        )
        self.assertEqual(status, 200)
        self.assertEqual(raw, qris_bytes)
        self.assertTrue(backup_file.exists())
        self.assertEqual(backup_file.read_text(encoding="utf-8"), '{"p02":"backup-persists"}')

    # ------------------------------------------------------------------
    # Permissions
    # ------------------------------------------------------------------
    def test_10_permission_failure_fails_startup_and_health(self) -> None:
        # Cross-platform startup failure: the photos path exists as a regular
        # file, so the directory cannot be created/used.
        blocked_root = self.tmp / "blocked-root"
        blocked_root.mkdir()
        blocked_db = blocked_root / "cihuy.sqlite"
        with patch.dict(
            os.environ,
            {
                "CIHUY_DATA_ROOT": str(blocked_root),
                "CIHUY_DEV_MODE": "false",
                "CIHUY_TEST_MODE": "false",
            },
        ):
            schema.initialize_database(blocked_db, schema_version=7)
        (blocked_root / "photos").write_text("not a directory", encoding="utf-8")
        env = os.environ.copy()
        env.update(
            {
                "CIHUY_DATA_ROOT": str(blocked_root),
                "CIHUY_DB_PATH": str(blocked_db),
                "CIHUY_STATIC_DIR": str(self.dist),
                "CIHUY_ALLOWED_ORIGINS": f"http://127.0.0.1:{_free_port()}",
                "CIHUY_DEV_MODE": "false",
                "CIHUY_TEST_MODE": "false",
            }
        )
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "backend.production",
                "--host",
                "127.0.0.1",
                "--port",
                "0",
                "--db",
                str(blocked_db),
                "--data-root",
                str(blocked_root),
                "--static-dir",
                str(self.dist),
            ],
            cwd=self.repo,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            out, _ = proc.communicate(timeout=10)
            self.assertEqual(proc.returncode, 1, out)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)

        # Health 503 when a media directory is unavailable, and recovery when
        # it is restored. This works on Windows without relying on chmod.
        health_root = self.tmp / "health-root"
        health_root.mkdir()
        health_db = health_root / "cihuy.sqlite"
        with patch.dict(
            os.environ,
            {
                "CIHUY_DATA_ROOT": str(health_root),
                "CIHUY_DEV_MODE": "false",
                "CIHUY_TEST_MODE": "false",
            },
        ):
            schema.initialize_database(health_db, schema_version=7)
        port = _free_port()
        env = os.environ.copy()
        env.update(
            {
                "CIHUY_DATA_ROOT": str(health_root),
                "CIHUY_DB_PATH": str(health_db),
                "CIHUY_STATIC_DIR": str(self.dist),
                "CIHUY_ALLOWED_ORIGINS": f"http://127.0.0.1:{port}",
                "CIHUY_DEV_MODE": "false",
                "CIHUY_TEST_MODE": "false",
                "PYTHONUNBUFFERED": "1",
            }
        )
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "backend.production",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--db",
                str(health_db),
                "--data-root",
                str(health_root),
                "--static-dir",
                str(self.dist),
            ],
            cwd=self.repo,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            self._wait_health(port, 200)
            photos = health_root / "photos"
            shutil.rmtree(photos)
            photos.write_text("blocked", encoding="utf-8")
            try:
                status, body, _ = _request(port, "GET", "/api/health")
                self.assertEqual(status, 503)
                self.assertFalse(body.get("ok"))
                self.assertFalse(body["checks"]["media"])
                text = json.dumps(body)
                self.assertNotIn(str(health_root), text)
                self.assertNotIn(str(health_db), text)
            finally:
                photos.unlink(missing_ok=True)
                photos.mkdir()
                os.chmod(photos, 0o755)
            self._wait_health(port, 200)

            # On POSIX non-root, also verify a real chmod denial.
            if os.name != "nt" and hasattr(os, "geteuid") and os.geteuid() != 0:
                os.chmod(photos, 0o500)
                try:
                    status, body, _ = _request(port, "GET", "/api/health")
                    self.assertEqual(status, 503)
                    self.assertFalse(body["checks"]["media"])
                finally:
                    os.chmod(photos, 0o755)
                self._wait_health(port, 200)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)

    # ------------------------------------------------------------------
    # Legacy approved roots
    # ------------------------------------------------------------------
    def test_11_development_testing_uat_demo_roots_still_resolve(self) -> None:
        roots = (
            DEFAULT_TEST_DIR.parent / "dev",
            DEFAULT_TEST_DIR,
            DEFAULT_UAT_DIR,
            DEFAULT_DEMO_DIR,
            DEFAULT_TESTING_DIR,
        )
        with patch.dict(
            os.environ,
            {
                "CIHUY_DATA_ROOT": "",
                "CIHUY_DEV_MODE": "false",
                "CIHUY_TEST_MODE": "false",
            },
        ):
            for root in roots:
                resolved = resolve_database_path(str(root / "p02-probe.sqlite"))
                self.assertEqual(resolved, root / "p02-probe.sqlite")

    def test_12_fresh_production_startup_uses_schema_v7(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="p02-fresh-", dir=str(DEFAULT_TEST_DIR)))
        self.addCleanup(shutil.rmtree, tmp, True)
        root = tmp / "volume"
        root.mkdir()
        db = root / "cihuy.sqlite"
        port = _free_port()
        env = os.environ.copy()
        env.update(
            {
                "CIHUY_DATA_ROOT": str(root),
                "CIHUY_DB_PATH": str(db),
                "CIHUY_STATIC_DIR": str(self.dist),
                "CIHUY_ALLOWED_ORIGINS": f"http://127.0.0.1:{port}",
                "CIHUY_DEV_MODE": "false",
                "CIHUY_TEST_MODE": "false",
                "PYTHONUNBUFFERED": "1",
            }
        )
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "backend.production",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--db",
                str(db),
                "--data-root",
                str(root),
                "--static-dir",
                str(self.dist),
            ],
            cwd=self.repo,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            self._wait_health(port, 200)
            status, body, _ = _request(port, "GET", "/api/health")
            self.assertEqual(status, 200)
            self.assertTrue(body["ok"])
            self.assertEqual(body["schema_version"], 7)
            self.assertTrue(all(body["checks"].values()))
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(int(conn.execute("PRAGMA user_version").fetchone()[0]), 7)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _download(self, path: str, auth: dict[str, str]):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            conn.request(
                "GET",
                path,
                headers={
                    "Origin": f"http://127.0.0.1:{self.port}",
                    "Cookie": auth["Cookie"],
                },
            )
            response = conn.getresponse()
            return response.status, response.read(), dict(response.getheaders())
        finally:
            conn.close()

    def _request_json(
        self,
        method: str,
        path: str,
        body: dict | None,
        auth: dict[str, str],
    ):
        return _request(self.port, method, path, body=body, auth=auth)

    @classmethod
    def _wait_health(cls, port: int, expected: int) -> None:
        deadline = time.time() + 12
        last = ""
        while time.time() < deadline:
            try:
                status, body, _ = _request(port, "GET", "/api/health")
                if status == expected:
                    return
                last = json.dumps(body)[:500]
            except OSError as exc:
                last = str(exc)
            time.sleep(0.1)
        raise AssertionError(f"health expected {expected}, last: {last}")


def conn_dump(path: Path):
    with closing(sqlite3.connect(path)) as conn:
        return list(conn.iterdump())


if __name__ == "__main__":
    unittest.main()