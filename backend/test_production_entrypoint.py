"""Production entrypoint smoke tests.

These tests use a disposable database under .local/test/ and the built frontend
dist. They never touch the operational, UAT, or testing databases.
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from backend import schema
from backend.database import DEFAULT_TEST_DIR
from backend.production import _resolve_port


class ProductionEntrypointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repo = Path(__file__).resolve().parents[1]
        cls.dist = cls.repo / "frontend" / "dist"
        if not (cls.dist / "index.html").is_file():
            raise unittest.SkipTest("frontend/dist is missing; run npm run build first")

        cls.tmp = Path(
            tempfile.mkdtemp(prefix="p01-", dir=str(DEFAULT_TEST_DIR))
        )
        cls.db = cls.tmp / "test.sqlite"
        cls.log = cls.tmp / "server.log"
        cls.log_handle = cls.log.open("ab")

        old_dev = os.environ.get("CIHUY_DEV_MODE")
        old_test = os.environ.get("CIHUY_TEST_MODE")
        os.environ["CIHUY_DEV_MODE"] = "true"
        os.environ["CIHUY_TEST_MODE"] = "false"
        try:
            schema.initialize_database(cls.db, schema_version=7)
        finally:
            if old_dev is None:
                os.environ.pop("CIHUY_DEV_MODE", None)
            else:
                os.environ["CIHUY_DEV_MODE"] = old_dev
            if old_test is None:
                os.environ.pop("CIHUY_TEST_MODE", None)
            else:
                os.environ["CIHUY_TEST_MODE"] = old_test

        cls.port = cls._free_port()
        cls.env = os.environ.copy()
        cls.env.update(
            {
                "CIHUY_DEV_MODE": "false",
                "CIHUY_TEST_MODE": "false",
                "CIHUY_DB_PATH": str(cls.db),
                "CIHUY_STATIC_DIR": str(cls.dist),
                "CIHUY_ALLOWED_ORIGINS": f"http://127.0.0.1:{cls.port}",
                "PYTHONUNBUFFERED": "1",
            }
        )
        cls.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "backend.production",
                "--host",
                "127.0.0.1",
                "--port",
                str(cls.port),
            ],
            cwd=cls.repo,
            env=cls.env,
            stdout=cls.log_handle,
            stderr=subprocess.STDOUT,
        )
        cls._wait_ready()

    @classmethod
    def tearDownClass(cls) -> None:
        if getattr(cls, "proc", None) and cls.proc.poll() is None:
            if os.name == "posix":
                cls.proc.send_signal(signal.SIGTERM)
            else:
                cls.proc.terminate()
            try:
                cls.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
                cls.proc.wait(timeout=5)
        log = getattr(cls, "log_handle", None)
        if log is not None:
            log.close()
        tmp = getattr(cls, "tmp", None)
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)

    @classmethod
    def _wait_ready(cls) -> None:
        deadline = time.time() + 10
        last = ""
        while time.time() < deadline:
            if cls.proc.poll() is not None:
                raise AssertionError(f"production server exited early: {cls.log.read_text(errors='replace')}")
            try:
                status, _, raw = cls._request("GET", "/api/health")
                if status == 200:
                    return
                last = raw[:300].decode("utf-8", "replace")
            except OSError as exc:
                last = str(exc)
            time.sleep(0.1)
        raise AssertionError(f"production server not ready: {last}")

    @classmethod
    def _free_port(cls) -> int:
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        return port

    @classmethod
    def _request(cls, method: str, path: str, *, body: dict | None = None):
        return cls._request_for(cls.port, method, path, body=body)

    @classmethod
    def _request_for(cls, port: int, method: str, path: str, *, body: dict | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        headers = {"Accept": "application/json", "Origin": f"http://127.0.0.1:{port}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        result = (resp.status, dict(resp.getheaders()), raw)
        conn.close()
        return result

    def test_health_static_and_spa(self) -> None:
        status, headers, raw = self._request("GET", "/api/health")
        self.assertEqual(status, 200)
        payload = json.loads(raw)
        self.assertTrue(payload["ok"])
        self.assertTrue(all(payload["checks"].values()))
        self.assertEqual(payload["schema_version"], 7)
        text = raw.decode()
        self.assertNotIn(str(self.db), text)
        self.assertNotIn(str(self.dist), text)

        for path in ("/", "/owner/dashboard", "/pos"):
            status, headers, raw = self._request("GET", path)
            self.assertEqual(status, 200, path)
            self.assertTrue(headers["Content-Type"].startswith("text/html"), path)
            self.assertIn(b'id="root"', raw)

        status, headers, raw = self._request("GET", "/api/does-not-exist")
        self.assertEqual(status, 404)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        self.assertNotIn(b"<html", raw.lower())

        for path in ("/.env", "/../backend/server.py", "/assets/does-not-exist.js"):
            status, _, raw = self._request("GET", path)
            self.assertEqual(status, 404, path)
            self.assertNotIn(b"class API", raw)

        status, headers, _ = self._request("OPTIONS", "/api/report")
        self.assertEqual(status, 204)
        self.assertNotIn("access-control-allow-origin", {k.lower() for k in headers})

        status, headers, raw = self._request("GET", "/api/health")
        self.assertEqual(status, 200)
        status, headers, raw = self._request("HEAD", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(raw, b"")

    def test_production_mode_rejects_dev(self) -> None:
        port = self._free_port()
        env = self.env.copy()
        env["CIHUY_DEV_MODE"] = "true"
        env["CIHUY_ALLOWED_ORIGINS"] = f"http://127.0.0.1:{port}"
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
                str(self.db),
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
            out, _ = proc.communicate(timeout=5)
            self.assertEqual(proc.returncode, 2)
            self.assertIn("must be false", out)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)

    def test_graceful_shutdown(self) -> None:
        if os.name != "posix":
            self.skipTest("POSIX SIGTERM required; Windows terminate is not equivalent")
        port = self._free_port()
        env = self.env.copy()
        env["CIHUY_ALLOWED_ORIGINS"] = f"http://127.0.0.1:{port}"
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
                str(self.db),
                "--static-dir",
                str(self.dist),
            ],
            cwd=self.repo,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.time() + 8
            while time.time() < deadline:
                try:
                    status, _, _ = self._request_for(port, "GET", "/api/health")
                    if status == 200:
                        break
                except OSError:
                    pass
                time.sleep(0.1)
            else:
                self.fail("second production server not ready")
            proc.send_signal(signal.SIGTERM)
            self.assertEqual(proc.wait(timeout=8), 0)
            sock = socket.socket()
            sock.settimeout(0.5)
            try:
                self.assertNotEqual(sock.connect_ex(("127.0.0.1", port)), 0)
            finally:
                sock.close()
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)

    def test_port_env_resolution(self) -> None:
        old = os.environ.get("PORT")
        try:
            os.environ["PORT"] = "8123"
            self.assertEqual(_resolve_port(None), 8123)
            os.environ["PORT"] = "not-a-port"
            with self.assertRaises(ValueError):
                _resolve_port(None)
        finally:
            if old is None:
                os.environ.pop("PORT", None)
            else:
                os.environ["PORT"] = old


if __name__ == "__main__":
    unittest.main()