#!/usr/bin/env python3
"""Verify the full-year 2026 manual-testing database integrity and produce an evidence JSON."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTING_ROOT = (ROOT / ".local" / "testing").resolve()
sys.path.insert(0, str(ROOT))

JAKARTA = timezone(timedelta(hours=7))


def _required_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"{name} environment variable is required")
    return value


def _resolve_password(db_path: Path) -> str:
    """Read a test password from the environment or the local seed credentials file."""
    value = os.environ.get("CIHUY_TEST_PASSWORD")
    if value:
        return value
    creds = db_path.parent / "seed-credentials.txt"
    if not creds.exists():
        raise SystemExit(
            f"Kredensial testing tidak ditemukan: {creds}. "
            "Jalankan scripts/seed_testing_2026.py terlebih dahulu."
        )
    for line in creds.read_text(encoding="utf-8").splitlines():
        if line.startswith("owner="):
            return line.split("=", 1)[1]
    raise SystemExit(f"Format kredensial tidak valid: {creds}")


def _resolve_db(raw: str) -> Path:
    resolved = Path(raw).resolve()
    if not str(resolved).lower().startswith(str(TESTING_ROOT).lower() + os.sep):
        raise SystemExit("Verifier hanya menerima database di .local/testing/")
    return resolved


def _month_bounds(month: int):
    start = datetime(2026, month, 1, tzinfo=JAKARTA)
    end = datetime(2027, 1, 1, tzinfo=JAKARTA) if month == 12 else datetime(2026, month + 1, 1, tzinfo=JAKARTA)
    return (
        start.astimezone(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S"),
        end.astimezone(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S"),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(TESTING_ROOT / "cihuy-testing-2026.sqlite"))
    parser.add_argument("--out", default=str(TESTING_ROOT / "evidence" / "integrity_report.json"))
    args = parser.parse_args()
    db_path = _resolve_db(args.db)
    password = _resolve_password(db_path)

    from backend import auth, f6, rbac, schema
    from backend.database import connect_validated

    # Re-run the startup validator (idempotent, schema v7).
    schema.initialize_database(db_path, schema_version=7)

    errors: list[str] = []
    report: dict = {"db": str(db_path), "checks": [], "counts": {}}

    def check(name: str, ok: bool, detail: str = "") -> None:
        report["checks"].append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            errors.append(f"{name}: {detail}")
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail and not ok else ""))

    with closing(connect_validated(db_path)) as d:
        d.row_factory = sqlite3.Row
        check("PRAGMA integrity_check", d.execute("pragma integrity_check").fetchone()[0] == "ok")
        fk = d.execute("pragma foreign_key_check").fetchall()
        check("PRAGMA foreign_key_check", len(fk) == 0, str(fk[:3]))

        tables = [
            row[0]
            for row in d.execute(
                "select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name"
            )
        ]
        counts = {}
        for table in tables:
            try:
                counts[table] = int(d.execute(f"select count(*) from {table}").fetchone()[0])
            except sqlite3.Error:
                counts[table] = -1
        report["counts"] = counts

        check("Schema version 7", d.execute("pragma user_version").fetchone()[0] == 7,
              str(d.execute("pragma user_version").fetchone()[0]))
        category_count = d.execute("select count(*) from product_category where is_active=1").fetchone()[0]
        check("Product categories = 3", int(category_count) == 3, str(category_count))
        sellable_count = d.execute(
            "select count(*) from catalog where is_internal=0 and is_active=1"
        ).fetchone()[0]
        internal_count = d.execute(
            "select count(*) from catalog where is_internal=1 and is_active=1"
        ).fetchone()[0]
        package_count = d.execute("select count(*) from package_composition").fetchone()[0]
        check("Sellable products = 14", int(sellable_count) == 14, str(sellable_count))
        check("Internal product = 1", int(internal_count) == 1, str(internal_count))
        check("Package composition rows = 7", int(package_count) == 7, str(package_count))
        check("Branch count = 1", counts.get("branch") == 1, str(counts.get("branch")))
        accounts = d.execute("select user,role from cashier order by user").fetchall()
        check("Accounts = owner + kasir", [(r["user"], r["role"]) for r in accounts] == [
            ("kasir", "kasir"), ("owner", "owner")
        ], str([(r["user"], r["role"]) for r in accounts]))
        check("Sale count around 4000", 3900 <= counts.get("sale", 0) <= 4300, str(counts.get("sale")))
        check("Sale item count around 8000", 7800 <= counts.get("sale_item", 0) <= 8600, str(counts.get("sale_item")))
        check("Delivery count around 180", 170 <= counts.get("delivery", 0) <= 195, str(counts.get("delivery")))
        check("Delivery item count around 600", 550 <= counts.get("delivery_item", 0) <= 700, str(counts.get("delivery_item")))
        check("Correction count around 50", 45 <= counts.get("correction", 0) <= 55, str(counts.get("correction")))
        check("Stock discrepancy count around 30", 28 <= counts.get("stock_discrepancy", 0) <= 36, str(counts.get("stock_discrepancy")))

        # Stock reconciliation from movements.
        stock_rows = d.execute(
            "select catalog_id, coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity else -quantity end),0) as balance "
            "from stock_movement where branch_id='PLAJU' group by catalog_id order by catalog_id"
        ).fetchall()
        stock = {int(r["catalog_id"]): int(r["balance"]) for r in stock_rows}
        report["stock_balance"] = stock
        check("Stock non-negative", all(v >= 0 for v in stock.values()), str(stock))
        view_stock = {int(r[0]): int(r[1]) for r in d.execute("select catalog_id,system_quantity from inventory_balance")}
        mismatches = {cid: (stock.get(cid), view_stock.get(cid)) for cid in set(stock) | set(view_stock) if stock.get(cid) != view_stock.get(cid)}
        check("Stock matches inventory_balance view", not mismatches, str(mismatches))

        # Shifts: closed, ordered, no overlap.
        duties = d.execute("select id,user,slot,opened,closed from duty order by id").fetchall()
        check("All shifts closed", all(r["closed"] for r in duties))
        check("Shift count == 730", len(duties) == 730, str(len(duties)))
        overlap = []
        prev_close = None
        for r in duties:
            opened = datetime.fromisoformat(r["opened"])
            closed = datetime.fromisoformat(r["closed"])
            if closed <= opened:
                overlap.append(r["id"])
            if prev_close is not None and opened < prev_close:
                overlap.append(r["id"])
            prev_close = closed
        check("Shifts do not overlap", not overlap, str(overlap[:10]))

        # Sales consistency.
        bad_sale = d.execute(
            "select count(*) from sale s where s.duty_id is null or s.seller is null "
            "or s.idempotency_key is null or trim(s.idempotency_key)='' "
            "or s.fingerprint is null or trim(s.fingerprint)=''"
        ).fetchone()[0]
        check("Sale references and idempotency fields complete", bad_sale == 0, str(bad_sale))
        bad_sale_amounts = d.execute(
            "select count(*) from sale s join (select sale_id,sum(subtotal) total,sum(quantity) qty from sale_item group by sale_id) i "
            "on i.sale_id=s.id where s.qty != i.qty or s.received < i.total "
            "or s.cash_amount + s.qr_amount != s.received"
        ).fetchone()[0]
        check("Sale paid amounts cover sale_item totals", bad_sale_amounts == 0, str(bad_sale_amounts))
        bad_payment = d.execute(
            "select count(*) from sale s join (select sale_id,sum(subtotal) total from sale_item group by sale_id) i "
            "on i.sale_id=s.id where s.payment_method not in ('Tunai','QRIS','Kombinasi') "
            "or (s.payment_method='Tunai' and (s.qr_amount<>0 or s.cash_amount<>s.received or s.cash_amount < i.total)) "
            "or (s.payment_method='QRIS' and (s.cash_amount<>0 or s.qr_amount<>s.received or s.qr_amount<>i.total)) "
            "or (s.payment_method='Kombinasi' and (s.cash_amount<=0 or s.qr_amount<=0 or s.qr_amount>=i.total "
            "or s.cash_amount+s.qr_amount<>s.received or s.received < i.total))"
        ).fetchone()[0]
        check("Payment method rules consistent", bad_payment == 0, str(bad_payment))
        bad_dates = d.execute(
            "select count(*) from sale s join duty du on du.id=s.duty_id "
            "where julianday(s.created) < julianday(du.opened) or julianday(s.created) > julianday(du.closed)"
        ).fetchone()[0]
        check("Sales occur within their shift", bad_dates == 0, str(bad_dates))

        # Delivery linkage.
        bad_delivery = d.execute(
            "select count(*) from delivery_item i join delivery h on h.duty_id=i.duty_id and h.ref=i.ref "
            "join stock_movement m on m.id=i.stock_movement_id "
            "where m.catalog_id<>i.catalog_id or m.quantity<>i.quantity or m.type<>'masuk' "
            "or m.reference_id<>h.ref or m.actor<>h.receiver or m.branch_id<>'PLAJU' "
            "or m.reason<>'Stok masuk kiriman'"
        ).fetchone()[0]
        check("Delivery <-> stock_movement linkage", bad_delivery == 0, str(bad_delivery))
        bad_delivery_alloc = d.execute(
            "select count(*) from delivery dl "
            "left join delivery_reference_allocation a "
            "on a.operation_id=dl.operation_id and a.reference=dl.ref "
            "where dl.operation_id is null or dl.payload_fingerprint is null "
            "or trim(dl.payload_fingerprint)='' or a.operation_id is null "
            "or a.consumed_at is null or a.shift_id<>dl.duty_id or a.operator<>dl.receiver "
            "or a.business_date<>substr(dl.ref,9,4)||'-'||substr(dl.ref,7,2)||'-'||substr(dl.ref,5,2)"
        ).fetchone()[0]
        check("Delivery KRM allocation/consumption linkage", bad_delivery_alloc == 0, str(bad_delivery_alloc))
        bad_counter = d.execute(
            "select count(*) from delivery_reference_allocation a "
            "left join delivery_reference_counter c on c.branch_id=a.branch_id and c.business_date=a.business_date "
            "where c.branch_id is null or c.next_seq < a.seq"
        ).fetchone()[0]
        check("Delivery reference counters cover allocations", bad_counter == 0, str(bad_counter))

        # Corrections and refund limits.
        bad_refund = d.execute(
            "select count(*) from correction_item ci join sale s on s.id=ci.sale_id "
            "where ci.refund_amount > ci.qty * (select max(historical_price) from sale_item si where si.sale_id=ci.sale_id and si.catalog_id=ci.catalog_id)"
        ).fetchone()[0]
        check("Refund amount <= returned item value", bad_refund == 0, str(bad_refund))
        bad_refund_total = d.execute(
            "select count(*) from sale s join (select sale_id,sum(subtotal) total from sale_item group by sale_id) i "
            "on i.sale_id=s.id join (select sale_id,sum(refund_amount) total from correction_item group by sale_id) r "
            "on r.sale_id=s.id where r.total > i.total"
        ).fetchone()[0]
        check("Total refund <= paid amount", bad_refund_total == 0, str(bad_refund_total))
        bad_refund_cash = d.execute(
            "select count(*) from sale s join (select sale_id,sum(subtotal) total from sale_item group by sale_id) i "
            "on i.sale_id=s.id join (select sale_id,sum(refund_amount) total from correction_item "
            "where refund_method='Tunai' group by sale_id) r on r.sale_id=s.id "
            "where r.total > i.total - s.qr_amount"
        ).fetchone()[0]
        check("Cash refund <= cash collected (total - QRIS)", bad_refund_cash == 0, str(bad_refund_cash))
        bad_corr = d.execute(
            "select count(*) from correction c where c.operation_id is null or trim(c.operation_id)='' "
            "or c.payload_fingerprint is null or trim(c.payload_fingerprint)=''"
        ).fetchone()[0]
        check("Correction idempotency fields", bad_corr == 0, str(bad_corr))

        # Discrepancy lifecycle.
        bad_disc_diff = d.execute(
            "select count(*) from stock_discrepancy where diff != phys_stock_at_audit - sys_stock_at_audit"
        ).fetchone()[0]
        check("Discrepancy diff invariant", bad_disc_diff == 0, str(bad_disc_diff))
        bad_active = d.execute(
            "select count(*) from (select catalog_id from stock_discrepancy "
            "where check_status in ('pending','recount_required') group by catalog_id having count(*) > 1)"
        ).fetchone()[0]
        check("At most one active discrepancy per catalog", bad_active == 0, str(bad_active))
        bad_reconciled = d.execute(
            "select count(*) from stock_discrepancy where check_status='reconciled_without_adjustment' "
            "and anchor_physical<>anchor_book_stock"
        ).fetchone()[0]
        check("Reconciled discrepancy anchors equal", bad_reconciled == 0, str(bad_reconciled))
        statuses = [r[0] for r in d.execute("select distinct check_status from stock_discrepancy")]
        check(
            "Discrepancy statuses match F5 state machine",
            set(statuses) <= {"pending", "recount_required", "approved", "reconciled_without_adjustment"}
            and "rejected" not in statuses
            and {"pending", "recount_required", "approved", "reconciled_without_adjustment"} <= set(statuses),
            str(statuses),
        )
        expected_events = {
            "pending": [],
            "approved": ["approve"],
            "recount_required": ["reject"],
            "reconciled_without_adjustment": ["reject", "recount_reconciled"],
        }
        bad_events = []
        bad_refs = []
        bad_counts = []
        for row in d.execute(
            "select id,check_status,case_version,correction_ref_id,inventory_count_id from stock_discrepancy order by id"
        ).fetchall():
            events = [
                r[0]
                for r in d.execute(
                    "select event from stock_discrepancy_event where discrepancy_id=? order by id",
                    (row["id"],),
                ).fetchall()
            ]
            if events != expected_events.get(row["check_status"]):
                bad_events.append((row["id"], row["check_status"], events))
            if row["check_status"] == "approved" and not row["correction_ref_id"]:
                bad_refs.append(row["id"])
            if row["check_status"] in ("pending", "recount_required", "reconciled_without_adjustment") and row["correction_ref_id"]:
                bad_refs.append(row["id"])
            if row["inventory_count_id"] is None:
                bad_counts.append(row["id"])
        check("Discrepancy audit event sequences", not bad_events, str(bad_events[:5]))
        check("Discrepancy correction references", not bad_refs, str(bad_refs[:5]))
        bad_disc_count = d.execute(
            "select count(*) from stock_discrepancy sd "
            "left join duty_inventory_count ic on ic.id=sd.inventory_count_id "
            "where sd.inventory_count_id is null or ic.id is null or ic.duty_id<>sd.duty_id "
            "or ic.catalog_id<>sd.catalog_id or ic.stage<>'close'"
        ).fetchone()[0]
        check("Discrepancy inventory count linkage", bad_disc_count == 0, str(bad_disc_count))
        open_counts = d.execute(
            "select count(*) from duty_inventory_count where stage='open'"
        ).fetchone()[0]
        close_counts = d.execute(
            "select count(*) from duty_inventory_count where stage='close'"
        ).fetchone()[0]
        close5_counts = d.execute(
            "select count(*) from duty_inventory_count where stage='close' and catalog_id=5"
        ).fetchone()[0]
        check("Duty open inventory counts complete", open_counts == 730 * 5, str(open_counts))
        check("Duty close inventory counts complete", close_counts == 730 * 5, str(close_counts))
        check("Duty close holder-5 counts complete", close5_counts >= 730, str(close5_counts))
        incomplete_counts = d.execute(
            "select count(*) from duty d where "
            "(select count(*) from duty_inventory_count ic where ic.duty_id=d.id and ic.stage='open')<>5 "
            "or (select count(*) from duty_inventory_count ic where ic.duty_id=d.id and ic.stage='close')<>5"
        ).fetchone()[0]
        check("Every shift has open+close counts for 5 independent holders", incomplete_counts == 0,
              str(incomplete_counts))

        # Photo and evidence files.
        missing_product_photos = []
        for row in d.execute("select id,photo_ref from catalog where photo_ref is not null"):
            ref = row["photo_ref"]
            path = db_path.parent / ref
            if not path.is_file() or path.stat().st_size <= 0:
                missing_product_photos.append(ref)
        check("All catalog photo_refs point to files", not missing_product_photos, str(missing_product_photos[:5]))
        catalog_photos = d.execute("select count(*) from catalog where is_internal=0 and photo_ref is not null").fetchone()[0]
        check("All sellable products have photos", catalog_photos == 14, str(catalog_photos))
        missing_evidence = []
        bad_evidence_prefix = 0
        for row in d.execute("select sale_id,photo_ref,size_bytes,sha256 from qr_payment_evidence"):
            ref = row["photo_ref"]
            if not ref.startswith("photo/") or "/" in ref[len("photo/"):]:
                bad_evidence_prefix += 1
                missing_evidence.append(ref + ":prefix")
                continue
            path = db_path.parent / "photos" / ref[len("photo/"):]
            if not path.is_file():
                missing_evidence.append(ref)
                continue
            data = path.read_bytes()
            if len(data) != int(row["size_bytes"]) or hashlib.sha256(data).hexdigest() != row["sha256"]:
                missing_evidence.append(ref + ":checksum")
        check("QRIS evidence files, prefix and checksums", not missing_evidence, str(missing_evidence[:5]))
        bad_qr_link = d.execute(
            "select count(*) from qr_payment_evidence e join sale s on s.id=e.sale_id "
            "where s.qr_photo_ref is not null and s.qr_photo_ref<>e.photo_ref"
        ).fetchone()[0]
        check("Sale qr_photo_ref matches evidence", bad_qr_link == 0, str(bad_qr_link))

        # Replay/idempotency consistency.
        replay_count = d.execute("select count(*) from replay").fetchone()[0]
        sale_count = counts.get("sale", 0)
        check("Replay rows cover sales", replay_count == sale_count, f"replay={replay_count} sale={sale_count}")
        bad_replay = d.execute(
            "select count(*) from replay where trim(fingerprint)='' or trim(result)='' "
            "or result not like '%\"sale\"%'"
        ).fetchone()[0]
        check("Replay fingerprint/result present", bad_replay == 0, str(bad_replay))

        # QRIS reconciliation invariants (one header per branch/period).
        bad_recon = d.execute(
            "select count(*) from qr_reconciliation where difference != pos_qr_total - merchant_qr_total "
            "or period is null or length(period) != 7"
        ).fetchone()[0]
        check("QRIS reconciliation difference/period invariant", bad_recon == 0, str(bad_recon))
        recon_headers = d.execute("select count(*) from qr_reconciliation").fetchone()[0]
        recon_periods = d.execute(
            "select count(distinct period) from qr_reconciliation"
        ).fetchone()[0]
        check("QRIS reconciliation one header per month", recon_headers == 12 and recon_periods == 12,
              f"headers={recon_headers} periods={recon_periods}")
        bad_recon_events = d.execute(
            "select count(*) from qr_reconciliation_event where difference != pos_qr_total - merchant_qr_total"
        ).fetchone()[0]
        check("QRIS reconciliation event difference invariant", bad_recon_events == 0, str(bad_recon_events))
        recon_events = d.execute("select count(*) from qr_reconciliation_event").fetchone()[0]
        check("QRIS reconciliation audit events = 120", recon_events == 120, str(recon_events))
        bad_recon_first = d.execute(
            "select count(*) from qr_reconciliation r where ("
            "select action from qr_reconciliation_event e where e.reconciliation_id=r.id order by e.id limit 1"
            ") is not 'add'"
        ).fetchone()[0]
        check("QRIS reconciliation event starts with add", bad_recon_first == 0, str(bad_recon_first))
        recon_statuses = {
            "sesuai": d.execute("select count(*) from qr_reconciliation where difference=0").fetchone()[0],
            "perlu_peninjauan": d.execute("select count(*) from qr_reconciliation where difference<>0").fetchone()[0],
        }
        report["qris_reconciliation_statuses"] = recon_statuses
        check("QRIS reconciliations include sesuai and perlu_peninjauan",
              recon_statuses["sesuai"] > 0 and recon_statuses["perlu_peninjauan"] > 0, str(recon_statuses))

        # Financial report for every month, cross-checked with direct SQL.
        monthly = []
        # Use a row factory connection per report call.
        for month in range(1, 13):
            start_sql, end_sql = _month_bounds(month)
            params = (start_sql, end_sql)
            sale_total_expr = (
                "coalesce((select sum(i.subtotal) from sale_item i where i.sale_id=s.id), "
                "s.cash_amount+s.qr_amount)"
            )
            gross = d.execute(
                f"select coalesce(sum({sale_total_expr}),0) from sale s "
                "where julianday(s.created)>=julianday(?) and julianday(s.created)<julianday(?)",
                params,
            ).fetchone()[0]
            cash = d.execute(
                f"select coalesce(sum({sale_total_expr} - s.qr_amount),0) from sale s "
                "where julianday(s.created)>=julianday(?) and julianday(s.created)<julianday(?)",
                params,
            ).fetchone()[0]
            qr = d.execute(
                "select coalesce(sum(s.qr_amount),0) from sale s "
                "where julianday(s.created)>=julianday(?) and julianday(s.created)<julianday(?)",
                params,
            ).fetchone()[0]
            refund = d.execute(
                "select coalesce(sum(ci.refund_amount),0) from correction c join correction_item ci on ci.correction_id=c.id "
                "where ci.refund_method='Tunai' and julianday(c.time)>=julianday(?) and julianday(c.time)<julianday(?)",
                params,
            ).fetchone()[0]
            tx_count = d.execute(
                "select count(*) from sale s where julianday(s.created)>=julianday(?) and julianday(s.created)<julianday(?)",
                params,
            ).fetchone()[0]
            api_report = f6.financial_report(
                d, {"role": "owner", "user": "owner"}, {"period": f"2026-{month:02d}"}
            )["report"]
            direct = {
                "month": f"2026-{month:02d}",
                "gross": int(gross),
                "cash": int(cash),
                "qr": int(qr),
                "refund": int(refund),
                "net": int(gross) - int(refund),
                "transactions": int(tx_count),
            }
            api_match = (
                int(api_report["gross_sales"]) == direct["gross"]
                and int(api_report["tunai"]) == direct["cash"]
                and int(api_report["qr"]) == direct["qr"]
                and int(api_report["refund_total"]) == direct["refund"]
                and int(api_report["net_sales"]) == direct["net"]
                and int(api_report["transaction_count"]) == direct["transactions"]
            )
            direct["api_match"] = api_match
            monthly.append(direct)
        report["monthly"] = monthly
        check("Monthly direct totals non-negative", all(m["gross"] >= 0 and m["net"] >= 0 for m in monthly))
        check("Monthly report matches F6 API", all(m["api_match"] for m in monthly),
              str([m["month"] for m in monthly if not m["api_match"]]))
        overall_gross = int(
            d.execute(f"select coalesce(sum({sale_total_expr}),0) from sale s").fetchone()[0]
        )
        overall_refund = int(
            d.execute(
                "select coalesce(sum(ci.refund_amount),0) from correction c "
                "join correction_item ci on ci.correction_id=c.id where ci.refund_method='Tunai'"
            ).fetchone()[0]
        )
        overall_net = overall_gross - overall_refund
        report["totals"] = {
            "gross": overall_gross,
            "refund": overall_refund,
            "net": overall_net,
            "transactions": sum(m["transactions"] for m in monthly),
        }
        check("Monthly gross reconciles to overall", sum(m["gross"] for m in monthly) == overall_gross,
              f"monthly={sum(m['gross'] for m in monthly)} overall={overall_gross}")
        check("Monthly refund reconciles to overall", sum(m["refund"] for m in monthly) == overall_refund,
              f"monthly={sum(m['refund'] for m in monthly)} overall={overall_refund}")
        check("Monthly net reconciles to overall", sum(m["net"] for m in monthly) == overall_net,
              f"monthly={sum(m['net'] for m in monthly)} overall={overall_net}")

        # Payment method distribution.
        dist = []
        for method in ("Tunai", "QRIS", "Kombinasi"):
            row = d.execute(
                f"select count(*), coalesce(sum({sale_total_expr}),0) from sale s where s.payment_method=?",
                (method,),
            ).fetchone()
            dist.append({"method": method, "count": int(row[0]), "amount": int(row[1])})
        report["payment_methods"] = dist

        # Category / product summary.
        report["top_products"] = [
            {"catalog_id": int(r[0]), "name": r[1], "qty": int(r[2]), "revenue": int(r[3])}
            for r in d.execute(
                "select si.catalog_id, c.name, sum(si.quantity), sum(si.subtotal) from sale_item si "
                "join catalog c on c.id=si.catalog_id group by si.catalog_id order by sum(si.subtotal) desc limit 10"
            )
        ]

        # Backup snapshots verified via f6.verify_backup.
        backups_dir = db_path.parent / "backups"
        backup_files = sorted(backups_dir.glob("*.sqlite"))
        backup_results = []
        for path in backup_files:
            try:
                data = f6.verify_backup(str(path))
                verified = data.get("backup", {})
                manifest = data.get("manifest") or {}
                backup_results.append(
                    {
                        "backup_path": str(path),
                        "ok": bool(data.get("ok")),
                        "integrity_check": verified.get("integrity_check"),
                        "foreign_key_check": verified.get("foreign_key_check"),
                        "schema_version": verified.get("schema_version"),
                        "photos_verified": manifest.get("photos_verified"),
                        "product_photos_verified": manifest.get("product_photos_verified"),
                    }
                )
            except Exception as exc:
                backup_results.append({"backup_path": str(path), "error": str(exc)})
        report["backups"] = backup_results
        check("Three testing backup snapshots", len(backup_files) == 3, str(len(backup_files)))
        def _fk_ok(value: object) -> bool:
            # f6.verify_backup returns an empty list when foreign_key_check is clean;
            # accept that explicitly, while still rejecting any actual violations.
            return value == "ok" or value == []

        check("All backup snapshots valid", len(backup_results) == 3 and all(
            b.get("integrity_check") == "ok" and _fk_ok(b.get("foreign_key_check")) for b in backup_results
        ), str(backup_results))

        # Password hashing, login, and RBAC checks.
        password_rows = d.execute(
            "select user,salt,hash from cashier where user in ('owner','kasir') order by user"
        ).fetchall()
        passwords_safe = len(password_rows) == 2 and all(
            len(bytes(row["salt"])) == 16
            and len(bytes(row["hash"])) == 32
            for row in password_rows
        )
        check("Passwords stored as PBKDF2 hashes (no plaintext)", passwords_safe)
        owner_auth = auth.authenticate(str(db_path), "owner", password)
        kasir_auth = auth.authenticate(str(db_path), "kasir", password)
        check("Owner login",
              owner_auth.ok and owner_auth.role == "owner",
              f"ok={owner_auth.ok} role={owner_auth.role} error={owner_auth.error}")
        check("Kasir login",
              kasir_auth.ok and kasir_auth.role == "kasir",
              f"ok={kasir_auth.ok} role={kasir_auth.role} error={kasir_auth.error}")
        wrong_auth = auth.authenticate(str(db_path), "kasir", password + "-wrong")
        check("Wrong password rejected",
              not wrong_auth.ok and wrong_auth.status == 401,
              f"ok={wrong_auth.ok} status={wrong_auth.status}")
        owner_allowed = True
        try:
            rbac.require_role(rbac.AuthContext("owner", "owner"), "report")
        except PermissionError:
            owner_allowed = False
        kasir_denied = False
        try:
            rbac.require_role(rbac.AuthContext("kasir", "kasir"), "backup")
        except PermissionError:
            kasir_denied = True
        check("RBAC owner can access report", owner_allowed)
        check("RBAC kasir denied owner-only backup", kasir_denied)
        if owner_auth.ok and owner_auth.session_token:
            auth.revoke_session(str(db_path), owner_auth.session_token)
        if kasir_auth.ok and kasir_auth.session_token:
            auth.revoke_session(str(db_path), kasir_auth.session_token)
        report["auth"] = {
            "owner_login": bool(owner_auth.ok),
            "kasir_login": bool(kasir_auth.ok),
            "wrong_password_rejected": not wrong_auth.ok,
            "rbac_owner_report": owner_allowed,
            "rbac_kasir_backup_denied": kasir_denied,
        }

        report["record_counts"] = counts
        report["errors"] = errors
        report["ok"] = not errors

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nIntegrity report written: {out_path}")
    print(f"Overall: {'PASS' if report['ok'] else 'FAIL'}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
