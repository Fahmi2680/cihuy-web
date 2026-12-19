#!/usr/bin/env python3
"""Internal pre-UAT smoke test against the running UAT frontend/backend.

Usage:
    python3 scripts/uat_smoke.py --base http://127.0.0.1:5184 --db .local/uat/uat-final.sqlite
    python3 scripts/uat_smoke.py --base http://127.0.0.1:5184 --db .local/uat/uat-final.sqlite --verify-existing
"""

from __future__ import annotations

import argparse
import datetime as dt
import http.client
import json
import sqlite3
import sys
import urllib.parse
import uuid
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UAT_ROOT = (ROOT / ".local" / "uat").resolve()


def _conn(base: str) -> tuple[str, int, str]:
    parsed = urllib.parse.urlparse(base)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 80
    origin = f"{parsed.scheme}://{parsed.netloc}"
    return host, port, origin


def _req(host: str, port: int, origin: str, method: str, path: str, body=None, *, cookie=None, token=None):
    headers = {"Origin": origin, "Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    if token:
        headers["X-CSRF-Token"] = token
    data = None if body is None else json.dumps(body).encode()
    with closing(http.client.HTTPConnection(host, port, timeout=30)) as conn:
        conn.request(method, path, data, headers)
        res = conn.getresponse()
        raw = res.read()
        hdrs = {k.lower(): v for k, v in res.getheaders()}
        return res.status, raw, res.getheader("Set-Cookie") or "", hdrs


def _get_json(host: str, port: int, origin: str, auth: dict[str, str], path: str):
    status, raw, _, _ = _req(host, port, origin, "GET", path, cookie=auth["Cookie"])
    return status, json.loads(raw) if raw else {}


def _cookie_from(header: str, name: str) -> str | None:
    for part in header.split(","):
        part = part.strip()
        if part.startswith(name + "="):
            return part.split(";", 1)[0]
    return None


def _login(host: str, port: int, origin: str, user: str) -> dict[str, str]:
    status, raw, preauth_header, _ = _req(host, port, origin, "GET", "/api/csrf-token")
    if status != 200:
        raise RuntimeError(f"preauth csrf failed: {status}")
    preauth_body = json.loads(raw)
    preauth_cookie = _cookie_from(preauth_header, "csrf_preauth")
    if not preauth_cookie:
        raise RuntimeError("csrf_preauth cookie missing")
    status, raw, session_header, _ = _req(
        host,
        port,
        origin,
        "POST",
        "/api/login",
        {"user": user, "password": f"{user}_pass_test_fixture_2026"},
        cookie=preauth_cookie,
        token=preauth_body["csrf_token"],
    )
    if status != 200:
        raise RuntimeError(f"login {user} failed: {status} {raw[:200]}")
    session_cookie = _cookie_from(session_header, "session_token")
    if not session_cookie:
        raise RuntimeError(f"session cookie missing for {user}")
    status, raw, _, _ = _req(host, port, origin, "GET", "/api/csrf-token", cookie=session_cookie)
    if status != 200:
        raise RuntimeError(f"session csrf failed: {status}")
    return {"Cookie": session_cookie, "X-CSRF-Token": json.loads(raw)["csrf_token"], "user": user}


def _call(host, port, origin, auth, op, body):
    status, raw, _, headers = _req(
        host, port, origin, "POST", "/api/" + op, body,
        cookie=auth["Cookie"], token=auth["X-CSRF-Token"]
    )
    return status, json.loads(raw) if raw else {}, headers


def _download(host, port, origin, auth, path):
    status, raw, _, headers = _req(host, port, origin, "GET", path, cookie=auth["Cookie"])
    return status, raw, headers


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:5184")
    parser.add_argument("--db", default=str(UAT_ROOT / "uat-final.sqlite"))
    parser.add_argument("--verify-existing", action="store_true")
    args = parser.parse_args()

    db_path = Path(args.db).resolve()
    if not str(db_path).lower().startswith(str(UAT_ROOT).lower() + "\\"):
        raise SystemExit("Hanya database UAT di .local/uat yang boleh dipakai smoke test.")

    host, port, origin = _conn(args.base)
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail and not ok else ""))

    owner = _login(host, port, origin, "owner")
    kasir = _login(host, port, origin, "kasir")
    check("Owner login", True)
    check("Kasir login", True)

    status, body = _get_json(host, port, origin, owner, "/api/session")
    check("Owner session valid", status == 200 and body.get("role") == "owner", f"{status} {body}")
    status, body = _get_json(host, port, origin, kasir, "/api/session")
    check("Kasir session valid", status == 200 and body.get("role") == "kasir", f"{status} {body}")

    # Catalog photo + placeholder availability
    status, body, _ = _call(host, port, origin, owner, "catalog", {"action": "list"})
    catalog = body.get("catalog", []) if status == 200 else []
    photos = [c for c in catalog if c.get("photo_ref")]
    placeholders = [c for c in catalog if not c.get("photo_ref")]
    check("Catalog loaded", status == 200 and len(catalog) >= 10, f"{status} len={len(catalog)}")
    check("Product photos present", len(photos) >= 3, f"photos={len(photos)}")
    check("Placeholder products present", len(placeholders) >= 3, f"placeholders={len(placeholders)}")

    photo_ref = photos[0]["photo_ref"] if photos else "product_photos/uat-dimsum-mentai.png"
    status, raw, headers = _download(host, port, origin, kasir, f"/api/catalog-photo/{photo_ref}")
    check("Photo download as kasir", status == 200 and headers.get("content-type") == "image/png" and len(raw) > 100,
          f"{status} {headers.get('content-type')} len={len(raw)}")

    if not args.verify_existing:
        # Open shift if none active
        with closing(sqlite3.connect(db_path)) as d:
            active = d.execute("select id,user from duty where closed is null").fetchone()
            holders = [r[0] for r in d.execute(
                "select id from catalog where branch_id='PLAJU' and is_active=1 and stock_mode='independent' order by id"
            )]
            counts = []
            for cid in holders:
                bal = d.execute(
                    "select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity else -quantity end),0) "
                    "from stock_movement where branch_id='PLAJU' and catalog_id=?",
                    (cid,),
                ).fetchone()[0]
                counts.append({"catalog_id": cid, "physical_quantity": max(0, int(bal))})
            stock5 = d.execute("select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity else -quantity end),0) "
                               "from stock_movement where branch_id='PLAJU' and catalog_id=5").fetchone()[0]
        if active is None:
            status, body, _ = _call(
                host, port, origin, kasir, "open",
                {"slot": "Pagi", "incoming": 0, "physical": int(stock5), "inventory_counts": counts, "float_cash": 150000},
            )
            check("Kasir opens shift", status == 200 and body.get("ok") is True, f"{status} {body}")
        else:
            check("Shift already active", True, f"duty={active[0]} user={active[1]}")
        with closing(sqlite3.connect(db_path)) as d:
            active = d.execute("select id,user from duty where closed is null order by id desc limit 1").fetchone()
        if not active:
            raise RuntimeError("Tidak ada shift aktif untuk transaksi smoke.")
        duty_id = int(active[0])

        sale_key = str(uuid.uuid4())
        items = [{"catalog_id": 6, "qty": 1}]
        sale_body = {
            "key": sale_key,
            "shift": duty_id,
            "items": items,
            "payment_method": "Tunai",
            "cash_amount": 5000,
            "qr_amount": 0,
            "received": 5000,
            "confirmed": True,
            "expected_total": 5000,
        }
        status, body, _ = _call(host, port, origin, kasir, "sale", sale_body)
        check("Kasir creates cash sale", status == 200 and body.get("ok") is True and body.get("sale", {}).get("total") == 5000,
              f"{status} {body}")

        today = dt.date.today().isoformat()
        status, raw, _set_cookie, headers = _req(
            host, port, origin, "POST", "/api/report-export-pdf", {"date": today},
            cookie=owner["Cookie"], token=owner["X-CSRF-Token"]
        )
        check("Owner downloads PDF", status == 200 and headers.get("content-type") == "application/pdf" and raw.startswith(b"%PDF"),
              f"{status} {headers.get('content-type')} len={len(raw)}")

        # Verify the sale is persisted in history/detail for owner
        status, body, _ = _call(host, port, origin, owner, "history", {"action": "detail", "sale_key": sale_key})
        check("Sale persisted and readable", status == 200 and body.get("ok") is True, f"{status} {body}")
    else:
        # Read-only restart verification: confirm seeded sale and photo remain available.
        status, body, _ = _call(host, port, origin, owner, "history", {"action": "detail", "sale_key": "UAT-SALE-001"})
        check("Seeded sale persists after restart", status == 200 and body.get("ok") is True, f"{status} {body}")
        today = dt.date.today().isoformat()
        status, raw, _set_cookie, headers = _req(
            host, port, origin, "POST", "/api/report-export-pdf", {"date": "2026-12-15"},
            cookie=owner["Cookie"], token=owner["X-CSRF-Token"]
        )
        check("PDF export works after restart", status == 200 and raw.startswith(b"%PDF"), f"{status} len={len(raw)}")
        status, raw, headers = _download(host, port, origin, kasir, "/api/catalog-photo/product_photos/uat-dimsum-mentai.png")
        check("Product photo persists after restart", status == 200 and len(raw) > 100, f"{status} len={len(raw)}")

    failed = [name for name, ok, _ in checks if not ok]
    print(f"\nSmoke summary: {len(checks) - len(failed)}/{len(checks)} PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
