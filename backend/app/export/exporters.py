"""High-scale Excel (.xlsx), CSV, and JSON generators for Dataloom (supports 10,000+ rows)."""

import csv
import io
import json
import re
from datetime import datetime, timezone
from typing import Any, Literal

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.models.research import ColumnSchema, DatasetSchema, ExtractedRecord

ExportFormat = Literal["xlsx", "csv", "json"]

# Switch automatically to streaming write_only mode for large datasets (low RAM on free tier)
_STREAMING_ROW_THRESHOLD = 500
_WIDTH_SAMPLE_ROWS = 250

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


def _build_xlsx_streaming(
    *,
    schema: DatasetSchema,
    unique_records: list[ExtractedRecord],
    sheet_groups: list[tuple[str, list[ColumnSchema]]],
    summary_meta: dict[str, Any] | None,
) -> bytes:
    """Memory-efficient write_only Excel builder for 500 to 10,000+ rows."""
    wb = Workbook(write_only=True)
    used_titles: set[str] = set()

    for raw_sheet_name, columns in sheet_groups:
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
                excel_val, is_link = _format_cell_for_excel(rec.data.get(col.key), col)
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
) -> bytes:
    """Generate a formatted, multi-sheet Excel (.xlsx) workbook as raw bytes."""
    unique_records = _dedupe_records(records)
    sheet_groups = _group_columns_by_sheet(schema)

    if len(unique_records) >= _STREAMING_ROW_THRESHOLD:
        return _build_xlsx_streaming(
            schema=schema,
            unique_records=unique_records,
            sheet_groups=sheet_groups,
            summary_meta=summary_meta,
        )

    wb = Workbook()
    default_ws = wb.active
    if default_ws is not None:
        wb.remove(default_ws)

    used_titles: set[str] = set()

    for raw_sheet_name, columns in sheet_groups:
        title = sanitize_sheet_title(raw_sheet_name)
        while title in used_titles:
            title = sanitize_sheet_title(f"{title[:27]}_2")
        used_titles.add(title)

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

        # 2. Data rows for this sheet
        if len(sheet_groups) == 1:
            sheet_records = unique_records
        else:
            sheet_records = [
                rec
                for rec in unique_records
                if sanitize_sheet_title(rec.sheet_name or schema.primary_sheet) == title
                or (raw_sheet_name == schema.primary_sheet and not rec.sheet_name)
            ]

        for row_offset, rec in enumerate(sheet_records, start=2):
            max_lines = 1
            is_zebra = row_offset % 2 == 1

            for col_idx, col in enumerate(columns, start=1):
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

            ws.row_dimensions[row_offset].height = max(20, min(max_lines * 16 + 6, 210))

        # 3. Auto-fit column widths & enable Excel header filters
        col_widths = _estimate_column_widths(columns, sheet_records)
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
) -> bytes:
    """Export records as UTF-8 CSV (with BOM so Excel displays currency symbols cleanly)."""
    unique_records = _dedupe_records(records)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([col.label for col in schema.columns])

    for rec in unique_records:
        row: list[str] = []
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
                "data": rec.data,
                "source_urls": rec.source_urls,
                "missing_fields": rec.missing_fields,
                "extracted_at": rec.extracted_at.isoformat(),
            }
            for rec in unique_records
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
