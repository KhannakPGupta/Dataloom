"""High-scale Excel (.xlsx), CSV, and JSON generators for Dataloom (supports 10,000+ rows & embedded thumbnails)."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import io
import ipaddress
import json
import re
import time
from datetime import datetime, timezone
from typing import Any, Callable, Literal
from urllib.parse import urlparse

import httpx
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.drawing.image import Image as OpenpyxlImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from PIL import Image as PILImage

from app.models.research import ColumnSchema, DatasetSchema, ExtractedRecord

ExportFormat = Literal["xlsx", "csv", "json"]

# Switch automatically to streaming write_only mode for large datasets (low RAM on free tier)
_STREAMING_ROW_THRESHOLD = 500
_MAX_EMBEDDED_IMAGES = 400
_THUMBNAIL_MAX_PX = 84
_IMAGE_FETCH_BUDGET_SECONDS = 22.0
_MAX_IMAGE_BYTES = 4 * 1024 * 1024
_WIDTH_SAMPLE_ROWS = 250

_IMAGE_COL_TOKENS = ("image", "photo", "thumbnail", "picture")
_IMG_COL_KEY = "__dataloom_image__"

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]+")
_URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)

# Reusable style singletons (avoids allocating tens of thousands of style objects)
_HEADER_FILL = PatternFill(start_color="1F2421", end_color="1F2421", fill_type="solid")
_HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_ZEBRA_FILL = PatternFill(start_color="F6F1E6", end_color="F6F1E6", fill_type="solid")
_BODY_FONT = Font(name="Calibri", size=11, color="1F2421")
_LINK_FONT = Font(name="Calibri", size=11, color="264E36", underline="single")
_SECTION_FONT = Font(name="Calibri", size=12, bold=True, color="1F2421")
_LABEL_FONT = Font(name="Calibri", size=11, bold=True, color="334155")
_THIN_BORDER = Border(
    left=Side(style="thin", color="D4CBB7"),
    right=Side(style="thin", color="D4CBB7"),
    top=Side(style="thin", color="D4CBB7"),
    bottom=Side(style="thin", color="D4CBB7"),
)

_HEADER_ALIGN = Alignment(horizontal="left", vertical="center", wrap_text=True)
_LINK_ALIGN = Alignment(horizontal="left", vertical="top", wrap_text=False)
_NUM_ALIGN = Alignment(horizontal="right", vertical="top")
_TEXT_ALIGN = Alignment(horizontal="left", vertical="top", wrap_text=True)


def sanitize_sheet_title(title: str) -> str:
    """Ensure worksheet titles obey Excel's 31-char limit and forbidden-char rules."""
    cleaned = _INVALID_SHEET_CHARS.sub(" ", title or "").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return (cleaned[:31].strip()) or "Results"


def build_default_filename(
    dataset_name: str,
    fmt: ExportFormat,
    custom_filename: str | None = None,
) -> str:
    """Generate a clean, OS-safe download filename with the requested extension."""
    raw = (custom_filename or dataset_name or "Dataloom_Research").strip()
    raw = re.sub(r"\.(xlsx|csv|json)$", "", raw, flags=re.IGNORECASE)
    safe = _INVALID_FILENAME_CHARS.sub("", raw)
    safe = re.sub(r"\s+", "_", safe).strip("._-") or "Dataloom_Research"
    return f"{safe[:100]}.{fmt}"


def _format_cell_for_excel(value: Any, col: ColumnSchema) -> tuple[Any, bool]:
    """Return (excel_value, is_hyperlink) while preserving missing values as None."""
    if value is None:
        return None, False

    if col.type == "url" or (isinstance(value, str) and _URL_RE.match(value.strip())):
        return str(value).strip(), True

    if col.type == "list":
        if isinstance(value, list):
            joined = "\n".join(str(item).strip() for item in value if str(item).strip())
            return (joined or None), False
        return str(value).strip() or None, False

    if col.type == "boolean":
        if isinstance(value, bool):
            return ("Yes" if value else "No"), False
        return str(value), False

    if col.type == "number" and isinstance(value, (int, float)):
        return value, False

    return str(value), False


