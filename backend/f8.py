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
    if catalog_id < 0:
        raise F8Error(400, "INVALID_PARAMETER", f"{name} harus bilangan bulat tidak negatif")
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
        "charts": report.get("charts") or {},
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
            fontSize=16, leading=20, alignment=TA_LEFT, spaceAfter=2,
            textColor=colors.HexColor("#C0000A"),
        ),
        "subtitle": ParagraphStyle(
            "F8Subtitle", parent=base["Normal"], fontName="Helvetica",
            fontSize=8.8, leading=11.5, alignment=TA_LEFT, textColor=colors.HexColor("#444444"),
        ),
        "kpi": ParagraphStyle(
            "F8Kpi", parent=base["Normal"], fontName="Helvetica",
            fontSize=7, leading=10,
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


def _pdf_table(data: list[list[Any]], col_widths, styles: dict[str, Any], header: bool = True, right_cols: set[int] | None = None) -> Any:
    from reportlab.lib import colors
    from reportlab.platypus import Paragraph, Table, TableStyle

    rows: list[list[Any]] = []
    for row_index, row in enumerate(data):
        rendered: list[Any] = []
        for col_index, value in enumerate(row):
            if isinstance(value, str):
                if header and row_index == 0:
                    style = styles["cell_bold"]
                elif (col_index in right_cols) if right_cols is not None else (col_index >= len(row) - 2):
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


def _short_rupiah(value: float) -> str:
    absolute = abs(float(value))
    prefix = "-" if value < 0 else ""
    if absolute >= 1_000_000_000:
        return f"{prefix}Rp{absolute / 1_000_000_000:.1f}".replace(".", ",") + " M"
    if absolute >= 1_000_000:
        return f"{prefix}Rp{absolute / 1_000_000:.1f}".replace(".", ",") + " jt"
    if absolute >= 1_000:
        return f"{prefix}Rp{absolute / 1_000:.0f} rb"
    return f"{prefix}Rp{absolute:.0f}"


def _nice_chart_max(value: float) -> float:
    if value <= 0:
        return 1.0
    exponent = 0
    scaled = float(value)
    while scaled >= 10:
        scaled /= 10
        exponent += 1
    nice = 1 if scaled <= 1 else 2 if scaled <= 2 else 5 if scaled <= 5 else 10
    return nice * (10 ** exponent)


def _chart_legend(drawing: Any, x: float, y: float, items: list[tuple[str, str]], *,
                  font_size: float = 6.5) -> None:
    from reportlab.graphics.shapes import Rect, String
    from reportlab.lib import colors
    for index, (label, color) in enumerate(items):
        xx = x + index * 22 * 2.83465
        drawing.add(Rect(xx, y, 4.5, 4.5, fillColor=colors.HexColor(color), strokeColor=None))
        drawing.add(String(xx + 6, y, label, fontName="Helvetica", fontSize=font_size,
                           fillColor=colors.HexColor("#444444")))


def _pdf_kpi_cards(data: dict[str, Any], styles: dict[str, Any]) -> Any:
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table, TableStyle

    def card(label: str, value: str, color: str) -> Paragraph:
        markup = (
            f'<font size="6.8" color="#52525B">{label}</font><br/>'
            f'<font size="11.5" color="{color}"><b>{value}</b></font>'
        )
        return Paragraph(markup, styles["kpi"])

    cards = [
        [card("Penjualan bruto", _format_rupiah(data["gross_sales"]), "#C0000A"),
         card("Penjualan bersih (net)", _format_rupiah(data["net_sales"]), "#15803D"),
         card("Jumlah transaksi", _format_number(data["transaction_count"]), "#18181B")],
        [card("Tunai", _format_rupiah(data["tunai"]), "#C0000A"),
         card("QRIS", _format_rupiah(data["qr"]), "#0369A1"),
         card("Refund", _format_rupiah(data["refund_total"]), "#B45309")],
    ]
    table = Table(cards, colWidths=[178 / 3 * mm, 178 / 3 * mm, 178 / 3 * mm], rowHeights=[16 * mm, 16 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8F9FA")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#E4E4E7")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E4E4E7")),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return table


def _pdf_chart_trend(charts: dict[str, Any]):
    from reportlab.graphics.shapes import Drawing, Line, PolyLine, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    width, height = 165 * mm, 58 * mm
    drawing = Drawing(width, height)
    timeline = charts.get("timeline") or []
    granularity = charts.get("granularity") or "hour"
    primary = colors.HexColor("#C0000A")
    success = colors.HexColor("#15803D")
    grid = colors.HexColor("#E4E4E7")
    muted = colors.HexColor("#52525B")
    text_color = colors.HexColor("#18181B")
    drawing.add(String(0, height - 9, "Grafik 1. Tren Penjualan (Bruto vs Net)", fontName="Helvetica-Bold", fontSize=8.5, fillColor=text_color))
    no_refund = all(int(p.get("refund") or 0) == 0 for p in timeline)
    subtitle = f"Agregasi per {'jam' if granularity == 'hour' else 'hari'} • WIB"
    if no_refund and timeline:
        subtitle += " • Bruto = Net (refund 0)"
    drawing.add(String(0, height - 18, subtitle, fontName="Helvetica", fontSize=6.5, fillColor=muted))
    _chart_legend(drawing, 118 * mm, height - 13, [("Bruto", "#C0000A"), ("Net", "#15803D")], font_size=6.5)
    left, right, top, bottom = 42 * mm, width - 8 * mm, height - 27 * mm, 15 * mm
    plot_w, plot_h = right - left, top - bottom
    y_max = _nice_chart_max(max([1] + [max(p.get("gross", 0), p.get("net", 0)) for p in timeline]))
    for step_index in range(5):
        fraction = step_index / 4
        yy = bottom + fraction * plot_h
        drawing.add(Line(left, yy, right, yy, strokeColor=grid, strokeWidth=0.5))
        drawing.add(String(left - 2 * mm, yy - 2, _short_rupiah(y_max * fraction), fontName="Helvetica", fontSize=5.8, fillColor=muted, textAnchor="end"))
    drawing.add(Line(left, bottom, left, top, strokeColor=muted, strokeWidth=0.6))
    drawing.add(Line(left, bottom, right, bottom, strokeColor=muted, strokeWidth=0.6))
    if not timeline:
        drawing.add(String(left + plot_w / 2, bottom + plot_h / 2, "Tidak ada transaksi", fontName="Helvetica", fontSize=8, fillColor=muted, textAnchor="middle"))
        return drawing
    count = len(timeline)
    step = max(1, (count + 7) // 8)
    points_gross = []
    points_net = []
    for index, point in enumerate(timeline):
        xx = left + (index / (count - 1) * plot_w if count > 1 else plot_w / 2)
        gross_y = bottom + (int(point.get("gross", 0)) / y_max) * plot_h
        net_y = bottom + (int(point.get("net", 0)) / y_max) * plot_h
        points_gross.append((xx, gross_y))
        points_net.append((xx, net_y))
        if index % step == 0:
            drawing.add(String(xx, bottom - 8, str(point.get("label", "")), fontName="Helvetica", fontSize=5.8, fillColor=muted, textAnchor="middle"))
    if len(points_gross) > 1:
        drawing.add(PolyLine(points_gross, strokeColor=primary, strokeWidth=1.4, strokeLineJoin=1))
        drawing.add(PolyLine(points_net, strokeColor=success, strokeWidth=1.4, strokeLineJoin=1))
    else:
        drawing.add(PolyLine(points_gross + points_gross, strokeColor=primary, strokeWidth=1.4))
        drawing.add(PolyLine(points_net + points_net, strokeColor=success, strokeWidth=1.4))
    if max([p.get("gross", 0) for p in timeline] + [0]) == 0:
        drawing.add(String(left + plot_w / 2, bottom + plot_h / 2, "Tidak ada transaksi", fontName="Helvetica", fontSize=7, fillColor=muted, textAnchor="middle"))
    return drawing


def _pdf_chart_gross_net(charts: dict[str, Any]):
    from reportlab.graphics.shapes import Drawing, Line, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    width, height = 84 * mm, 55 * mm
    drawing = Drawing(width, height)
    gross = int((charts.get("gross_vs_net") or {}).get("gross") or 0)
    net = int((charts.get("gross_vs_net") or {}).get("net") or 0)
    primary = colors.HexColor("#C0000A")
    success = colors.HexColor("#15803D")
    grid = colors.HexColor("#E4E4E7")
    muted = colors.HexColor("#52525B")
    text_color = colors.HexColor("#18181B")
    drawing.add(String(0, height - 9, "Grafik 2. Bruto vs Net", fontName="Helvetica-Bold", fontSize=8.5, fillColor=text_color))
    _chart_legend(drawing, 44 * mm, height - 13, [("Bruto", "#C0000A"), ("Net", "#15803D")], font_size=6)
    left, right, top, bottom = 28 * mm, width - 5 * mm, height - 24 * mm, 12 * mm
    plot_w, plot_h = right - left, top - bottom
    y_max = _nice_chart_max(max(1, gross, net))
    for step_index in range(3):
        yy = bottom + (step_index / 2) * plot_h
        drawing.add(Line(left, yy, right, yy, strokeColor=grid, strokeWidth=0.5))
        drawing.add(String(left - 1.5 * mm, yy - 2, _short_rupiah(y_max * step_index / 2), fontName="Helvetica", fontSize=5.5, fillColor=muted, textAnchor="end"))
    drawing.add(Line(left, bottom, left, top, strokeColor=muted, strokeWidth=0.6))
    bars = [("Bruto", gross, primary), ("Net", net, success)]
    bar_w = 16 * mm
    for index, (label, value, color) in enumerate(bars):
        cx = left + plot_w * (0.3 + index * 0.4)
        bar_h = (value / y_max) * plot_h if y_max else 0
        drawing.add(Rect(cx - bar_w / 2, bottom, bar_w, max(bar_h, 0.8), fillColor=color, strokeColor=None))
        drawing.add(String(cx, bottom + max(bar_h, 0.8) + 2.5, _short_rupiah(value), fontName="Helvetica", fontSize=6, fillColor=text_color, textAnchor="middle"))
        drawing.add(String(cx, bottom - 8, label, fontName="Helvetica", fontSize=6.5, fillColor=muted, textAnchor="middle"))
    return drawing


def _pdf_chart_payment(charts: dict[str, Any]):
    from reportlab.graphics.shapes import Circle, Drawing, Rect, String, Wedge
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    width, height = 84 * mm, 55 * mm
    drawing = Drawing(width, height)
    composition = charts.get("payment_composition") or {}
    tunai = max(0, int(composition.get("tunai") or 0))
    qr = max(0, int(composition.get("qr") or 0))
    total = tunai + qr
    primary = colors.HexColor("#C0000A")
    info = colors.HexColor("#0369A1")
    muted = colors.HexColor("#52525B")
    text_color = colors.HexColor("#18181B")
    drawing.add(String(0, height - 9, "Grafik 3. Komposisi Pembayaran", fontName="Helvetica-Bold", fontSize=8.5, fillColor=text_color))
    cx, cy, radius = 29 * mm, 24 * mm, 18 * mm
    if total <= 0:
        drawing.add(Circle(cx, cy, radius, fillColor=None, strokeColor=colors.HexColor("#E4E4E7"), strokeWidth=7))
        drawing.add(String(cx, cy - 2, "Rp0", fontName="Helvetica-Bold", fontSize=8, fillColor=text_color, textAnchor="middle"))
    else:
        cash_angle = (tunai / total) * 360
        if cash_angle > 0:
            drawing.add(Wedge(cx, cy, radius, 0, cash_angle, fillColor=primary, strokeColor=colors.white, strokeWidth=1))
        if cash_angle < 360:
            drawing.add(Wedge(cx, cy, radius, cash_angle, 360, fillColor=info, strokeColor=colors.white, strokeWidth=1))
        hole = radius * 0.56
        drawing.add(Circle(cx, cy, hole, fillColor=colors.white, strokeColor=colors.white, strokeWidth=1))
        drawing.add(String(cx, cy + 1.5, "Total", fontName="Helvetica", fontSize=5.8, fillColor=muted, textAnchor="middle"))
        drawing.add(String(cx, cy - 6, _short_rupiah(total), fontName="Helvetica-Bold", fontSize=6.5, fillColor=text_color, textAnchor="middle"))
    drawing.add(Rect(52 * mm, 29 * mm, 4.5, 4.5, fillColor=primary, strokeColor=None))
    drawing.add(String(58 * mm, 29 * mm, f"Tunai  {_short_rupiah(tunai)}", fontName="Helvetica", fontSize=6.3, fillColor=text_color))
    drawing.add(Rect(52 * mm, 21 * mm, 4.5, 4.5, fillColor=info, strokeColor=None))
    drawing.add(String(58 * mm, 21 * mm, f"QRIS  {_short_rupiah(qr)}", fontName="Helvetica", fontSize=6.3, fillColor=text_color))
    drawing.add(String(52 * mm, 12 * mm, "Tunai setelah kembalian;", fontName="Helvetica", fontSize=5.4, fillColor=muted))
    drawing.add(String(52 * mm, 7 * mm, "kombinasi dialokasikan.", fontName="Helvetica", fontSize=5.4, fillColor=muted))
    return drawing


def _pdf_chart_top_products(charts: dict[str, Any]):
    from reportlab.graphics.shapes import Drawing, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    products = (charts.get("top_products") or [])[:10]
    row_h = 4.6 * mm
    width = 165 * mm
    height = max(30 * mm, 20 * mm + max(1, len(products)) * row_h)
    drawing = Drawing(width, height)
    primary = colors.HexColor("#C0000A")
    muted = colors.HexColor("#52525B")
    text_color = colors.HexColor("#18181B")
    drawing.add(String(0, height - 9, "Grafik 4. Produk Terlaris (Top 10, nilai bruto)", fontName="Helvetica-Bold", fontSize=8.5, fillColor=text_color))
    drawing.add(String(0, height - 17, "Kuantitas bruto sebelum retur/koreksi • nilai penjualan historis", fontName="Helvetica", fontSize=6.3, fillColor=muted))
    if not products:
        drawing.add(String(10 * mm, height / 2, "Tidak ada data produk", fontName="Helvetica", fontSize=8, fillColor=muted))
        return drawing
    label_w = 47 * mm
    value_w = 26 * mm
    bar_max = width - label_w - value_w - 4 * mm
    max_value = max(1, max(int(p.get("subtotal") or 0) for p in products))
    y = height - 24 * mm
    for product in products:
        name = str(product.get("name") or f"Produk #{product.get('catalog_id')}")
        if len(name) > 30:
            name = name[:29] + "…"
        qty = int(product.get("quantity") or 0)
        subtotal = int(product.get("subtotal") or 0)
        bar_w = max(1.5, (subtotal / max_value) * bar_max)
        drawing.add(String(label_w - 2 * mm, y + 1.2 * mm, name, fontName="Helvetica", fontSize=6.3, fillColor=text_color, textAnchor="end"))
        drawing.add(Rect(label_w, y, bar_w, 3.4 * mm, fillColor=primary, strokeColor=None))
        drawing.add(String(label_w + bar_w + 2 * mm, y + 1.2 * mm, f"{_short_rupiah(subtotal)} • {qty}", fontName="Helvetica", fontSize=5.9, fillColor=muted))
        y -= row_h
    return drawing


def _pdf_chart_transactions(charts: dict[str, Any]):
    from reportlab.graphics.shapes import Drawing, Line, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    width, height = 165 * mm, 44 * mm
    drawing = Drawing(width, height)
    timeline = charts.get("timeline") or []
    muted = colors.HexColor("#52525B")
    grid = colors.HexColor("#E4E4E7")
    text_color = colors.HexColor("#18181B")
    bar_color = colors.HexColor("#71717A")
    drawing.add(String(0, height - 9, "Grafik 5. Jumlah Transaksi", fontName="Helvetica-Bold", fontSize=8.5, fillColor=text_color))
    drawing.add(String(42 * mm, height - 9, f"per {'jam' if charts.get('granularity') == 'hour' else 'hari'}", fontName="Helvetica", fontSize=6.3, fillColor=muted))
    left, right, top, bottom = 20 * mm, width - 5 * mm, height - 18 * mm, 10 * mm
    plot_w, plot_h = right - left, top - bottom
    if not timeline:
        drawing.add(String(left + plot_w / 2, bottom + plot_h / 2, "Tidak ada transaksi", fontName="Helvetica", fontSize=8, fillColor=muted, textAnchor="middle"))
        return drawing
    max_count = max(1, max(int(p.get("transactions") or 0) for p in timeline))
    tick_step = max(1, (max_count + 1) // 2)
    axis_max = tick_step * 2
    for step_index in range(3):
        yy = bottom + (step_index / 2) * plot_h
        drawing.add(Line(left, yy, right, yy, strokeColor=grid, strokeWidth=0.5))
        drawing.add(String(left - 1.5 * mm, yy - 2, str(step_index * tick_step), fontName="Helvetica", fontSize=5.5, fillColor=muted, textAnchor="end"))
    drawing.add(Line(left, bottom, left, top, strokeColor=muted, strokeWidth=0.6))
    slot = plot_w / len(timeline)
    bar_w = max(1.2, min(7 * mm, slot * 0.62))
    label_step = max(1, (len(timeline) + 11) // 12)
    for index, point in enumerate(timeline):
        count = int(point.get("transactions") or 0)
        bar_h = (count / axis_max) * plot_h
        xx = left + index * slot + (slot - bar_w) / 2
        if bar_h > 0:
            drawing.add(Rect(xx, bottom, bar_w, bar_h, fillColor=bar_color, strokeColor=None))
        if index % label_step == 0:
            drawing.add(String(xx + bar_w / 2, bottom - 7, str(point.get("label", "")), fontName="Helvetica", fontSize=5.4, fillColor=muted, textAnchor="middle"))
    return drawing


def _pdf_story(report: dict[str, Any], styles: dict[str, Any]) -> list[Any]:
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, Spacer, Table, TableStyle
    from reportlab.platypus.flowables import HRFlowable

    data = _pdf_report_data(report)
    period_text = _format_date(data["date"]) if data["date"] else _period_label(data["period"])
    report_kind = "Harian" if data["date"] else "Bulanan"
    report_title = f"Laporan Keuangan {report_kind}"
    if data["shift_id"] is not None:
        report_title += f" — Shift #{data['shift_id']}"
    title_block = [
        Paragraph("Dimsum Mentai Cihuy", styles["title"]),
        Paragraph(report_title, styles["subtitle"]),
        Paragraph(
            f"Filter aktif — Cabang: {data['branch_id']} &nbsp;|&nbsp; Periode: {period_text}"
            + (f" &nbsp;|&nbsp; Shift: #{data['shift_id']}" if data["shift_id"] is not None else ""),
            styles["subtitle"],
        ),
        Paragraph(f"Tanggal cetak: {_print_timestamp()}", styles["small"]),
    ]
    logo_path = Path(__file__).resolve().parents[1] / "frontend" / "src" / "assets" / "logo.jpg"
    story: list[Any] = []
    if logo_path.is_file():
        header = Table(
            [[Image(str(logo_path), width=16 * mm, height=16 * mm), title_block]],
            colWidths=[20 * mm, 158 * mm],
        )
        header.setStyle(TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(header)
    else:
        story.extend(title_block)
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor("#C0000A"), spaceBefore=3, spaceAfter=4))

    ops = [
        ["Operasional", "Nilai"],
        ["Jumlah item", _format_number(data["item_count"])],
        ["Jumlah koreksi", _format_number(data["correction_count"])],
        ["Penyesuaian stok (unit)", _format_number(data["stock_adjustment_units"])],
        ["Pending discrepancy", _format_number(data["pending_discrepancy_count"])],
    ]
    story.append(Paragraph("Ringkasan", styles["h2"]))
    story.append(_pdf_kpi_cards(data, styles))
    story.append(Spacer(1, 3 * mm))
    story.append(_pdf_table(ops, [120 * mm, 58 * mm], styles, header=True))
    story.append(Spacer(1, 5 * mm))

    charts = data.get("charts") or {}
    if data["transaction_count"] > 0 and charts.get("timeline"):
        story.append(Paragraph("Grafik laporan", styles["h2"]))
        story.append(_pdf_chart_trend(charts))
        story.append(Spacer(1, 3 * mm))
        pair = Table(
            [[_pdf_chart_gross_net(charts), _pdf_chart_payment(charts)]],
            colWidths=[89 * mm, 89 * mm],
        )
        pair.setStyle(TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(pair)
        story.append(Spacer(1, 3 * mm))
        story.append(_pdf_chart_top_products(charts))
        story.append(Spacer(1, 3 * mm))
        story.append(_pdf_chart_transactions(charts))
        story.append(Spacer(1, 4 * mm))
    else:
        story.append(Paragraph(
            "Grafik tidak tersedia karena tidak ada transaksi pada periode ini.",
            styles["small"],
        ))
        story.append(Spacer(1, 3 * mm))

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
        story.append(_pdf_table(rows, [108 * mm, 22 * mm, 48 * mm], styles, header=True))
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(
            f"Total item: {_format_number(data['item_count'])} • Total nominal rincian: "
            f"{_format_rupiah(sum(int(item.get('subtotal') or 0) for item in data['items']))}",
            styles["small"],
        ))

    if data["refunds"] or data["stock_adjustments"]:
        story.append(Spacer(1, 5 * mm))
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
        story.append(_pdf_table(rows, [16 * mm, 32 * mm, 26 * mm, 12 * mm, 26 * mm, 66 * mm], styles, header=True, right_cols={3, 4}))
        if data.get("attribution_policy"):
            story.append(Spacer(1, 3 * mm))
            story.append(Paragraph(str(data["attribution_policy"]), styles["small"]))

    return story


def _pdf_page(canvas, doc: Any) -> None:
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    width, height = doc.pagesize
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#C0000A"))
    canvas.setLineWidth(1.2)
    canvas.line(16 * mm, height - 12 * mm, width - 16 * mm, height - 12 * mm)
    canvas.setLineWidth(0.8)
    canvas.line(16 * mm, 14 * mm, width - 16 * mm, 14 * mm)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.HexColor("#444444"))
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