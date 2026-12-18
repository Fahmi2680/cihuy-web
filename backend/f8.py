"""F8: product photos and PDF financial report export.

Product photos use the existing ``catalog.photo_ref`` column (schema v7) and a
separate ``product_photos/`` directory. QRIS evidence remains under ``photos/``
and ``qr_payment_evidence``; authorization and storage paths are intentionally
separate.

PDF export calls ``f6.financial_report`` for every number. This module only
renders the already-verified report object; it does not recalculate formulas.
"""

from __future__ import annotations

import io
import json
import os
import re
import hashlib
import sqlite3
import uuid
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from . import f6
from .database import connect_validated

APPROVED_BRANCH = "PLAJU"
ROLE_OWNER = "owner"
ROLE_KASIR = "kasir"
JAKARTA = timezone(timedelta(hours=7))
MAX_PRODUCT_PHOTO_BYTES = 5 * 1024 * 1024
MAX_PRODUCT_DIMENSION = 2048
PRODUCT_PHOTO_DIR = "product_photos"
PRODUCT_PHOTO_REF_RE = re.compile(
    r"^product_photos/[A-Za-z0-9_-]+\.(?:jpg|png|webp)$"
)
PRODUCT_PHOTO_MAGIC = {
    "image/jpeg": (b"\xff\xd8\xff", ".jpg"),
    "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
    "image/webp": (b"RIFF", ".webp"),
}
_PRODUCT_PHOTO_CONTENT_TYPE = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

try:
    from PIL import Image, UnidentifiedImageError
except ImportError as exc:  # pragma: no cover - deployment dependency
    Image = None  # type: ignore[assignment]
    UnidentifiedImageError = Exception  # type: ignore[assignment,misc]


class F8Error(f6.F6Error):
    pass


def _jakarta_now() -> datetime:
    return datetime.now(JAKARTA)


def _clean_id(value: Any, name: str = "catalog_id") -> int:
    if isinstance(value, bool):
        raise F8Error(400, "INVALID_PARAMETER", f"{name} harus bilangan bulat")
    if isinstance(value, int):
        catalog_id = value
    elif isinstance(value, str) and value.strip().isdigit():
        catalog_id = int(value.strip())
    else:
        raise F8Error(400, "INVALID_PARAMETER", f"{name} harus bilangan bulat")
    if catalog_id <= 0:
        raise F8Error(400, "INVALID_PARAMETER", f"{name} harus lebih dari nol")
    return catalog_id


def _product_photo_root(db_path: str | Path) -> Path:
    return (Path(db_path).parent / PRODUCT_PHOTO_DIR).resolve()


def _product_photo_path(db_path: str | Path, photo_ref: str) -> Path:
    if not PRODUCT_PHOTO_REF_RE.fullmatch(photo_ref):
        raise F8Error(404, "NOT_FOUND", "Foto produk tidak ditemukan")
    root = _product_photo_root(db_path)
    filename = photo_ref.split("/", 1)[1]
    target = (root / filename).resolve()
    if target.parent != root or target.is_symlink() or not target.is_file():
        raise F8Error(404, "NOT_FOUND", "Foto produk tidak ditemukan")
    return target


def _content_type_for_name(filename: str) -> str | None:
    suffix = Path(filename).suffix.lower()
    return _PRODUCT_PHOTO_CONTENT_TYPE.get(suffix)


def _image_dimensions(data: bytes) -> tuple[int, int, str]:
    if Image is None:  # pragma: no cover
        raise F8Error(503, "DEPENDENCY_MISSING", "Pillow tidak tersedia")
    try:
        with Image.open(io.BytesIO(data)) as image:
            fmt = image.format or ""
            width, height = image.size
            if width <= 0 or height <= 0:
                raise UnidentifiedImageError("Invalid image dimensions")
            if width > MAX_PRODUCT_DIMENSION or height > MAX_PRODUCT_DIMENSION:
                raise F8Error(
                    415,
                    "IMAGE_TOO_LARGE",
                    f"Dimensi gambar maksimum {MAX_PRODUCT_DIMENSION} x {MAX_PRODUCT_DIMENSION}",
                )
            if width * height > MAX_PRODUCT_DIMENSION * MAX_PRODUCT_DIMENSION:
                raise F8Error(
                    415,
                    "IMAGE_TOO_LARGE",
                    f"Dimensi gambar maksimum {MAX_PRODUCT_DIMENSION} x {MAX_PRODUCT_DIMENSION}",
                )
            image.load()
    except F8Error:
        raise
    except Exception as exc:
        raise F8Error(415, "INVALID_IMAGE", "File gambar rusak atau tidak valid") from exc
    return width, height, fmt