def _dedupe_records(records: list[ExtractedRecord]) -> list[ExtractedRecord]:
    """Ensure no duplicate entity_key rows ever enter an exported workbook."""
    seen: set[tuple[str, str]] = set()
    unique: list[ExtractedRecord] = []
    for rec in records:
        sig = (rec.sheet_name, rec.entity_key)
        if sig not in seen:
            seen.add(sig)
            unique.append(rec)
    return unique


def _group_columns_by_sheet(schema: DatasetSchema) -> list[tuple[str, list[ColumnSchema]]]:
    """Group dynamic schema columns into ordered worksheets (primary sheet first)."""
    primary = schema.primary_sheet or "Results"
    sheet_order: list[str] = [primary]
    for s in schema.related_sheets:
        if s and s not in sheet_order:
            sheet_order.append(s)
    for col in schema.columns:
        sname = col.sheet_name or primary
        if sname not in sheet_order:
            sheet_order.append(sname)

    grouped: list[tuple[str, list[ColumnSchema]]] = []
    for sname in sheet_order:
        cols = [c for c in schema.columns if (c.sheet_name or primary) == sname]
        if cols:
            grouped.append((sname, cols))

    if not grouped:
        grouped.append((primary, schema.columns))
    return grouped


def _estimate_column_widths(
    columns: list[ColumnSchema],
    sheet_records: list[ExtractedRecord],
) -> dict[int, int]:
    """Compute readable column widths quickly by sampling up to _WIDTH_SAMPLE_ROWS rows."""
    widths = {idx: max(14, len(col.label) + 4) for idx, col in enumerate(columns, start=1)}
    for rec in sheet_records[:_WIDTH_SAMPLE_ROWS]:
        for col_idx, col in enumerate(columns, start=1):
            raw_val = rec.data.get(col.key)
            excel_val, _ = _format_cell_for_excel(raw_val, col)
            if excel_val is None:
                continue
            text_val = str(excel_val)
            longest_line = max((len(line) for line in text_val.splitlines()), default=len(text_val))
            widths[col_idx] = max(widths[col_idx], min(longest_line + 3, 52))
    return {idx: max(14, min(w, 54)) for idx, w in widths.items()}


def _build_summary_rows(
    schema: DatasetSchema,
    unique_count: int,
    summary_meta: dict[str, Any] | None,
) -> list[tuple[str, Any]]:
    meta = summary_meta or {}
    return [
        ("Dataset Name", schema.dataset_name),
        ("Research Objective", meta.get("objective", "")),
        ("Website(s)", ", ".join(meta.get("domains", [])) or meta.get("domain", "")),
        ("Total Unique Records", unique_count),
        ("Pages Visited", meta.get("pages_visited", "")),
        ("Pages Skipped", meta.get("pages_skipped", "")),
        ("AI Calls Used", meta.get("ai_calls_used", "")),
        ("Blueprint Local Hits", meta.get("blueprint_hits", "")),
        ("AI Processing Mode", meta.get("ai_provider", "mock")),
        (
            "Generated At (UTC)",
            meta.get("generated_at")
            or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        ),
        ("Notes / Limitations", meta.get("notice") or "None"),
    ]


def _is_safe_public_image_url(url: str) -> bool:
    """Allow only public http(s) URLs (blocks local/private network SSRF targets)."""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False
    if parsed.scheme.lower() not in ("http", "https"):
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False
    except ValueError:
        pass
    return True


def _normalize_thumbnail_bytes(raw_bytes: bytes) -> tuple[bytes, int, int] | None:
    """Convert any supported image (JPEG/PNG/WebP/GIF) into a crisp 84x84 JPEG thumbnail."""
    try:
        with PILImage.open(io.BytesIO(raw_bytes)) as img:
            if img.mode in ("RGBA", "LA", "P"):
                rgba = img.convert("RGBA")
                bg = PILImage.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[-1])
                rgb = bg
            else:
                rgb = img.convert("RGB")
            rgb.thumbnail((_THUMBNAIL_MAX_PX, _THUMBNAIL_MAX_PX), PILImage.Resampling.LANCZOS)
            w, h = rgb.size
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=82, optimize=True)
            return buf.getvalue(), w, h
    except Exception:
        return None


