"""Kontrak klasifikasi CSRF/session-guard R05 pada HTTP backend sintetis.

Server selalu port 0 dengan database TemporaryDirectory di .local/test.
Nilai cookie/token/guard tidak pernah dicetak; assertion memakai bentuk
perbandingan agar kegagalan tidak membocorkan fixture ke output tes.
"""

from contextlib import closing, contextmanager
import http.client
import importlib
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from . import schema as backend_schema
from . import csrf as csrf_store
from . import server as web
from .database import DEFAULT_TEST_DIR, connect_validated
from .auth import reset_rate_limiter

ORIGIN = "http://localhost:54173"
WRONG = "synthetic-wrong-value"


@contextmanager
def _site(db):
    try:
        with patch.dict(os.environ):
            os.environ["CIHUY_DEV_MODE"] = "true"
            os.environ["CIHUY_TEST_MODE"] = "true"
            os.environ["CIHUY_ALLOWED_ORIGINS"] = ORIGIN
            importlib.reload(web)
            with web.server(0, db) as httpd:
                thread = threading.Thread(
                    target=httpd.serve_forever, kwargs={"poll_interval": 0.02}
                )
                thread.start()
                try:
                    yield httpd
                finally:
                    httpd.shutdown()
                    thread.join()
    finally:
        # Reload only after patch.dict memulihkan environment proses.
        importlib.reload(web)


def _request(httpd, method, op, body=None, *, cookie=None, token=None,
             origin=ORIGIN, extra_headers=None):
    headers = {"Content-Type": "application/json"}
    if origin is not None:
        headers["Origin"] = origin
    if cookie:
        headers["Cookie"] = cookie
    if token:
        headers["X-CSRF-Token"] = token
    if extra_headers:
        headers.update(extra_headers)
    data = None if body is None else json.dumps(body).encode()
    with closing(http.client.HTTPConnection(*httpd.server_address, timeout=5)) as conn:
        conn.request(method, "/api/" + op, data, headers)
        res = conn.getresponse()
        raw = res.read()
        parsed = json.loads(raw) if raw else {}
        return res.status, parsed, res.headers.get_all("Set-Cookie") or []


def _cookie_pair(set_cookies, name):
    for header in set_cookies:
        if header.startswith(name + "="):
            return header.split(";", 1)[0]
    raise AssertionError(f"cookie {name} tidak diterbitkan server")