def _validate_product_photo(data: bytes, content_type: str | None) -> tuple[str, str]:
    if not data:
        raise F8Error(400, "INVALID_PARAMETER", "File foto wajib diisi")
    if len(data) > MAX_PRODUCT_PHOTO_BYTES:
        raise F8Error(413, "FILE_TOO_LARGE", "Ukuran file foto maksimum 5 MB")
    content_type = (content_type or "").split(";", 1)[0].strip().lower()
    if content_type == "image/jpg":
        content_type = "image/jpeg"
    if content_type == "image/pjpeg":
        content_type = "image/jpeg"
    spec = PRODUCT_PHOTO_MAGIC.get(content_type)
    if spec is None:
        raise F8Error(415, "UNSUPPORTED_FILE_TYPE", "Foto harus JPEG, PNG, atau WebP")
    magic, extension = spec
    if not data.startswith(magic):
        raise F8Error(415, "UNSUPPORTED_FILE_TYPE", "Isi file tidak sesuai tipe yang dilaporkan")
    if content_type == "image/jpeg":
        # JPEG EOI marker; trailing metadata may follow, so check the last
        # non-whitespace bytes rather than requiring an exact tail.
        if not data.rstrip(b"\x00\r\n ").endswith(b"\xff\xd9"):
            raise F8Error(415, "INVALID_IMAGE", "File JPEG rusak atau tidak valid")
    width, height, fmt = _image_dimensions(data)
    expected_format = {
        "image/jpeg": "JPEG",
        "image/png": "PNG",
        "image/webp": "WEBP",
    }[content_type]
    if fmt != expected_format:
        raise F8Error(415, "UNSUPPORTED_FILE_TYPE", "Isi file tidak sesuai tipe yang dilaporkan")
    return content_type, extension


def _write_product_photo(photos_dir: Path, data: bytes, extension: str) -> Path:
    photos_dir.mkdir(parents=True, exist_ok=True)
    target = photos_dir / f"{uuid.uuid4().hex}{extension}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(target, flags, 0o600)
    except FileExistsError as exc:
        raise F8Error(500, "PHOTO_COLLISION", "Gagal membuat foto; coba lagi") from exc
    try:
        view = memoryview(data)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise OSError("Tulis file foto gagal")
            view = view[written:]
        os.fsync(fd)
    except Exception:
        try:
            os.close(fd)
        finally:
            target.unlink(missing_ok=True)
        raise
    else:
        os.close(fd)
    return target


def _unlink_quietly(path: Path | None) -> None:
    if path is None:
        return
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        # An unreferenced file is not reachable through the DB-backed endpoint.
        # Leave it for a later cleanup rather than failing an already committed
        # replacement/deletion.
        pass


def _catalog_photo_row(db: sqlite3.Connection, catalog_id: int) -> sqlite3.Row | None:
    return db.execute(
        "select id,photo_ref,is_internal from catalog where id=?",
        (catalog_id,),
    ).fetchone()


def product_photo_upload(
    db_path: str,
    ctx: dict[str, str],
    handler: Any,
    *,
    replace: bool | None = None,
) -> dict[str, Any]:
    if ctx["role"] != ROLE_OWNER:
        raise PermissionError("Akses ditolak; hanya owner yang berwenang")
    # f6._PHOTO_LOCK serializes product writes with QRIS uploads and backups.
    with f6._PHOTO_LOCK:
        return _product_photo_upload_locked(db_path, ctx, handler, replace=replace)


