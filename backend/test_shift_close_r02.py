"""Uji R02: alasan selisih kas tutup shift tersimpan dan hanya terlihat berotorisasi.

DB sintetis berada di .local/test/fixtures. Server memakai port 0. Kontrak saat ini:
POST /api/close wajib preview_expected dan preview_stock (400 jika tidak ada), dan
reason yang sama adalah alasan untuk selisih stok dan/kas pada penutupan tersebut.
Prestasi: 85=85, 50.000+48.000-5.000=93.000, deposit 90.000 -> cash_diff -3.000.
"""

from contextlib import closing, contextmanager
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from . import schema as backend_schema
from . import server as web
from .database import DEFAULT_TEST_DIR, connect_validated
from .schema import ASSETS_DIR, initialize_database, upgrade

ORIGIN = "http://localhost:54173"
ALASAN = "Selisih kas uji R02"
ALASAN_SINTETIS_LAIN = "Diskon harga uji"


@contextmanager
def mode(dev, test):
    """Tetapkan mode fixture dan origin hanya untuk blok tes."""
    with patch.dict(os.environ):
        for key, value in (
            ("CIHUY_DEV_MODE", dev),
            ("CIHUY_TEST_MODE", test),
        ):
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        os.environ["CIHUY_ALLOWED_ORIGINS"] = ORIGIN
        yield


@contextmanager
def _fixtures_ok():
    """Aktifkan akun fixture sintetis dan pakai aset SQL repo web saja."""
    with patch.dict(
        os.environ, {"CIHUY_DEV_MODE": "true", "CIHUY_TEST_MODE": "true"}
    ), patch.object(backend_schema, "_copy_schema_assets"):
        yield


@contextmanager
def site(db, dev="true", test="true"):
    """Jalankan server khusus pada port 0; jangan sentuh server yang berjalan."""
    try:
        with mode(dev, test):
            import importlib

            importlib.reload(web)
            httpd = web.server(0, db)
            thread = threading.Thread(
                target=httpd.serve_forever, kwargs={"poll_interval": 0.02}
            )
            thread.start()
            try:
                yield httpd
            finally:
                httpd.shutdown()
                thread.join()
                httpd.server_close()
    finally:
        import importlib

        importlib.reload(web)