def _default_fetch_image_bytes(client: httpx.Client, url: str) -> bytes | None:
    if not _is_safe_public_image_url(url):
        return None
    try:
        resp = client.get(url, follow_redirects=True)
        if resp.status_code != 200:
            return None
        content = resp.content
        if not content or len(content) > _MAX_IMAGE_BYTES:
            return None
        return content
    except Exception:
        return None


def _fetch_thumbnails_parallel(
    urls: list[str],
    image_fetcher: Callable[[str], bytes | None] | None = None,
) -> dict[str, tuple[bytes, int, int]]:
    """Fetch & resize unique product thumbnails in parallel within a strict time budget."""
    unique_urls: list[str] = []
    seen: set[str] = set()
    for u in urls:
        clean = (u or "").strip()
        if clean and clean not in seen:
            seen.add(clean)
            unique_urls.append(clean)
    if not unique_urls:
        return {}

    deadline = time.monotonic() + _IMAGE_FETCH_BUDGET_SECONDS
    results: dict[str, tuple[bytes, int, int]] = {}
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    }

    with httpx.Client(timeout=5.0, headers=headers) as client:

        def _worker(target_url: str) -> tuple[str, tuple[bytes, int, int] | None]:
            if time.monotonic() > deadline:
                return target_url, None
            raw = (
                image_fetcher(target_url)
                if image_fetcher is not None
                else _default_fetch_image_bytes(client, target_url)
            )
            if not raw:
                return target_url, None
            return target_url, _normalize_thumbnail_bytes(raw)

        with ThreadPoolExecutor(max_workers=12) as pool:
            futures = [pool.submit(_worker, u) for u in unique_urls]
            for fut in as_completed(futures):
                try:
                    u, thumb = fut.result()
                    if thumb is not None:
                        results[u] = thumb
                except Exception:
                    continue

    return results


def _find_image_column_key(columns: list[ColumnSchema]) -> str | None:
    for col in columns:
        if any(tok in col.key.lower() for tok in _IMAGE_COL_TOKENS):
            return col.key
    return None


def _get_record_image_url(rec: ExtractedRecord, image_col_key: str | None) -> str | None:
    if rec.image_url and _URL_RE.match(rec.image_url.strip()):
        return rec.image_url.strip()
    if image_col_key:
        val = rec.data.get(image_col_key)
        if isinstance(val, str) and _URL_RE.match(val.strip()):
            return val.strip()
    return None