def _product_photo_upload_locked(
    db_path: str,
    ctx: dict[str, str],
    handler: Any,
    *,
    replace: bool | None = None,
) -> dict[str, Any]:
    fields, _filename, data, part_content_type = f6._parse_multipart(
        handler, MAX_PRODUCT_PHOTO_BYTES + 65536
    )
    if data is None:
        raise F8Error(400, "INVALID_PARAMETER", "File foto wajib diunggah")
    if replace is None:
        replace = str(fields.get("replace", "")).strip().lower() in {
            "1", "true", "yes", "y",
        }
    catalog_id = _clean_id(fields.get("catalog_id"))
    content_type, extension = _validate_product_photo(data, part_content_type)
    sha256 = f6.hashlib.sha256(data).hexdigest()
    photos_dir = _product_photo_root(db_path)
    target = _write_product_photo(photos_dir, data, extension)
    photo_ref = f"{PRODUCT_PHOTO_DIR}/{target.name}"

    try:
        with closing(sqlite3.connect(db_path)) as db:
            db.row_factory = sqlite3.Row
            row = _catalog_photo_row(db, catalog_id)
            if row is None:
                raise F8Error(404, "NOT_FOUND", "Produk tidak ditemukan")
            if int(row["is_internal"] or 0) != 0:
                raise F8Error(400, "INTERNAL_PRODUCT", "Produk internal tidak dapat diunggah foto")
            old_ref = row["photo_ref"]
            if old_ref and not replace:
                raise F8Error(409, "FOTO_EXISTS", "Produk sudah memiliki foto; gunakan ganti")
            if replace and not old_ref:
                raise F8Error(409, "FOTO_NOT_FOUND", "Produk belum memiliki foto; gunakan unggah")
            db.execute("BEGIN IMMEDIATE")
            try:
                if replace:
                    cur = db.execute(
                        "update catalog set photo_ref=? where id=? and photo_ref is ?",
                        (photo_ref, catalog_id, old_ref),
                    )
                else:
                    cur = db.execute(
                        "update catalog set photo_ref=? where id=? and photo_ref is null",
                        (photo_ref, catalog_id),
                    )
                if cur.rowcount != 1:
                    raise F8Error(409, "CONFLICT", "Produk berubah; muat ulang dan coba lagi")
                db.commit()
            except Exception:
                db.rollback()
                _unlink_quietly(target)
                raise
    except Exception:
        _unlink_quietly(target)
        raise
    if old_ref and old_ref != photo_ref:
        _unlink_quietly(_product_photo_path(db_path, old_ref))
    return {
        "ok": True,
        "catalog_id": catalog_id,
        "photo_ref": photo_ref,
        "replaced_photo_ref": old_ref if replace else None,
        "original_name": _filename or "foto-produk",
        "content_type": content_type,
        "size_bytes": len(data),
        "sha256": sha256,
        "download_url": f"/api/catalog-photo/{photo_ref}",
    }


