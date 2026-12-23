"""Uji HTTP pengelolaan kata sandi dengan basis data sementara dan port acak."""
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import secrets
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from . import auth, schema, server, test_shift
from .database import DEFAULT_TEST_DIR, connect_validated
from .test_shift import get_cookie, http_req, site

CHANGE = "password-change"
RESET = "password-reset"


def payload(current, new, **extra):
    return dict(current_password=current, new_password=new, confirm_password=new, **extra)


class PasswordTests(unittest.TestCase):
    def setUp(self):
        DEFAULT_TEST_DIR.mkdir(parents=True, exist_ok=True)
        folder = self.enterContext(tempfile.TemporaryDirectory(dir=DEFAULT_TEST_DIR))
        self.db = Path(folder) / "uji.sqlite"
        auth.reset_rate_limiter()
        self._httpd = self.enterContext(site(self.db))
        self.old = schema._fixture_password(self.db, "kasir")
        self.owner = schema._fixture_password(self.db, "owner")
        self.new = secrets.token_urlsafe(16)

    def login(self, user, password, expected=200):
        status, pre, header = http_req(self._httpd, "GET", "csrf-token")
        self.assertEqual(status, 200)
        status, _, header = http_req(
            self._httpd, "POST", "login", {"user": user, "password": password},
            cookie=(get_cookie(header, "csrf_preauth") or "").split(";")[0], token=pre["csrf_token"],
        )
        self.assertEqual(status, expected)
        if expected != 200:
            self.assertFalse(get_cookie(header, "session_token"))
            return {}
        cookie = (get_cookie(header, "session_token") or "").split(";")[0]
        status, data, _ = http_req(self._httpd, "GET", "csrf-token", cookie=cookie)
        self.assertEqual(status, 200)
        return dict(cookie=cookie, token=data["csrf_token"])

    def post(self, op, headers, data, expected):
        status, body, header = http_req(self._httpd, "POST", op, data, **headers)
        self.assertEqual(status, expected)
        self.assertIs(body["ok"], status == 200)
        self.assertFalse(set(body) - {"ok", "error", "code", "retryable"})
        if status == 200:
            self.assertEqual(set(body), {"ok"})
        secrets_sent = [headers.get("token"), headers.get("cookie", "").partition("=")[2]]
        secrets_sent.extend(data.get(key) for key in ("current_password", "new_password", "confirm_password"))
        for secret in secrets_sent:
            if isinstance(secret, str) and secret.strip():
                self.assertFalse(secret in str(body) + header)

    def session(self, headers, expected):
        self.assertEqual(http_req(self._httpd, "GET", "session", **headers)[0], expected)

    def account(self, user="kasir"):
        with closing(connect_validated(self.db)) as d:
            return tuple(d.execute("SELECT salt,hash FROM cashier WHERE user=?", (user,)).fetchone())

    def active(self, headers):
        status, data, _ = http_req(self._httpd, "POST", "state", {}, **headers)
        self.assertEqual(status, 200)
        self.assertEqual(data["shift_state"], "own")
        return data["active"]["id"]

    def open_shift(self, h):
        helper = test_shift.ShiftOpenTests()
        helper.db, helper._httpd = self.db, self._httpd
        self.assertEqual(helper.open_shift(
            {"Cookie": h["cookie"], "X-CSRF-Token": h["token"]}, physical=75,
        )[0], 200)
        return self.active(h)

    def test_change_preserves_shift(self):
        h = self.login("kasir", self.old)
        shift = self.open_shift(h)
        old_salt, old_hash = self.account()
        new = self.new[:12]
        self.post(CHANGE, h, payload(self.old, new), 200)
        salt, digest = self.account()
        self.assertTrue(salt != old_salt and digest != old_hash)
        self.assertTrue(digest == auth.password_hash(new, salt))
        self.session(h, 401)
        self.login("kasir", self.old, 401)
        self.assertEqual(self.active(self.login("kasir", new)), shift)

    def test_reset_revokes_only_target_sessions(self):
        owner = self.login("owner", self.owner)
        cashier = self.login("kasir", self.old)
        shift = self.open_shift(cashier)
        before = self.account("owner")
        with closing(connect_validated(self.db)) as d, d:
            d.execute("INSERT INTO session SELECT 'tambahan',user,expires FROM session WHERE user='kasir'")
        new = self.new.ljust(128, "é")
        self.post(RESET, owner, payload(self.owner, new, target_user="kasir"), 200)
        self.session(owner, 200)
        self.session(cashier, 401)
        self.assertTrue(before == self.account("owner"))
        with closing(connect_validated(self.db)) as d:
            self.assertIsNone(d.execute("SELECT 1 FROM session WHERE user='kasir'").fetchone())
        self.login("kasir", self.old, 401)
        self.assertEqual(self.active(self.login("kasir", new)), shift)

    def test_reset_scope_and_reverification(self):
        owner = self.login("owner", self.owner)
        cashier = self.login("kasir", self.old)
        before = self.account()
        with closing(connect_validated(self.db)) as d, d:
            d.execute("INSERT INTO cashier(user,salt,hash,role,is_active) "
                      "SELECT 'lain',salt,hash,role,1 FROM cashier WHERE user='owner'")
        self.post(RESET, cashier, payload(self.old, self.new, target_user="kasir"), 403)
        for target in ("owner", "lain"):
            self.post(RESET, owner, payload(self.owner, self.new, target_user=target), 403)
        for current, new, target in ((self.old, self.new, "kasir"), (self.owner, self.old, "kasir"),
                                     (self.owner, self.new, "tidakada"), (self.owner, self.new, " ")):
            self.post(RESET, owner, payload(current, new, target_user=target), 400)
        self.post(RESET, owner, payload(self.owner, self.new), 400)
        self.assertTrue(before == self.account())
        self.session(cashier, 200)

    def test_validation_and_identity(self):
        h = self.login("owner", self.owner)
        before = self.account("owner")
        valid = payload(self.owner, self.new)
        for new in ("", " " * 12, self.new[:11], self.new * 6, self.owner, [], None, 123, "\ud800" * 12):
            self.post(CHANGE, h, payload(self.owner, new), 400)
        for extra in (dict(current_password=self.old), dict(confirm_password=self.old),
                      dict(user="kasir"), dict(role="owner"), dict(target_user="kasir")):
            self.post(CHANGE, h, valid | extra, 400)
        for key in valid:
            self.post(CHANGE, h, {k: v for k, v in valid.items() if k != key}, 400)
        self.assertTrue(before == self.account("owner"))
        self.post(CHANGE, h, valid, 200)
        self.session(h, 401)
        self.login("owner", self.new)

    def test_origin_session_csrf(self):
        owner = self.login("owner", self.owner)
        cashier = self.login("kasir", self.old)
        for op in (CHANGE, RESET):
            data = payload(self.owner, self.new)
            if op == RESET:
                data["target_user"] = "kasir"
            self.post(op, {}, data, 401)
            self.post(op, dict(cookie=owner["cookie"]), data, 403)
            self.post(op, dict(cookie=owner["cookie"], token=cashier["token"]), data, 403)
            self.post(op, dict(owner, origin="https://invalid.example"), data, 403)
        self.session(owner, 200)
        self.session(cashier, 200)

    def test_rollback_when_revocation_fails(self):
        h = self.login("kasir", self.old)
        before = self.account()
        with closing(connect_validated(self.db)) as d, d:
            d.execute("CREATE TRIGGER gagal BEFORE DELETE ON session BEGIN SELECT RAISE(ABORT,'uji'); END")
        self.post(CHANGE, h, payload(self.old, self.new), 503)
        self.assertTrue(before == self.account())
        self.session(h, 200)

    def test_rate_shared_per_actor_across_sessions_and_targets(self):
        h = self.login("owner", self.owner)
        cashier = self.login("kasir", self.old)
        for i in range(5):
            if i == 2:
                h = self.login("owner", self.owner)
            if i % 2:
                self.post(RESET, h, payload(self.old, self.new, target_user="kasir"), 400)
            else:
                self.post(CHANGE, h, payload(self.old, self.new), 400)
        self.post(RESET, h, payload(self.owner, self.new, target_user="kasir"), 429)
        self.post(CHANGE, h, payload(self.owner, self.new), 429)
        self.post(CHANGE, cashier, payload(self.old, self.new), 200)

    def test_rate_limit_concurrent_wrong_passwords(self):
        h = self.login("owner", self.owner)
        barrier = threading.Barrier(6)

        def attempt():
            barrier.wait()
            status, _body, _header = http_req(
                self._httpd, "POST", CHANGE, payload(self.old, self.new),
                cookie=h["cookie"], token=h["token"],
            )
            return status

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda _: attempt(), range(6)))
        self.assertEqual(results.count(400), 5, results)
        self.assertEqual(results.count(429), 1, results)
        self.post(CHANGE, h, payload(self.owner, self.new), 429)

    def test_session_revoked_after_csrf(self):
        h = self.login("kasir", self.old)
        original = server._parse_json
        before = self.account()

        def revoke(handler):
            data = original(handler)
            with closing(connect_validated(self.db)) as d, d:
                d.execute("DELETE FROM session")
            return data

        with patch.object(server, "_parse_json", revoke):
            self.post(CHANGE, h, payload(self.old, self.new), 401)
        self.assertTrue(before == self.account())

    def test_login_racing_reset_cannot_issue_stale_session(self):
        owner = self.login("owner", self.owner)
        original = auth.password_hash
        rotated = []

        def interleave(password, salt):
            digest = original(password, salt)
            if password == self.old and not rotated:
                rotated.append(True)
                self.post(RESET, owner, payload(self.owner, self.new, target_user="kasir"), 200)
            return digest

        with patch.object(auth, "password_hash", interleave):
            self.login("kasir", self.old, 401)
        self.assertTrue(rotated)
        with closing(connect_validated(self.db)) as d:
            self.assertIsNone(d.execute("SELECT 1 FROM session WHERE user='kasir'").fetchone())
        self.login("kasir", self.new)

    def test_owner_demoted_after_csrf(self):
        h = self.login("owner", self.owner)
        original = server._parse_json
        before = self.account()

        def demote(handler):
            data = original(handler)
            with closing(connect_validated(self.db)) as d, d:
                d.execute("UPDATE cashier SET role='kasir' WHERE user='owner'")
            return data

        with patch.object(server, "_parse_json", demote):
            self.post(RESET, h, payload(self.owner, self.new, target_user="kasir"), 403)
        self.assertTrue(before == self.account())