def http_req(
    httpd, method, op, body=None, *, cookie=None, token=None, origin=ORIGIN
):
    """Kirim satu request HTTP nyata ke server khusus."""
    headers = {"Origin": origin, "Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    if token:
        headers["X-CSRF-Token"] = token
    data = None if body is None else json.dumps(body).encode()
    with closing(http.client.HTTPConnection(*httpd.server_address, timeout=10)) as conn:
        conn.request(method, "/api/" + op, data, headers)
        res = conn.getresponse()
        raw = res.read()
        return (
            res.status,
            json.loads(raw) if raw else {},
            res.headers.get_all("Set-Cookie") or [],
        )


def _cookie(headers, name):
    """Ambil nilai cookie tanpa menyimpan rahasia."""
    for header in headers:
        if header.startswith(name + "="):
            return header.split(";", 1)[0]
    raise AssertionError(f"Cookie {name} tidak ditemukan")


def _scalar(db, sql, args=()):
    with closing(connect_validated(db)) as d:
        return d.execute(sql, args).fetchone()[0]


def _preview(httpd, auth, duty_id, expenses):
    status, body, _ = http_req(
        httpd,
        "POST",
        "preview-close",
        {"shift": duty_id, "expenses": expenses},
        cookie=auth["Cookie"],
        token=auth["X-CSRF-Token"],
    )
    assert status == 200, (status, body)
    return body


def _get_cash_reason(db, duty_id):
    with closing(connect_validated(db)) as d:
        return d.execute(
            "SELECT cash_diff_reason FROM duty WHERE id=?", (duty_id,)
        ).fetchone()[0]


def _close_body(duty_id, preview, expenses, deposit, physical=None, idempotency_key=""):
    if physical is None:
        physical = preview["stock"]
    return {
        "shift": duty_id,
        "physical": physical,
        "expenses": expenses,
        "deposit": deposit,
        "idempotency_key": idempotency_key,
        "preview_expected": preview["expected"],
        "preview_stock": preview["stock"],
    }


class ShiftCloseR02Tests(unittest.TestCase):
    def setUp(self):
        self.fixtures = DEFAULT_TEST_DIR / "fixtures"
        self.fixtures.mkdir(parents=True, exist_ok=True)
        self._tmpdir = tempfile.TemporaryDirectory(
            prefix="r02-", dir=self.fixtures
        )
        self.addCleanup(self._tmpdir.cleanup)
        self.db = Path(self._tmpdir.name) / "r02.sqlite"
        with _fixtures_ok():
            initialize_database(self.db)
        self.httpd = None

    def login(self, httpd, user="kasir"):
        status, pre_body, pre_headers = http_req(httpd, "GET", "csrf-token")
        self.assertEqual(status, 200, pre_body)
        pre_cookie = _cookie(pre_headers, "csrf_preauth")
        status, _, session_headers = http_req(
            httpd,
            "POST",
            "login",
            {
                "user": user,
                "password": backend_schema._fixture_password(self.db, user),
            },
            cookie=pre_cookie,
            token=pre_body["csrf_token"],
        )
        self.assertEqual(status, 200)
        session_cookie = _cookie(session_headers, "session_token")
        status, body, _ = http_req(
            httpd, "GET", "csrf-token", cookie=session_cookie
        )
        self.assertEqual(status, 200, body)
        return {"Cookie": session_cookie, "X-CSRF-Token": body["csrf_token"]}

    def call(self, httpd, auth, op, body):
        return http_req(
            httpd,
            "POST",
            op,
            body,
            cookie=auth["Cookie"],
            token=auth["X-CSRF-Token"],
        )

    def open_shift(self, httpd, auth, float_cash=0):
        status, body, _ = self.call(
            httpd,
            auth,
            "open",
            {
                "slot": "Pagi",
                "incoming": 10,
                "physical": 85,
                "inventory_counts": [{"catalog_id": 5, "physical_quantity": 85}],
                "float_cash": float_cash,
            },
        )
        self.assertEqual(status, 200, body)
        return _scalar(self.db, "SELECT max(id) FROM duty")

    def stock(self):
        return _scalar(self.db, "SELECT remaining FROM stock")

    def add_sale(self, duty_id, user, cash, qr, key, payment_method):
        with closing(connect_validated(self.db)) as d, d:
            d.execute(
                "INSERT INTO sale(id,menu,qty,method,received,duty_id,seller,"
                "payment_method,cash_amount,qr_amount) "
                "VALUES(?,?,1,'Tunai',?,?,?,?,?,?)",
                (key, 0, cash + qr, duty_id, user, payment_method, cash, qr),
            )

    def test_close_claims_85_50000_48000_93000_90000_min3000(self):
        """Pernyataan contoh R02/R06: 85=85, expected 93.000, cash_diff -3.000."""
        with site(self.db) as httpd:
            kasir = self.login(httpd, "kasir")
            duty_id = self.open_shift(httpd, kasir, float_cash=50000)
            self.add_sale(duty_id, "kasir", 48000, 0, "R02-S1", "Tunai")
            self.add_sale(duty_id, "kasir", 0, 40000, "R02-S2", "QRIS")
            self.assertEqual(self.stock(), 85)

            preview = _preview(httpd, kasir, duty_id, 5000)
            self.assertEqual(preview["expected"], 93000)  # 50000+48000-5000
            self.assertEqual(preview["stock"], 85)

            body = _close_body(
                duty_id,
                preview,
                expenses=5000,
                deposit=90000,
                physical=85,
                idempotency_key="r02-cash-93000",
            )
            body["reason"] = "  " + ALASAN + "  "
            status, closed, _ = self.call(httpd, kasir, "close", body)
            self.assertEqual(status, 200, closed)
            self.assertEqual(closed["expected"], 93000)
            self.assertEqual(closed["cash_diff"], -3000)  # 90000-93000
            self.assertEqual(closed["phys_diff"], 0)  # 85-85
            self.assertEqual(_get_cash_reason(self.db, duty_id), ALASAN)

            # Durability: buka ulang koneksi dan pastikan alasan tetap tersimpan.
            with closing(connect_validated(self.db)) as d:
                row = d.execute(
                    "SELECT cash_diff_reason,sys_close,phys_close,expenses,"
                    "deposit,float_cash FROM duty WHERE id=?",
                    (duty_id,),
                ).fetchone()
            self.assertEqual(row[0], ALASAN)
            self.assertEqual(
                (row[1], row[2], row[3], row[4], row[5]),
                (85, 85, 5000, 90000, 50000),
            )

    def test_audit_history_authorized_visibility(self):
        """Own/owner melihat alasan; kasir lain tidak melihat duty kasir."""
        with site(self.db) as httpd:
            kasir = self.login(httpd, "kasir")
            owner = self.login(httpd, "owner")
            duty_id = self.open_shift(httpd, kasir, float_cash=50000)
            self.add_sale(duty_id, "kasir", 48000, 0, "R02-H1", "Tunai")
            preview = _preview(httpd, kasir, duty_id, 5000)
            body = _close_body(
                duty_id,
                preview,
                expenses=5000,
                deposit=90000,
                physical=85,
                idempotency_key="r02-history-93000",
            )
            body["reason"] = ALASAN
            status, closed, _ = self.call(httpd, kasir, "close", body)
            self.assertEqual(status, 200, closed)
            self.assertEqual(closed["cash_diff"], -3000)

            # Duty tertutup milik owner dengan alasan berbeda: milik "other"
            # bagi kasir, tetapi wajib terlihat oleh owner.
            with closing(connect_validated(self.db)) as d, d:
                owner_duty_id = d.execute(
                    "INSERT INTO duty(user,slot,sys_open,phys_open,float_cash,"
                    "closed,sys_close,phys_close,expenses,deposit,cash_diff_reason) "
                    "VALUES('owner','Sore',85,85,10000,'2026-01-01 00:00:00',"
                    "85,85,0,9000,?)",
                    (ALASAN_SINTETIS_LAIN,),
                ).lastrowid

            # Pengguna sendiri dan owner melihat alasan kasir.
            for auth_user in ("kasir", "owner"):
                auth = kasir if auth_user == "kasir" else owner
                status, state, _ = self.call(httpd, auth, "state", {})
                self.assertEqual(status, 200, state)
                history = [
                    h
                    for h in state["history"]
                    if h["id"] == duty_id
                ]
                self.assertEqual(len(history), 1, (auth_user, state))
                self.assertEqual(history[0]["cash_diff_reason"], ALASAN)

            # Kasir tidak melihat duty/alasan milik owner; owner melihat keduanya.
            status, state_kasir, _ = self.call(httpd, kasir, "state", {})
            self.assertEqual(status, 200, state_kasir)
            self.assertNotIn(
                owner_duty_id, [h["id"] for h in state_kasir["history"]]
            )
            self.assertNotIn(ALASAN_SINTETIS_LAIN, json.dumps(state_kasir))
            status, state_owner, _ = self.call(httpd, owner, "state", {})
            self.assertEqual(status, 200, state_owner)
            owner_history = [
                h for h in state_owner["history"] if h["id"] == owner_duty_id
            ]
            self.assertEqual(len(owner_history), 1, state_owner)
            self.assertEqual(
                owner_history[0]["cash_diff_reason"], ALASAN_SINTETIS_LAIN
            )

    def test_close_requires_preview_snapshot_values(self):
        """Wajib preview_expected+preview_stock; tanpa keduanya -> 400."""
        with site(self.db) as httpd:
            kasir = self.login(httpd, "kasir")
            duty_id = self.open_shift(httpd, kasir, float_cash=50000)
            self.add_sale(duty_id, "kasir", 48000, 0, "R02-P1", "Tunai")
            preview = _preview(httpd, kasir, duty_id, 5000)
            base = {
                "shift": duty_id,
                "physical": 85,
                "expenses": 5000,
                "deposit": 93000,
            }
            for label, fields in (
                ("tanpa keduanya", {}),
                ("tanpa preview_stock", {"preview_expected": 93000}),
                ("tanpa preview_expected", {"preview_stock": 85}),
            ):
                payload = {
                    **base,
                    **fields,
                    "idempotency_key": "r02-no-preview-" + label,
                }
                with self.subTest(label=label):
                    status, body, _ = self.call(httpd, kasir, "close", payload)
                    self.assertEqual(status, 400, body)
                    self.assertIsNone(
                        _scalar(
                            self.db,
                            "SELECT closed FROM duty WHERE id=?",
                            (duty_id,),
                        )
                    )
                    self.assertIsNone(_get_cash_reason(self.db, duty_id))

            body = _close_body(
                duty_id,
                preview,
                expenses=5000,
                deposit=93000,
                idempotency_key="r02-preview-ok",
            )
            status, closed, _ = self.call(httpd, kasir, "close", body)
            self.assertEqual(status, 200, closed)


class SchemaR06CashReasonTests(unittest.TestCase):
    """Bagian migrasi R06 untuk kolom alasan kas pada duty."""

    def setUp(self):
        self.fixtures = DEFAULT_TEST_DIR / "fixtures"
        self.fixtures.mkdir(parents=True, exist_ok=True)
        self._tmpdir = tempfile.TemporaryDirectory(
            prefix="r06-", dir=self.fixtures
        )
        self.addCleanup(self._tmpdir.cleanup)
        self.db = Path(self._tmpdir.name) / "r06.sqlite"

    def _connect(self):
        return connect_validated(self.db)

    def _columns(self, table="duty"):
        with closing(self._connect()) as d:
            return {
                r["name"] for r in d.execute(f"PRAGMA table_info({table})")
            }

    def _version(self):
        with closing(self._connect()) as d:
            return d.execute("PRAGMA user_version").fetchone()[0]

    def _seed_legacy_v5_row(self):
        """Buat DB v5 lama: tanpa kolom R02, marker F3, dan delivery_guard."""
        with _fixtures_ok():
            initialize_database(self.db)
        with closing(self._connect()) as d, d:
            d.execute("DROP TABLE IF EXISTS duty_f3_r02_marker")
            d.execute("DROP VIEW IF EXISTS summary")
            try:
                d.execute("ALTER TABLE duty DROP COLUMN cash_diff_reason")
            except Exception:
                pass  # RED: kolom belum ada pada skema lama.
            d.execute(
                "CREATE VIEW summary AS SELECT v.*,float_cash+cash_sales-coalesce(expenses,0) expected "
                "FROM (SELECT d.*,coalesce(sum(s.cash_amount),0) cash_sales,coalesce(sum(s.qr_amount),0) qr_sales "
                "FROM duty d LEFT JOIN sale s ON s.duty_id=d.id AND s.status='aktif' GROUP BY d.id) v"
            )
            d.execute("DROP TRIGGER IF EXISTS delivery_guard")
            d.execute(
                "INSERT INTO duty(id,user,slot,sys_open,phys_open,float_cash,"
                "closed,sys_close,phys_close,expenses,deposit) "
                "VALUES(991,'kasir','Pagi',85,85,50000,'2026-01-01 00:00:00',"
                "85,85,5000,90000)"
            )
            d.execute(
                "INSERT INTO duty(id,user,slot,sys_open,phys_open,float_cash) "
                "VALUES(992,'owner','Sore',85,85,10000)"
            )
            d.execute("PRAGMA user_version=5")

    def _legacy_row(self):
        with closing(self._connect()) as d:
            return d.execute(
                "SELECT id,user,slot,sys_open,phys_open,float_cash,closed,"
                "sys_close,phys_close,expenses,deposit "
                "FROM duty WHERE id=991"
            ).fetchone()

    def _cash_reason(self, duty_id=991):
        with closing(self._connect()) as d:
            return d.execute(
                "SELECT cash_diff_reason FROM duty WHERE id=?", (duty_id,)
            ).fetchone()[0]

    def test_fresh_and_repeated_upgrade_preserve_historical_null(self):
        with _fixtures_ok():
            initialize_database(self.db)
        self.assertEqual(self._version(), 5)
        self.assertIn("cash_diff_reason", self._columns())
        duty_cols = self._columns()
        self.assertIn("cash_diff_reason", duty_cols)

        with closing(self._connect()) as d, d:
            cur = d.execute(
                "INSERT INTO duty(user,slot,sys_open,phys_open,float_cash,"
                "closed,sys_close,phys_close,expenses,deposit) "
                "VALUES('kasir','Pagi',85,85,50000,'2026-01-01 00:00:00',"
                "85,85,5000,90000)"
            )
            duty_id = cur.lastrowid
            d.execute(
                "INSERT INTO duty(user,slot,sys_open,phys_open,float_cash,"
                "cash_diff_reason) VALUES('owner','Sore',85,85,10000,?)",
                ("Alasan sintetis",),
            )

        with closing(self._connect()) as d:
            upgrade(d, ASSETS_DIR)
        with closing(self._connect()) as d:
            upgrade(d, ASSETS_DIR)
        with closing(self._connect()) as d:
            self.assertEqual(
                d.execute(
                    "SELECT cash_diff_reason FROM duty WHERE id=?",
                    (duty_id,),
                ).fetchone()[0],
                None,
            )
            rows = d.execute(
                "SELECT cash_diff_reason FROM duty WHERE cash_diff_reason IS NOT NULL"
            ).fetchall()
            self.assertEqual([r[0] for r in rows], ["Alasan sintetis"])
        self.assertEqual(self._version(), 5)

    def test_v5_without_column_upgrades_and_preserves_data(self):
        self._seed_legacy_v5_row()
        self.assertEqual(self._version(), 5)
        self.assertNotIn("cash_diff_reason", self._columns())
        before = self._legacy_row()

        with closing(self._connect()) as d:
            upgrade(d, ASSETS_DIR)

        self.assertEqual(self._version(), 5)
        self.assertIn("cash_diff_reason", self._columns())
        after = self._legacy_row()
        self.assertEqual(tuple(before), tuple(after))
        self.assertIsNone(self._cash_reason())

        with closing(self._connect()) as d:
            upgrade(d, ASSETS_DIR)
        self.assertEqual(self._version(), 5)
        after2 = self._legacy_row()
        self.assertEqual(tuple(after), tuple(after2))
        self.assertIsNone(self._cash_reason())

    def test_upgrade_recreates_missing_trigger_and_rolls_back_atomically(self):
        original_apply = backend_schema._apply_f3_r02
        self._seed_legacy_v5_row()
        before_version = self._version()
        self.assertEqual(before_version, 5)
        self.assertNotIn("cash_diff_reason", self._columns())

        def boom(d):
            d.execute("CREATE TABLE r06_rollback_sentinel(id INTEGER)")
            d.execute("ALTER TABLE duty ADD COLUMN cash_diff_reason TEXT")
            raise RuntimeError("suntikan kegagalan R06")

        backend_schema._apply_f3_r02 = boom
        try:
            with closing(self._connect()) as d:
                with self.assertRaises(RuntimeError):
                    upgrade(d, ASSETS_DIR)
        finally:
            backend_schema._apply_f3_r02 = original_apply

        self.assertEqual(self._version(), before_version)
        self.assertNotIn("cash_diff_reason", self._columns())
        with closing(self._connect()) as d:
            tables = {
                r[0]
                for r in d.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            triggers = {
                r[0]
                for r in d.execute(
                    "SELECT name FROM sqlite_master WHERE type='trigger'"
                )
            }
        self.assertNotIn("r06_rollback_sentinel", tables)
        self.assertNotIn("delivery_guard", triggers, "rollback harus atomik")

        with closing(self._connect()) as d:
            upgrade(d, ASSETS_DIR)
        self.assertIn("cash_diff_reason", self._columns())
        with closing(self._connect()) as d:
            triggers = {
                r[0]
                for r in d.execute(
                    "SELECT name FROM sqlite_master WHERE type='trigger'"
                )
            }
            self.assertIn("delivery_guard", triggers)

    def test_latest_version_is_v5_with_room_for_f4_v6(self):
        with _fixtures_ok():
            initialize_database(self.db)
        # Revisi F3 (R02) memakai marker di dalam v5; v6 dicadangkan untuk F4.
        self.assertEqual(self._version(), 5)


if __name__ == "__main__":
    unittest.main()