def _build_xlsx_streaming(
    *,
    schema: DatasetSchema,
    unique_records: list[ExtractedRecord],
    sheet_groups: list[tuple[str, list[ColumnSchema]]],
    summary_meta: dict[str, Any] | None,
    include_images: bool = False,
) -> bytes:
    """Memory-efficient write_only Excel builder for 500 to 10,000+ rows."""
    wb = Workbook(write_only=True)
    used_titles: set[str] = set()

    for raw_sheet_name, base_columns in sheet_groups:
        title = sanitize_sheet_title(raw_sheet_name)
        while title in used_titles:
            title = sanitize_sheet_title(f"{title[:27]}_2")
        used_titles.add(title)

        if len(sheet_groups) == 1:
            sheet_records = unique_records
        else:
            sheet_records = [
                rec
                for rec in unique_records
                if sanitize_sheet_title(rec.sheet_name or schema.primary_sheet) == title
                or (raw_sheet_name == schema.primary_sheet and not rec.sheet_name)
            ]

        existing_img_key = _find_image_column_key(base_columns)
        has_any_img = include_images and any(
            _get_record_image_url(r, existing_img_key) for r in sheet_records
        )
        columns = list(base_columns)
        if has_any_img and not existing_img_key:
            columns.insert(
                0,
                ColumnSchema(
                    key=_IMG_COL_KEY,
                    label="Image URL",
                    type="url",
                    sheet_name=raw_sheet_name,
                ),
            )

        ws = wb.create_sheet(title=title)
        ws.freeze_panes = "A2"

        # Pre-configure column widths & auto-filter BEFORE streaming rows
        col_widths = _estimate_column_widths(columns, sheet_records)
        for col_idx, width in col_widths.items():
            ws.column_dimensions[get_column_letter(col_idx)].width = width
        if columns:
            last_col = get_column_letter(len(columns))
            ws.auto_filter.ref = f"A1:{last_col}{max(len(sheet_records) + 1, 1)}"

        # 1. Header row
        header_cells: list[WriteOnlyCell] = []
        for col in columns:
            cell = WriteOnlyCell(ws, value=col.label)
            cell.fill = _HEADER_FILL
            cell.font = _HEADER_FONT
            cell.alignment = _HEADER_ALIGN
            cell.border = _THIN_BORDER
            header_cells.append(cell)
        ws.append(header_cells)

        # 2. Stream data rows (zero full-worksheet DOM held in RAM)
        for row_idx, rec in enumerate(sheet_records, start=2):
            is_zebra = row_idx % 2 == 1
            row_cells: list[WriteOnlyCell] = []
            for col in columns:
                raw_val = (
                    _get_record_image_url(rec, existing_img_key)
                    if col.key == _IMG_COL_KEY
                    else rec.data.get(col.key)
                )
                excel_val, is_link = _format_cell_for_excel(raw_val, col)
                cell = WriteOnlyCell(ws, value=excel_val)
                if is_zebra:
                    cell.fill = _ZEBRA_FILL
                if is_link and isinstance(excel_val, str):
                    cell.hyperlink = excel_val
                    cell.font = _LINK_FONT
                    cell.alignment = _LINK_ALIGN
                else:
                    cell.font = _BODY_FONT
                    if col.type == "number" and isinstance(excel_val, (int, float)):
                        cell.number_format = "#,##0.##"
                        cell.alignment = _NUM_ALIGN
                    else:
                        cell.alignment = _TEXT_ALIGN
                row_cells.append(cell)
            ws.append(row_cells)

    # 3. Research Summary worksheet
    summary_title = "Research Summary"
    if summary_title in used_titles:
        summary_title = "Dataloom Summary"
    summary_ws = wb.create_sheet(title=summary_title)
    summary_ws.column_dimensions["A"].width = 24
    summary_ws.column_dimensions["B"].width = 72

    title_cell = WriteOnlyCell(summary_ws, value="Dataloom Research Summary")
    title_cell.font = _SECTION_FONT
    summary_ws.append([title_cell])
    summary_ws.append([])

    for label, val in _build_summary_rows(schema, len(unique_records), summary_meta):
        k_cell = WriteOnlyCell(summary_ws, value=label)
        v_cell = WriteOnlyCell(summary_ws, value=val)
        k_cell.font = _LABEL_FONT
        k_cell.fill = _ZEBRA_FILL
        k_cell.border = _THIN_BORDER
        v_cell.font = _BODY_FONT
        v_cell.border = _THIN_BORDER
        v_cell.alignment = _TEXT_ALIGN
        summary_ws.append([k_cell, v_cell])

    output = io.BytesIO()
    wb.save(output)
    return output.getvalue()


