"""First trade on an empty production volume, using only bootstrap and HTTP."""

from contextlib import closing, contextmanager
from http.client import HTTPConnection
from http.cookies import SimpleCookie
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from backend.bootstrap_owner import create_owner


HOST = "127.0.0.1"
PRICE = 23000


class FirstRunFlowTests(unittest.TestCase):
    @contextmanager
    def production(self, root):
        with socket.socket() as sock:
            sock.bind((HOST, 0))
            self.port = sock.getsockname()[1]
        self.origin = f"http://{HOST}:{self.port}"
        env = {
            "CIHUY_DEV_MODE": "false", "CIHUY_TEST_MODE": "false",
            "CIHUY_DATA_ROOT": str(root / "volume"),
            "CIHUY_DB_PATH": str(root / "volume" / "pos.sqlite"),
            "CIHUY_STATIC_DIR": str(root / "static"),
            "CIHUY_ALLOWED_ORIGINS": self.origin,
        }
        command = [sys.executable, "-B", "-m", "backend.production",
                   "--host", HOST, "--port", str(self.port)]
        with patch.dict(os.environ, env), subprocess.Popen(
            command, cwd=Path(__file__).resolve().parents[1],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as process:
            try:
                deadline = time.monotonic() + 15
                while True:
                    if process.poll() is not None:
                        self.fail(f"Production exited during startup: {process.returncode}")
                    try:
                        health, _ = self.request("health")
                        break
                    except ConnectionRefusedError:
                        if time.monotonic() >= deadline:
                            self.fail("Production startup timed out")
                        time.sleep(0.05)
                self.assertEqual(health["schema_version"], 7)
                self.assertTrue(all(health["checks"].values()))
                self.assertTrue(Path(env["CIHUY_DB_PATH"]).is_file())
                yield
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()

    def request(self, op, body=None, headers=None):
        data = None if body is None else json.dumps(body).encode()
        with closing(HTTPConnection(HOST, self.port, timeout=10)) as conn:
            conn.request("GET" if data is None else "POST", "/api/" + op, data, {
                "Origin": self.origin, "Content-Type": "application/json", **(headers or {}),
            })
            response = conn.getresponse()
            self.assertEqual(response.status, 200, op)
            payload = json.loads(response.read())
            cookies = SimpleCookie()
            for value in response.headers.get_all("Set-Cookie", []):
                cookies.load(value)
            return payload, cookies

    def login(self, user, password):
        pre, cookies = self.request("csrf-token")
        _, cookies = self.request("login", {"user": user, "password": password}, {
            "Cookie": cookies["csrf_preauth"].OutputString(attrs=[]),
            "X-CSRF-Token": pre["csrf_token"],
        })
        headers = {"Cookie": cookies["session_token"].OutputString(attrs=[])}
        token, _ = self.request("csrf-token", headers=headers)
        headers["X-CSRF-Token"] = token["csrf_token"]

        def post(op, **body):
            payload, _ = self.request(op, body, headers)
            self.assertTrue(payload["ok"], op)
            return payload

        return post

    def check_stock(self, post, expected):
        rows = post("inventory", action="list")["inventory"]
        pool, = [r for r in rows if r["catalog_id"] == 5]
        self.assertTrue(pool["is_internal"])
        self.assertTrue(pool["can_receive"])
        self.assertEqual(pool["book_stock"], expected)
        self.assertEqual(pool["safe_available"], expected)
        self.assertEqual(pool["pending_delta"], 0)

    def check_defaults(self, owner):
        categories = owner("product-category", action="list")["categories"]
        self.assertCountEqual([(r["name"], r["is_active"]) for r in categories],
                              [("Dimsum", 1), ("Lainnya", 1)])
        catalog = owner("catalog", action="list")["catalog"]
        drafts = {r["id"]: r for r in catalog if not r["is_internal"]}
        self.assertEqual(set(drafts), set(range(5)))
        for pid, price in enumerate([20000, 25000, 28000, 30000, 20000]):
            row = drafts[pid]
            self.assertEqual(row["is_active"], 0)
            self.assertEqual(row["price"], price)
            self.assertEqual(row["category_name"], "Dimsum")
            self.assertEqual(row["type"], "paket")
            self.assertEqual(row["stock_mode"], "shared_pool")
        links = owner("package-composition", action="list")["package_composition"]
        self.assertCountEqual([(r["package_id"], r["component_id"], r["quantity"]) for r in links],
                              [(pid, 5, 8) for pid in drafts])
        self.check_stock(owner, 0)
        self.assertEqual(owner("report")["report"]["count"], 0)
        return drafts[1]["name"]

    def check_trade(self, owner, shift, key, name):
        self.check_stock(owner, 16)
        report = owner("report", shift_id=shift)["report"]
        self.assertEqual(report["count"], 1)
        self.assertEqual(report["total"], PRICE)
        self.assertEqual(report["tunai"], PRICE)
        self.assertEqual(report["qr"], 0)
        self.assertEqual(report["items"], {name: 1})
        transaction, = report["recent_transactions"]
        self.assertEqual(transaction["id"], key)
        self.assertEqual(transaction["seller"], "firstkasir")

    def test_first_run_through_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "volume").mkdir()
            (root / "static").mkdir()
            (root / "static" / "index.html").write_text("<!doctype html>", encoding="utf-8")
            owner_pw, cashier_pw = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
            with self.production(root):
                self.assertTrue(create_owner("firstowner", owner_pw)["ok"])
                refused = create_owner("otherowner", secrets.token_urlsafe(24))
                self.assertFalse(refused["ok"])
                self.assertIn("Owner already exists", refused["error"])
                owner = self.login("firstowner", owner_pw)
                name = self.check_defaults(owner)
                owner("catalog", action="update", id=1, name=name, price=PRICE, is_active=1)
                owner("cashier", action="add", user="firstkasir", role="kasir", password=cashier_pw)
                cashier = self.login("firstkasir", cashier_pw)
                self.assertEqual(cashier("state")["role"], "kasir")
                opened = cashier("open", slot="Pagi", incoming=0, physical=0, float_cash=0,
                                 inventory_counts=[{"catalog_id": 5, "physical_quantity": 0}])
                self.assertEqual(opened["stock"], 0)
                shift = cashier("state")["active"]["id"]
                # A new shipment arrives AFTER an empty opening. This is not a way
                # to backfill inventory already on hand before the first shift.
                operation = str(uuid4())
                ref = cashier("delivery-reference", operation_id=operation)["ref"]
                delivery = cashier("delivery", action="receive", shift=shift, ref=ref,
                                   operation_id=operation, items=[{"catalog_id": 5, "quantity": 24}])
                self.assertFalse(delivery["duplicate"])
                self.check_stock(owner, 24)
                product, = cashier("catalog", action="list")["catalog"]
                self.assertEqual((product["id"], product["price"]), (1, PRICE))
                self.assertTrue(product["can_sell"])
                key = str(uuid4())
                result = cashier("sale", key=key, shift=shift, items=[{"catalog_id": 1, "qty": 1}],
                                 payment_method="Tunai", cash_amount=PRICE, qr_amount=0,
                                 received=PRICE, confirmed=True, expected_total=PRICE)
                self.assertFalse(result["duplicate"])
                self.assertEqual(result["sale"]["total"], PRICE)
                self.check_trade(owner, shift, key, name)
                replacement = secrets.token_urlsafe(24)
                cashier("password-change", current_password=cashier_pw,
                        new_password=replacement, confirm_password=replacement)
                cashier_pw = replacement
                replacement = secrets.token_urlsafe(24)
                owner("password-change", current_password=owner_pw,
                      new_password=replacement, confirm_password=replacement)
                owner_pw = replacement

            with self.production(root):
                self.check_trade(self.login("firstowner", owner_pw), shift, key, name)
                cashier = self.login("firstkasir", cashier_pw)
                self.assertEqual(cashier("state")["active"]["id"], shift)
                product, = cashier("catalog", action="list")["catalog"]
                self.assertEqual((product["id"], product["price"]), (1, PRICE))