def product_photo_delete(db_path: str, ctx: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    if ctx["role"] != ROLE_OWNER:
        raise PermissionError("Akses ditolak; hanya owner yang berwenang")
    catalog_id = body.get("catalog_id")
    photo_ref = body.get("photo_ref")
    if catalog_id is not None and photo_ref is not None:
        raise F8Error(400, "INVALID_PARAMETER", "Kirim catalog_id atau photo_ref, bukan keduanya")
    with f6._PHOTO_LOCK:
        return _product_photo_delete_locked(db_path, ctx, catalog_id, photo_ref)


def _product_photo_delete_locked(
    db_path: str,
    ctx: dict[str, str],
    catalog_id: Any,
    photo_ref: Any,
) -> dict[str, Any]:
    with closing(sqlite3.connect(db_path)) as db:
        db.row_factory = sqlite3.Row
        if photo_ref is not None:
            if not isinstance(photo_ref, str):
                raise F8Error(400, "INVALID_PARAMETER", "photo_ref tidak valid")
            row = db.execute(
                "select id,photo_ref,is_internal from catalog where photo_ref=?",
                (photo_ref,),
            ).fetchone()
        else:
            cid = _clean_id(catalog_id)
            row = _catalog_photo_row(db, cid)
        if row is None:
            raise F8Error(404, "NOT_FOUND", "Produk atau foto tidak ditemukan")
        if int(row["is_internal"] or 0) != 0:
            raise F8Error(400, "INTERNAL_PRODUCT", "Produk internal tidak dapat dihapus fotonya")
        old_ref = row["photo_ref"]
        if not old_ref:
            return {
                "ok": True,
                "catalog_id": int(row["id"]),
                "photo_ref": None,
                "deleted": False,
                "deleted_photo_ref": None,
            }
        db.execute("BEGIN IMMEDIATE")
        try:
            cur = db.execute(
                "update catalog set photo_ref=null where id=? and photo_ref is ?",
                (int(row["id"]), old_ref),
            )
            if cur.rowcount != 1:
                raise F8Error(409, "CONFLICT", "Foto produk berubah; muat ulang dan coba lagi")
            db.commit()
        except Exception:
            db.rollback()
            raise
    _unlink_quietly(_product_photo_path(db_path, old_ref))
    return {
        "ok": True,
        "catalog_id": int(row["id"]),
        "photo_ref": None,
        "deleted": True,
        "deleted_photo_ref": old_ref,
    }


def product_photo_download(
    db_path: str,
    ctx: dict[str, str],
    photo_ref: str,
) -> tuple[str, bytes, dict[str, str]]:
    if not PRODUCT_PHOTO_REF_RE.fullmatch(photo_ref):
        raise F8Error(404, "NOT_FOUND", "Foto produk tidak ditemukan")
    with closing(sqlite3.connect(db_path)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            "select id,is_internal from catalog where photo_ref=?",
            (photo_ref,),
        ).fetchone()
        if row is None:
            raise F8Error(404, "NOT_FOUND", "Foto produk tidak ditemukan")
        if ctx["role"] == ROLE_KASIR and int(row["is_internal"] or 0) != 0:
            raise F8Error(404, "NOT_FOUND", "Foto produk tidak ditemukan")
        path = _product_photo_path(db_path, photo_ref)
        data = path.read_bytes()
    content_type = _content_type_for_name(path.name)
    if content_type is None:
        raise F8Error(404, "NOT_FOUND", "Foto produk tidak ditemukan")
    if not data.startswith(PRODUCT_PHOTO_MAGIC[content_type][0]):
        raise F8Error(404, "NOT_FOUND", "Foto produk tidak valid")
    headers = {
        "Content-Type": content_type,
        "Content-Length": str(len(data)),
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'inline; filename="product-{Path(photo_ref).stem}{Path(photo_ref).suffix}"',
    }
    return content_type, data, headers


# ---------------------------------------------------------------------------
# PDF export
# ---------------------------------------------------------------------------


def _pdf_escape(value: Any) -> str:
    text = "" if value is None else str(value)
    return xml_escape(text, {'"': "&quot;", "'": "&apos;"})


def _format_rupiah(value: int | float | None) -> str:
    if value is None:
        return "Rp0"
    number = int(value)
    return f"{'-' if number < 0 else ''}Rp{abs(number):,}".replace(",", ".")

def _format_number(value: int | float | None) -> str:
    if value is None:
        return "0"
    return f"{int(value):,}".replace(",", ".")

def _format_date(value: str | None) -> str:
    if not value:
        return "-"
    try:
        parsed = date.fromisoformat(value[:10])
    except ValueError:
        return value
    days = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
    months = [
        "Januari", "Februari", "Maret", "April", "Mei", "Juni",
        "Juli", "Agustus", "September", "Oktober", "November", "Desember",
    ]
    return f"{days[parsed.weekday()]} {parsed.day:02d} {months[parsed.month - 1]} {parsed.year}"

def _period_label(period: str | None) -> str:
    if not period:
        return "-"
    try:
        parsed = date.fromisoformat(f"{period}-01")
    except ValueError:
        return period
    return f"{_month_name(parsed.month)} {parsed.year}"

def _month_name(month: int) -> str:
    return [
        "Januari", "Februari", "Maret", "April", "Mei", "Juni",
        "Juli", "Agustus", "September", "Oktober", "November", "Desember",
    ][month - 1]

def _print_timestamp() -> str:
    now = _jakarta_now()
    return (
        f"{now.day:02d} {_month_name(now.month)} {now.year}, "
        f"{now.hour:02d}:{now.minute:02d} WIB"
    )


def _pdf_report_data(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "branch_id": report.get("branch_id", APPROVED_BRANCH),
        "date": report.get("date"),
        "period": report.get("period"),
        "shift_id": report.get("shift_id"),
        "gross_sales": int(report.get("gross_sales") or 0),
        "tunai": int(report.get("tunai") or 0),
        "qr": int(report.get("qr") or 0),
        "refund_total": int(report.get("refund_total") or 0),
        "net_sales": int(report.get("net_sales") or 0),
        "total": int(report.get("total") or 0),
        "transaction_count": int(report.get("transaction_count") or 0),
        "item_count": int(report.get("item_count") or 0),
        "correction_count": int(report.get("correction_count") or 0),
        "stock_adjustment_units": int(report.get("stock_adjustment_units") or 0),
        "pending_discrepancy_count": int(report.get("pending_discrepancy_count") or 0),
        "items": report.get("items") or [],
        "refunds": report.get("refunds") or [],
        "stock_adjustments": report.get("stock_adjustments") or [],
        "attribution_policy": report.get("attribution_policy", ""),
    }


def _pdf_styles():
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm

    base = getSampleStyleSheet()
    return {
        "A4": A4,
        "margin": 16 * mm,
        "title": ParagraphStyle(
            "F8Title", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=17, leading=21, alignment=TA_CENTER, spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "F8Subtitle", parent=base["Normal"], fontName="Helvetica",
            fontSize=9.5, leading=12, alignment=TA_CENTER, textColor=colors.HexColor("#444444"),
        ),
        "h2": ParagraphStyle(
            "F8H2", parent=base["Heading2"], fontName="Helvetica-Bold",
            fontSize=12.5, leading=15, spaceBefore=10, spaceAfter=5,
        ),
        "body": ParagraphStyle(
            "F8Body", parent=base["BodyText"], fontName="Helvetica",
            fontSize=8.6, leading=11,
        ),
        "small": ParagraphStyle(
            "F8Small", parent=base["BodyText"], fontName="Helvetica",
            fontSize=7.4, leading=9.5, textColor=colors.HexColor("#444444"),
        ),
        "cell": ParagraphStyle(
            "F8Cell", parent=base["BodyText"], fontName="Helvetica",
            fontSize=7.8, leading=9.6,
        ),
        "cell_bold": ParagraphStyle(
            "F8CellBold", parent=base["BodyText"], fontName="Helvetica-Bold",
            fontSize=7.8, leading=9.6,
        ),
        "cell_right": ParagraphStyle(
            "F8CellRight", parent=base["BodyText"], fontName="Helvetica",
            fontSize=7.8, leading=9.6, alignment=2,
        ),
        "cell_center": ParagraphStyle(
            "F8CellCenter", parent=base["BodyText"], fontName="Helvetica",
            fontSize=7.8, leading=9.6, alignment=1,
        ),
    }


def _pdf_table(data: list[list[Any]], col_widths, styles: dict[str, Any], header: bool = True) -> Any:
    from reportlab.lib import colors
    from reportlab.platypus import Paragraph, Table, TableStyle

    rows: list[list[Any]] = []
    for row_index, row in enumerate(data):
        rendered: list[Any] = []
        for col_index, value in enumerate(row):
            if isinstance(value, str):
                if header and row_index == 0:
                    style = styles["cell_bold"]
                elif col_index >= len(row) - 2:
                    style = styles["cell_right"]
                else:
                    style = styles["cell"]
                rendered.append(Paragraph(_pdf_escape(value), style))
            else:
                rendered.append(value)
        rows.append(rendered)
    table = Table(rows, colWidths=col_widths, repeatRows=1 if header else 0, splitByRow=1)
    commands = [
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9ca3af")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        commands.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")))
    table.setStyle(TableStyle(commands))
    return table