def build_xlsx_bytes(
    *,
    schema: DatasetSchema,
    records: list[ExtractedRecord],
    summary_meta: dict[str, Any] | None = None,
    include_images: bool = False,
    image_fetcher: Callable[[str], bytes | None] | None = None,
) -> bytes:
    """Generate a formatted, multi-sheet Excel (.xlsx) workbook with optional embedded thumbnails."""
    unique_records = _dedupe_records(records)
    sheet_groups = _group_columns_by_sheet(schema)

    can_embed_images = include_images and len(unique_records) <= _MAX_EMBEDDED_IMAGES

    if len(unique_records) >= _STREAMING_ROW_THRESHOLD or (
        include_images and not can_embed_images
    ):
        return _build_xlsx_streaming(
            schema=schema,
            unique_records=unique_records,
            sheet_groups=sheet_groups,
            summary_meta=summary_meta,
            include_images=include_images,
        )

    # Pre-fetch unique thumbnails in parallel when embedded images are requested
    thumbnails: dict[str, tuple[bytes, int, int]] = {}
    if can_embed_images:
        urls_to_fetch: list[str] = []
        for _, base_cols in sheet_groups:
            img_key = _find_image_column_key(base_cols)
            for rec in unique_records:
                img_u = _get_record_image_url(rec, img_key)
                if img_u:
                    urls_to_fetch.append(img_u)
        if urls_to_fetch:
            thumbnails = _fetch_thumbnails_parallel(
                urls_to_fetch, image_fetcher=image_fetcher
            )

    wb = Workbook()
    default_ws = wb.active
    if default_ws is not None:
        wb.remove(default_ws)

    used_titles: set[str] = set()

    for raw_sheet_name, base_columns in sheet_groups:
        title = sanitize_sheet_title(raw_sheet_name)
        while title in used_titles:
            title = sanitize_sheet_title(f"{title[:27]}_2")
        used_titles.add(title)

        # Data rows for this sheet
        if len(sheet_groups) == 1:
            sheet_records = unique_records
        else:
            sheet_records = [
                rec
                for rec in unique_records
                if sanitize_sheet_title(rec.sheet_name or schema.primary_sheet) == title
                or (raw_sheet_name == schema.primary_sheet and not rec.sheet_name)
            ]

        existing_img_key = _find_image_column_key(base_columns)
        has_any_img = can_embed_images and any(
            _get_record_image_url(r, existing_img_key) for r in sheet_records
        )
        columns = list(base_columns)
        embed_col_key = existing_img_key
        if has_any_img and not existing_img_key:
            embed_col_key = _IMG_COL_KEY
            columns.insert(
                0,
                ColumnSchema(
                    key=_IMG_COL_KEY,
                    label="Image",
                    type="url",
                    sheet_name=raw_sheet_name,
                ),
            )

        ws = wb.create_sheet(title=title)
        ws.freeze_panes = "A2"

        # 1. Header row
        ws.row_dimensions[1].height = 26
        for col_idx, col in enumerate(columns, start=1):
            cell = ws.cell(row=1, column=col_idx, value=col.label)
            cell.fill = _HEADER_FILL
            cell.font = _HEADER_FONT
            cell.alignment = _HEADER_ALIGN
            cell.border = _THIN_BORDER

        # 2. Data rows + embedded thumbnails
        image_col_idx: int | None = None
        for row_offset, rec in enumerate(sheet_records, start=2):
            max_lines = 1
            row_has_embedded_thumb = False
            is_zebra = row_offset % 2 == 1

            for col_idx, col in enumerate(columns, start=1):
                is_image_col = has_any_img and col.key == embed_col_key
                if is_image_col:
                    image_col_idx = col_idx
                    img_url = _get_record_image_url(rec, existing_img_key)
                    thumb = thumbnails.get(img_url) if img_url else None
                    cell = ws.cell(row=row_offset, column=col_idx, value=None)
                    cell.border = _THIN_BORDER
                    if is_zebra:
                        cell.fill = _ZEBRA_FILL

                    if thumb is not None:
                        jpeg_bytes, w, h = thumb
                        xl_img = OpenpyxlImage(io.BytesIO(jpeg_bytes))
                        xl_img.width = w
                        xl_img.height = h
                        anchor = f"{get_column_letter(col_idx)}{row_offset}"
                        ws.add_image(xl_img, anchor)
                        row_has_embedded_thumb = True
                    elif img_url:
                        # Graceful fallback to clickable URL if thumbnail fetch failed
                        cell.value = img_url
                        cell.hyperlink = img_url
                        cell.font = _LINK_FONT
                        cell.alignment = _LINK_ALIGN
                    continue

                excel_val, is_link = _format_cell_for_excel(rec.data.get(col.key), col)
                cell = ws.cell(row=row_offset, column=col_idx, value=excel_val)
                cell.border = _THIN_BORDER
                if is_zebra:
                    cell.fill = _ZEBRA_FILL

                if is_link and isinstance(excel_val, str):
                    cell.hyperlink = excel_val
                    cell.font = _LINK_FONT
                    cell.alignment = _LINK_ALIGN
                else:
                    cell.font = _BODY_FONT
                    if col.type == "number" and isinstance(excel_val, (int, float)):
                        cell.number_format = "#,##0.##"
                        cell.alignment = _NUM_ALIGN
                    else:
                        cell.alignment = _TEXT_ALIGN

                if excel_val is not None:
                    text_val = str(excel_val)
                    lines = text_val.splitlines() or [text_val]
                    estimated_wraps = sum(max(1, (len(line) // 48) + 1) for line in lines)
                    max_lines = max(max_lines, min(estimated_wraps, 12))

            base_height = max(20, min(max_lines * 16 + 6, 210))
            ws.row_dimensions[row_offset].height = (
                max(base_height, 74) if row_has_embedded_thumb else base_height
            )

        # 3. Auto-fit column widths & enable Excel header filters
        col_widths = _estimate_column_widths(columns, sheet_records)
        if image_col_idx is not None:
            col_widths[image_col_idx] = 15
        for col_idx, width in col_widths.items():
            ws.column_dimensions[get_column_letter(col_idx)].width = width

        if columns:
            last_col_letter = get_column_letter(len(columns))
            last_row = max(len(sheet_records) + 1, 1)
            ws.auto_filter.ref = f"A1:{last_col_letter}{last_row}"

    # 4. Append a clean Research Summary audit worksheet
    summary_title = "Research Summary"
    if summary_title in used_titles:
        summary_title = "Dataloom Summary"
    summary_ws = wb.create_sheet(title=summary_title)
    summary_ws.column_dimensions["A"].width = 24
    summary_ws.column_dimensions["B"].width = 72

    title_cell = summary_ws.cell(row=1, column=1, value="Dataloom Research Summary")
    title_cell.font = _SECTION_FONT
    summary_ws.row_dimensions[1].height = 24

    for idx, (label, val) in enumerate(
        _build_summary_rows(schema, len(unique_records), summary_meta), start=3
    ):
        k_cell = summary_ws.cell(row=idx, column=1, value=label)
        v_cell = summary_ws.cell(row=idx, column=2, value=val)
        k_cell.font = _LABEL_FONT
        v_cell.font = _BODY_FONT
        k_cell.fill = _ZEBRA_FILL
        k_cell.border = _THIN_BORDER
        v_cell.border = _THIN_BORDER
        v_cell.alignment = _TEXT_ALIGN

    output = io.BytesIO()
    wb.save(output)
    return output.getvalue()


def build_csv_bytes(
    *,
    schema: DatasetSchema,
    records: list[ExtractedRecord],
    include_images: bool = False,
) -> bytes:
    """Export records as UTF-8 CSV (with BOM so Excel displays currency symbols cleanly)."""
    unique_records = _dedupe_records(records)
    existing_img_key = _find_image_column_key(schema.columns)
    add_img_col = (
        include_images
        and not existing_img_key
        and any(_get_record_image_url(r, None) for r in unique_records)
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    headers = (["Image URL"] if add_img_col else []) + [col.label for col in schema.columns]
    writer.writerow(headers)

    for rec in unique_records:
        row: list[str] = []
        if add_img_col:
            row.append(_get_record_image_url(rec, None) or "")
        for col in schema.columns:
            val = rec.data.get(col.key)
            if val is None:
                row.append("")
            elif isinstance(val, list):
                row.append("; ".join(str(item) for item in val))
            elif isinstance(val, bool):
                row.append("Yes" if val else "No")
            else:
                row.append(str(val))
        writer.writerow(row)

    return buffer.getvalue().encode("utf-8-sig")


def build_json_bytes(
    *,
    schema: DatasetSchema,
    records: list[ExtractedRecord],
    summary_meta: dict[str, Any] | None = None,
) -> bytes:
    """Export structured dataset, metadata, and provenance as formatted JSON."""
    unique_records = _dedupe_records(records)
    payload = {
        "dataset_name": schema.dataset_name,
        "summary": summary_meta or {},
        "columns": [col.model_dump() for col in schema.columns],
        "record_count": len(unique_records),
        "records": [
            {
                "id": rec.id,
                "sheet_name": rec.sheet_name,
                "image_url": rec.image_url,
                "data": rec.data,
                "source_urls": rec.source_urls,
                "missing_fields": rec.missing_fields,
                "extracted_at": rec.extracted_at.isoformat(),
            }
            for rec in unique_records
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
