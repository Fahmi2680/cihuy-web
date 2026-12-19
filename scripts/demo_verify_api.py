#!/usr/bin/env python3
"""Verify demo environment APIs: PDF export, QRIS evidence, backup/restore, RBAC."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import http.client
import json
import sqlite3
import sys
import urllib.parse
import uuid
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO_ROOT = (ROOT / ".local" / "demo").resolve()
sys.path.insert(0, str(ROOT))


def _conn(base: str):
    parsed = urllib.parse.urlparse(base)
    return parsed.hostname or "127.0.0.1", parsed.port or 80, f"{parsed.scheme}://{parsed.netloc}"


def _req(host, port, origin, method, path, body=None, *, cookie=None, token=None, raw_response=False):
    headers = {"Origin": origin, "Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    if token:
        headers["X-CSRF-Token"] = token
    data = None if body is None else json.dumps(body).encode()
    with closing(http.client.HTTPConnection(host, port, timeout=60)) as conn:
        conn.request(method, path, data, headers)
        res = conn.getresponse()
        raw = res.read()
        hdrs = {k.lower(): v for k, v in res.getheaders()}
        return res.status, raw, res.getheader("Set-Cookie") or "", hdrs


def _cookie_from(header: str, name: str):
    for part in header.split(","):
        part = part.strip()
        if part.startswith(name + "="):
            return part.split(";", 1)[0]
    return None


def _login(host, port, origin, user):
    status, raw, pre_header, _ = _req(host, port, origin, "GET", "/api/csrf-token")
    pre = json.loads(raw)["csrf_token"]
    pre_cookie = _cookie_from(pre_header, "csrf_preauth")
    status, raw, session_header, _ = _req(
        host, port, origin, "POST", "/api/login",
        {"user": user, "password": f"{user}_pass_test_fixture_2026"},
        cookie=pre_cookie, token=pre,
    )
    if status != 200:
        raise RuntimeError(f"login {user} failed: {status} {raw[:200]}")
    cookie = _cookie_from(session_header, "session_token")
    status, raw, _, _ = _req(host, port, origin, "GET", "/api/csrf-token", cookie=cookie)
    token = json.loads(raw)["csrf_token"]
    return {"Cookie": cookie, "X-CSRF-Token": token}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:5194")
    parser.add_argument("--db", default=str(DEMO_ROOT / "cihuy-demo-2026.sqlite"))
    parser.add_argument("--out", default=str(DEMO_ROOT / "evidence" / "api_verification.json"))
    args = parser.parse_args()

    host, port, origin = _conn(args.base)
    evidence = DEMO_ROOT / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    database = Path(args.db)
    with closing(sqlite3.connect(database)) as d:
        expected_sales_count = int(d.execute("select count(*) from sale").fetchone()[0])
        expected_dec_gross = int(
            d.execute(
                "select coalesce(sum(coalesce((select sum(i.subtotal) from sale_item i where i.sale_id=s.id), 0)),0) "
                "from sale s where julianday(s.created)>=julianday(?) and julianday(s.created)<julianday(?)",
                ("2026-11-30 17:00:00", "2026-12-31 17:00:00"),
            ).fetchone()[0]
        )
        expected_dec_tx = int(
            d.execute(
                "select count(*) from sale s where julianday(s.created)>=julianday(?) and julianday(s.created)<julianday(?)",
                ("2026-11-30 17:00:00", "2026-12-31 17:00:00"),
            ).fetchone()[0]
        )
        evidence_row = d.execute(
            "select photo_ref from qr_payment_evidence order by uploaded_at desc limit 1"
        ).fetchone()
        evidence_ref = evidence_row[0] if evidence_row else ""
    checks = []
    results = {}

    def check(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail and not ok else ""))

    owner = _login(host, port, origin, "owner")
    kasir = _login(host, port, origin, "kasir1")
    check("Owner login", True)
    check("Kasir login", True)

    # PDF export monthly and daily.
    for label, body in (
        ("laporan-2026-12.pdf", {"period": "2026-12"}),
        ("laporan-2026-12-15.pdf", {"date": "2026-12-15"}),
    ):
        status, raw, _, headers = _req(
            host, port, origin, "POST", "/api/report-export-pdf", body,
            cookie=owner["Cookie"], token=owner["X-CSRF-Token"],
        )
        path = evidence / label
        path.write_bytes(raw if status == 200 else b"")
        ok = status == 200 and headers.get("content-type") == "application/pdf" and raw.startswith(b"%PDF")
        detail = f"status={status} type={headers.get('content-type')} bytes={len(raw)}"
        check(f"PDF export {label}", ok, detail)
        if ok:
            results[label] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "path": str(path)}
            try:
                import pymupdf

                doc = pymupdf.open(path)
                text = "".join(page.get_text() for page in doc)
                results[label]["pages"] = len(doc)
                results[label]["text_has_dec_gross"] = f"{expected_dec_gross:,}".replace(",", ".") in text
                results[label]["text_has_dec_tx"] = str(expected_dec_tx) in text
                chart_titles = [
                    "Grafik 1. Tren Penjualan", "Grafik 2. Bruto vs Net",
                    "Grafik 3. Komposisi Pembayaran", "Grafik 4. Produk Terlaris",
                    "Grafik 5. Jumlah Transaksi",
                ]
                results[label]["charts_present"] = all(title in text for title in chart_titles)
                check(f"PDF {label} multipage/readable", len(doc) >= 1 and len(text) > 100, f"pages={len(doc)}")
                check(f"PDF {label} contains 5 charts", results[label]["charts_present"])
            except Exception as exc:
                check(f"PDF {label} text extraction", False, str(exc))

    # Kasir must not export PDF.
    status, raw, _, _ = _req(
        host, port, origin, "POST", "/api/report-export-pdf", {"period": "2026-12"},
        cookie=kasir["Cookie"], token=kasir["X-CSRF-Token"],
    )
    check("Kasir PDF export denied (403)", status == 403, f"status={status}")

    # Chart aggregation consistency with report API.
    def _report_chart_check(label, body, expected_granularity, expected_buckets):
        status, raw, _, _ = _req(
            host, port, origin, "POST", "/api/report", {"format": "f6", **body},
            cookie=owner["Cookie"], token=owner["X-CSRF-Token"],
        )
        report_body = json.loads(raw) if raw else {}
        report = report_body.get("report") or {}
        charts = report.get("charts") or {}
        timeline = charts.get("timeline") or []
        sums = {
            "gross": sum(int(p.get("gross") or 0) for p in timeline),
            "tunai": sum(int(p.get("tunai") or 0) for p in timeline),
            "qr": sum(int(p.get("qr") or 0) for p in timeline),
            "refund": sum(int(p.get("refund") or 0) for p in timeline),
            "net": sum(int(p.get("net") or 0) for p in timeline),
            "transactions": sum(int(p.get("transactions") or 0) for p in timeline),
        }
        ok = (
            status == 200
            and charts.get("granularity") == expected_granularity
            and len(timeline) == expected_buckets
            and sums["gross"] == int(report.get("gross_sales") or 0)
            and sums["tunai"] == int(report.get("tunai") or 0)
            and sums["qr"] == int(report.get("qr") or 0)
            and sums["refund"] == int(report.get("refund_total") or 0)
            and sums["net"] == int(report.get("net_sales") or 0)
            and sums["transactions"] == int(report.get("transaction_count") or 0)
            and charts.get("payment_composition") == {
                "tunai": int(report.get("tunai") or 0),
                "qr": int(report.get("qr") or 0),
                "total": int(report.get("gross_sales") or 0),
            }
            and charts.get("gross_vs_net") == {
                "gross": int(report.get("gross_sales") or 0),
                "net": int(report.get("net_sales") or 0),
            }
            and len(charts.get("top_products") or []) <= 10
        )
        check(f"Report charts consistent {label}", ok, f"granularity={charts.get('granularity')} buckets={len(timeline)} sums={sums}")
        return report

    _report_chart_check("period 2026-12", {"period": "2026-12"}, "day", 31)
    _report_chart_check("date 2026-12-15", {"date": "2026-12-15"}, "hour", 24)
    empty_report = _report_chart_check("empty 2025-01-01", {"date": "2025-01-01"}, "hour", 24)
    check("Empty report has zero charts", int(empty_report.get("gross_sales") or 0) == 0)

    # QRIS evidence download.
    status, raw, _, headers = _req(host, port, origin, "GET", f"/api/photo/{evidence_ref}", cookie=owner["Cookie"])
    check(
        "Owner downloads QRIS evidence",
        status == 200 and headers.get("content-type") == "image/jpeg" and len(raw) > 100,
        f"status={status} type={headers.get('content-type')} bytes={len(raw)}",
    )
    if status == 200:
        with closing(sqlite3.connect(database)) as d:
            row = d.execute(
                "select size_bytes,sha256 from qr_payment_evidence where photo_ref=?", (evidence_ref,)
            ).fetchone()
        if row:
            check(
                "QRIS evidence checksum matches DB",
                len(raw) == int(row[0]) and hashlib.sha256(raw).hexdigest() == row[1],
                f"db={row[0]} got={len(raw)}",
            )

    # Data persistence check (history total + product photo count).
    status, raw, _, _ = _req(
        host, port, origin, "POST", "/api/history", {"action": "list", "limit": 1, "offset": 0},
        cookie=owner["Cookie"], token=owner["X-CSRF-Token"],
    )
    hbody = json.loads(raw) if raw else {}
    check(
        "History total matches DB",
        status == 200 and int(hbody.get("total", -1)) == expected_sales_count,
        f"status={status} total={hbody.get('total')} expected={expected_sales_count}",
    )
    status, raw, _, _ = _req(
        host, port, origin, "POST", "/api/catalog", {"action": "list"},
        cookie=owner["Cookie"], token=owner["X-CSRF-Token"],
    )
    cbody = json.loads(raw) if raw else {}
    photos = sum(1 for item in cbody.get("catalog", []) if item.get("photo_ref"))
    check("Catalog product photos = 14", status == 200 and photos == 14, f"status={status} photos={photos}")

    # Backup list/verify/restore.
    status, raw, _, _ = _req(
        host, port, origin, "POST", "/api/backup", {"action": "list"},
        cookie=owner["Cookie"], token=owner["X-CSRF-Token"],
    )
    body = json.loads(raw) if raw else {}
    backups = body.get("items", []) if status == 200 else []
    check("Backup list via API", status == 200 and len(backups) >= 3, f"status={status} count={len(backups)}")
    results["backup_list_count"] = len(backups)
    if backups:
        backup = backups[0]
        status, raw, _, _ = _req(
            host, port, origin, "POST", "/api/backup",
            {"action": "verify", "backup_path": backup["backup_path"]},
            cookie=owner["Cookie"], token=owner["X-CSRF-Token"],
        )
        vbody = json.loads(raw) if raw else {}
        verified = vbody.get("backup", {})
        check(
            "Backup verify via API",
            status == 200 and verified.get("integrity_check") == "ok" and verified.get("foreign_key_check") == "ok",
            f"status={status} {vbody}",
        )
        target = DEMO_ROOT / "backup" / f"restore-verify-{uuid.uuid4().hex[:8]}.sqlite"
        status, raw, _, _ = _req(
            host, port, origin, "POST", "/api/backup",
            {
                "action": "restore",
                "backup_path": backup["backup_path"],
                "target_path": str(target),
            },
            cookie=owner["Cookie"], token=owner["X-CSRF-Token"],
        )
        rbody = json.loads(raw) if raw else {}
        check(
            "Backup restore to isolated target",
            status == 200 and bool(rbody.get("smoke_ok")) and target.is_file(),
            f"status={status} {rbody.get('error', '')}",
        )
        results["restore"] = {
            "status": status,
            "smoke_ok": rbody.get("smoke_ok"),
            "counts": rbody.get("counts"),
            "target": str(target),
        }

    results["checks"] = checks
    results["ok"] = all(c["ok"] for c in checks)
    out = Path(args.out)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nAPI verification written: {out}")
    print(f"Overall: {'PASS' if results['ok'] else 'FAIL'}")
    return 0 if results["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