def _pdf_story(report: dict[str, Any], styles: dict[str, Any]) -> list[Any]:
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, Spacer, Table, TableStyle

    data = _pdf_report_data(report)
    story: list[Any] = [
        Paragraph("Dimsum Mentai Cihuy", styles["title"]),
        Paragraph("Laporan Keuangan Harian/Bulanan", styles["subtitle"]),
        Paragraph(
            f"Cabang: PLAJU &nbsp;&nbsp;|&nbsp;&nbsp; Periode: {_period_label(data['period'])}"
            + (f" &nbsp;|&nbsp; Tanggal: {_format_date(data['date'])}" if data["date"] else "")
            + (f" &nbsp;|&nbsp; Shift: #{data['shift_id']}" if data["shift_id"] is not None else ""),
            styles["subtitle"],
        ),
        Paragraph(f"Tanggal cetak: {_print_timestamp()}", styles["small"]),
        Spacer(1, 6 * mm),
    ]

    summary = [
        ["Uraian", "Nilai"],
        ["Penjualan bruto", _format_rupiah(data["gross_sales"])],
        ["Tunai", _format_rupiah(data["tunai"])],
        ["QRIS", _format_rupiah(data["qr"])],
        ["Refund", _format_rupiah(data["refund_total"])],
        ["Penjualan bersih (net)", _format_rupiah(data["net_sales"])],
        ["Jumlah transaksi", _format_number(data["transaction_count"])],
        ["Jumlah item", _format_number(data["item_count"])],
        ["Jumlah koreksi", _format_number(data["correction_count"])],
        ["Penyesuaian stok (unit)", _format_number(data["stock_adjustment_units"])],
        ["Pending discrepancy", _format_number(data["pending_discrepancy_count"])],
    ]
    summary_table = _pdf_table(summary, [120 * mm, 60 * mm], styles, header=True)
    story.append(Paragraph("Ringkasan", styles["h2"]))
    story.append(summary_table)
    story.append(Spacer(1, 5 * mm))

    story.append(Paragraph("Rincian produk", styles["h2"]))
    if not data["items"]:
        story.append(Paragraph("Data kosong untuk periode dan filter ini.", styles["body"]))
    else:
        rows = [["Produk", "Qty", "Subtotal"]]
        for item in data["items"]:
            rows.append([
                str(item.get("historical_name") or f"Produk #{item.get('catalog_id')}"),
                _format_number(item.get("quantity")),
                _format_rupiah(int(item.get("subtotal") or 0)),
            ])
        story.append(_pdf_table(rows, [112 * mm, 24 * mm, 44 * mm], styles, header=True))
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(
            f"Total item: {_format_number(data['item_count'])} • Total nominal rincian: "
            f"{_format_rupiah(sum(int(item.get('subtotal') or 0) for item in data['items']))}",
            styles["small"],
        ))

    if data["refunds"] or data["stock_adjustments"]:
        story.append(PageBreak())
        story.append(Paragraph("Refund, koreksi, dan penyesuaian stok", styles["h2"]))
        rows = [["Koreksi", "Transaksi asal", "Jenis", "Qty", "Nominal", "Alasan"]]
        for item in data["refunds"] + data["stock_adjustments"]:
            rows.append([
                f"#{item.get('correction_id')}",
                str(item.get("sale_id") or item.get("reference_id") or "-"),
                str(item.get("refund_method") or "-"),
                _format_number(item.get("qty")),
                _format_rupiah(int(item.get("refund_amount") or 0)),
                str(item.get("reason") or "-"),
            ])
        story.append(_pdf_table(rows, [18 * mm, 34 * mm, 32 * mm, 16 * mm, 30 * mm, 86 * mm], styles, header=True))
        if data.get("attribution_policy"):
            story.append(Spacer(1, 3 * mm))
            story.append(Paragraph(str(data["attribution_policy"]), styles["small"]))

    return story