class CsrfClassificationTests(unittest.TestCase):
    def setUp(self):
        DEFAULT_TEST_DIR.mkdir(parents=True, exist_ok=True)
        directory = tempfile.TemporaryDirectory(prefix="r05-csrf-", dir=DEFAULT_TEST_DIR)
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "csrf.sqlite"
        reset_rate_limiter()

    def _login_cookie(self, httpd, user):
        status, body, cookies = _request(httpd, "GET", "csrf-token")
        self.assertEqual(status, 200)
        self.assertTrue(body.get("preauth"))
        preauth_cookie = _cookie_pair(cookies, "csrf_preauth")
        password = backend_schema._fixture_password(self.db, user)
        status, body, cookies = _request(
            httpd, "POST", "login", {"user": user, "password": password},
            cookie=preauth_cookie, token=body["csrf_token"],
        )
        self.assertEqual(status, 200)
        self.assertEqual(body.get("role"), "owner" if user == "owner" else "kasir")
        return _cookie_pair(cookies, "session_token")

    def _binding(self, httpd, cookie):
        status, body, _ = _request(httpd, "GET", "csrf-token", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertTrue(body.get("csrf_token"))
        self.assertTrue(body.get("session_guard"))
        return body["csrf_token"], body["session_guard"]

    def _duty_count(self):
        with closing(connect_validated(self.db)) as conn:
            return conn.execute("SELECT count(*) FROM duty").fetchone()[0]

    def test_stale_session_csrf_is_explicit_and_pre_mutation(self):
        with _site(self.db) as httpd:
            cookie = self._login_cookie(httpd, "owner")
            token, guard = self._binding(httpd, cookie)
            status, body, _ = _request(
                httpd, "POST", "open",
                {"slot": "Pagi", "incoming": 0, "physical": 0, "float_cash": 0},
                cookie=cookie, token=WRONG,
                extra_headers={"X-Session-Guard": guard},
            )
            self.assertEqual(status, 403)
            self.assertEqual(body.get("code"), "csrf_failed")
            self.assertTrue(body.get("retryable"))
            self.assertEqual(self._duty_count(), 0)
            self.assertTrue(token)

    def test_rbac_forbidden_is_distinct_from_csrf_failed(self):
        with _site(self.db) as httpd:
            kasir_cookie = self._login_cookie(httpd, "kasir")
            kasir_token, _ = self._binding(httpd, kasir_cookie)
            status, body, _ = _request(
                httpd, "POST", "report", {}, cookie=kasir_cookie, token=kasir_token
            )
            self.assertEqual(status, 403)
            self.assertEqual(body.get("code"), "forbidden")
            self.assertFalse(body.get("retryable"))

            owner_cookie = self._login_cookie(httpd, "owner")
            status, body, _ = _request(
                httpd, "POST", "report", {}, cookie=owner_cookie, token=WRONG
            )
            self.assertEqual(status, 403)
            self.assertEqual(body.get("code"), "csrf_failed")
            self.assertTrue(body.get("retryable"))

    def test_invalid_origin_is_explicit_and_not_csrf(self):
        with _site(self.db) as httpd:
            cookie = self._login_cookie(httpd, "kasir")
            status, body, _ = _request(
                httpd, "POST", "state", {}, cookie=cookie, token=WRONG,
                origin="http://127.0.0.1:9",
            )
            self.assertEqual(status, 403)
            self.assertEqual(body.get("code"), "invalid_origin")
            self.assertFalse(body.get("retryable"))

    def test_session_guard_stable_same_session_and_rotates_same_user(self):
        with _site(self.db) as httpd:
            first_cookie = self._login_cookie(httpd, "owner")
            first_token, first_guard = self._binding(httpd, first_cookie)
            _, second_guard = self._binding(httpd, first_cookie)
            self.assertTrue(first_guard == second_guard)
            self.assertTrue(bool(first_token))

            status, session_body, _ = _request(httpd, "GET", "session", cookie=first_cookie)
            self.assertEqual(status, 200)
            self.assertTrue(session_body.get("session_guard") == first_guard)
            self.assertTrue(bool(session_body.get("csrf_token")))

            second_cookie = self._login_cookie(httpd, "owner")
            second_token, rotated_guard = self._binding(httpd, second_cookie)
            self.assertTrue(rotated_guard != first_guard)

            # Cookie browser sudah sesi baru, tetapi klien tab lama membawa
            # guard sesi lama: server menolak sebagai session_changed.
            status, body, _ = _request(
                httpd, "POST", "state", {}, cookie=second_cookie, token=second_token,
                extra_headers={"X-Session-Guard": first_guard},
            )
            self.assertEqual(status, 403)
            self.assertEqual(body.get("code"), "session_changed")
            self.assertFalse(body.get("retryable"))

            # Refresh dengan expected guard lama juga ditolak, tanpa token baru.
            status, body, _ = _request(
                httpd, "GET", "csrf-token", cookie=second_cookie,
                extra_headers={"X-Session-Guard": first_guard},
            )
            self.assertEqual(status, 403)
            self.assertEqual(body.get("code"), "session_changed")
            self.assertTrue("csrf_token" not in body)

    def test_wrong_session_guard_blocks_mutation_before_write(self):
        with _site(self.db) as httpd:
            cookie = self._login_cookie(httpd, "kasir")
            token, _ = self._binding(httpd, cookie)
            payload = {"slot": "Pagi", "incoming": 0, "physical": 0, "float_cash": 0}
            status, body, _ = _request(
                httpd, "POST", "open", payload, cookie=cookie, token=token,
                extra_headers={"X-Session-Guard": WRONG},
            )
            self.assertEqual(status, 403)
            self.assertEqual(body.get("code"), "session_changed")
            self.assertEqual(self._duty_count(), 0)

    def test_logout_stale_csrf_is_explicit_and_does_not_revoke(self):
        with _site(self.db) as httpd:
            cookie = self._login_cookie(httpd, "kasir")
            token, guard = self._binding(httpd, cookie)
            status, body, _ = _request(
                httpd, "POST", "logout", {}, cookie=cookie, token=WRONG,
                extra_headers={"X-Session-Guard": guard},
            )
            self.assertEqual(status, 403)
            self.assertEqual(body.get("code"), "csrf_failed")
            status, _, _ = _request(httpd, "GET", "session", cookie=cookie)
            self.assertEqual(status, 200)

            status, body, _ = _request(
                httpd, "POST", "logout", {}, cookie=cookie, token=token,
                extra_headers={"X-Session-Guard": guard},
            )
            self.assertEqual(status, 200)
            status, _, _ = _request(httpd, "GET", "session", cookie=cookie)
            self.assertEqual(status, 401)

    def test_login_csrf_failure_is_explicit(self):
        with _site(self.db) as httpd:
            status, body, cookies = _request(httpd, "GET", "csrf-token")
            self.assertEqual(status, 200)
            preauth_cookie = _cookie_pair(cookies, "csrf_preauth")
            status, body, _ = _request(
                httpd, "POST", "login",
                {"user": "owner", "password": "bukan-password"},
                cookie=preauth_cookie, token=WRONG,
            )
            self.assertEqual(status, 403)
            self.assertEqual(body.get("code"), "csrf_failed")

    def test_csrf_store_guard_unit_contract(self):
        session_token = "synthetic-session-token-for-unit-test"
        guard = csrf_store.session_guard_for(session_token)
        self.assertTrue(bool(guard))
        self.assertTrue(csrf_store.session_guard_for(session_token) == guard)
        self.assertTrue(csrf_store.validate_session_guard(session_token, guard))
        self.assertFalse(csrf_store.validate_session_guard(session_token, WRONG))
        self.assertFalse(csrf_store.validate_session_guard(session_token, None))
        csrf_store.clear_csrf_for_session(session_token)
        self.assertTrue(csrf_store.session_guard_for(session_token) != guard)


if __name__ == "__main__":
    unittest.main()