def _pdf_page(canvas, doc: Any) -> None:
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    width, height = doc.pagesize
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.HexColor("#555555"))
    canvas.drawString(16 * mm, 10 * mm, "Dimsum Mentai Cihuy — Cabang PLAJU")
    canvas.drawRightString(width - 16 * mm, 10 * mm, f"Halaman {doc.page}")
    canvas.restoreState()


def export_report_pdf(db_path: str, ctx: dict[str, str], body: dict[str, Any]) -> bytes:
    """Render an owner F6 report to a single PDF without changing JSON."""
    if ctx["role"] != ROLE_OWNER:
        raise PermissionError("Akses ditolak; hanya owner yang berwenang")
    unknown = body.keys() - {"date", "period", "shift_id", "branch_id"}
    if unknown:
        raise F8Error(400, "INVALID_PARAMETER", "Parameter laporan tidak dikenal")
    filters = {k: v for k, v in body.items() if k in ("date", "period", "shift_id", "branch_id")}
    with closing(connect_validated(db_path)) as db:
        result = f6.financial_report(db, ctx, filters)
    report = result["report"]

    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate
    except ImportError as exc:  # pragma: no cover - deployment dependency
        raise F8Error(503, "DEPENDENCY_MISSING", "Generator PDF lokal belum terpasang") from exc

    buffer = io.BytesIO()
    styles = _pdf_styles()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=styles["margin"],
        rightMargin=styles["margin"],
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title="Dimsum Cihuy Laporan Keuangan",
        author="Dimsum Mentai Cihuy",
        subject="Laporan harian/bulanan PLAJU",
    )
    doc.build(_pdf_story(report, styles), onFirstPage=_pdf_page, onLaterPages=_pdf_page)
    return buffer.getvalue()