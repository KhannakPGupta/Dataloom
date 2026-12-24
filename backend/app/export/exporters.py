"""Excel (.xlsx), CSV, and JSON generators plus .xlsx workbook reader for Continue Later."""

import csv
import io
import json
import re
from datetime import datetime, timezone
from typing import Any, Literal

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.engine.normalizer import merge_and_validate_record
from app.models.research import ColumnSchema, DatasetSchema, ExtractedRecord

ExportFormat = Literal["xlsx", "csv", "json"]

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]+")

_HEADER_FILL = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
_HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_ZEBRA_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
_BODY_FONT = Font(name="Calibri", size=11, color="0F172A")
_LINK_FONT = Font(name="Calibri", size=11, color="1D4ED8", underline="single")
_SECTION_FONT = Font(name="Calibri", size=12, bold=True, color="1E293B")
_THIN_BORDER = Border(
    left=Side(style="thin", color="E2E8F0"),
    right=Side(style="thin", color="E2E8F0"),
    top=Side(style="thin", color="E2E8F0"),
    bottom=Side(style="thin", color="E2E8F0"),
)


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
    # Strip existing extension if user provided one
    raw = re.sub(r"\.(xlsx|csv|json)$", "", raw, flags=re.IGNORECASE)
    safe = _INVALID_FILENAME_CHARS.sub("", raw)
    safe = re.sub(r"\s+", "_", safe).strip("._-") or "Dataloom_Research"
    return f"{safe[:100]}.{fmt}"


def _format_cell_for_excel(value: Any, col: ColumnSchema) -> tuple[Any, bool]:
    """Return (excel_value, is_hyperlink) while preserving missing values as None."""
    if value is None:
        return None, False

    if col.type == "url" or (
        isinstance(value, str) and re.match(r"^https?://\S+$", value.strip(), re.IGNORECASE)
    ):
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


def build_xlsx_bytes(
    *,
    schema: DatasetSchema,
    records: list[ExtractedRecord],
    summary_meta: dict[str, Any] | None = None,
) -> bytes:
    """Generate a formatted, multi-sheet Excel (.xlsx) workbook as raw bytes."""
    wb = Workbook()
    # Remove default sheet; we create cleanly named sheets below
    default_ws = wb.active
    if default_ws is not None:
        wb.remove(default_ws)

    unique_records = _dedupe_records(records)
    sheet_groups = _group_columns_by_sheet(schema)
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
        col_widths: dict[int, int] = {}
        for col_idx, col in enumerate(columns, start=1):
            cell = ws.cell(row=1, column=col_idx, value=col.label)
            cell.fill = _HEADER_FILL
            cell.font = _HEADER_FONT
            cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            cell.border = _THIN_BORDER
            col_widths[col_idx] = max(14, len(col.label) + 4)

        # 2. Data rows for this sheet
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
                raw_val = rec.data.get(col.key)
                excel_val, is_link = _format_cell_for_excel(raw_val, col)
                cell = ws.cell(row=row_offset, column=col_idx, value=excel_val)
                cell.border = _THIN_BORDER
                if is_zebra:
                    cell.fill = _ZEBRA_FILL

                if is_link and isinstance(excel_val, str):
                    cell.hyperlink = excel_val
                    cell.font = _LINK_FONT
                    cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=False)
                else:
                    cell.font = _BODY_FONT
                    if col.type == "number" and isinstance(excel_val, (int, float)):
                        cell.number_format = "#,##0.##"
                        cell.alignment = Alignment(horizontal="right", vertical="top")
                    else:
                        cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)

                if excel_val is not None:
                    text_val = str(excel_val)
                    lines = text_val.splitlines() or [text_val]
                    longest_line = max(len(line) for line in lines)
                    # Estimate wrapped lines for long text
                    estimated_wraps = sum(max(1, (len(line) // 48) + 1) for line in lines)
                    max_lines = max(max_lines, min(estimated_wraps, 12))
                    col_widths[col_idx] = max(
                        col_widths[col_idx],
                        min(longest_line + 3, 52),
                    )

            ws.row_dimensions[row_offset].height = max(20, min(max_lines * 16 + 6, 210))

        # 3. Auto-fit column widths & enable Excel header filters
        for col_idx, width in col_widths.items():
            ws.column_dimensions[get_column_letter(col_idx)].width = max(14, min(width, 54))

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

    meta = summary_meta or {}
    summary_rows = [
        ("Dataset Name", schema.dataset_name),
        ("Research Objective", meta.get("objective", "")),
        ("Website(s)", ", ".join(meta.get("domains", [])) or meta.get("domain", "")),
        ("Total Unique Records", len(unique_records)),
        ("Pages Visited", meta.get("pages_visited", "")),
        ("Pages Skipped", meta.get("pages_skipped", "")),
        ("AI Processing Mode", meta.get("ai_provider", "mock")),
        (
            "Generated At (UTC)",
            meta.get("generated_at") or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        ),
        ("Notes / Limitations", meta.get("notice") or "None"),
    ]

    title_cell = summary_ws.cell(row=1, column=1, value="Dataloom Research Summary")
    title_cell.font = _SECTION_FONT
    summary_ws.row_dimensions[1].height = 24

    for idx, (label, val) in enumerate(summary_rows, start=3):
        k_cell = summary_ws.cell(row=idx, column=1, value=label)
        v_cell = summary_ws.cell(row=idx, column=2, value=val)
        k_cell.font = Font(name="Calibri", size=11, bold=True, color="334155")
        v_cell.font = _BODY_FONT
        k_cell.fill = _ZEBRA_FILL
        k_cell.border = _THIN_BORDER
        v_cell.border = _THIN_BORDER
        v_cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)

    output = io.BytesIO()
    wb.save(output)
    return output.getvalue()


def read_records_from_xlsx(
    xlsx_bytes: bytes,
    schema: DatasetSchema,
) -> list[ExtractedRecord]:
    """Read rows back from a saved .xlsx workbook so users can preview or continue later."""
    wb = load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    sheet_groups = _group_columns_by_sheet(schema)
    records: list[ExtractedRecord] = []

    for raw_sheet_name, columns in sheet_groups:
        target_title = sanitize_sheet_title(raw_sheet_name)
        ws = wb[target_title] if target_title in wb.sheetnames else wb.worksheets[0]
        if ws.max_row < 2:
            continue

        # Map header labels (row 1) to ColumnSchema
        label_to_col: dict[str, ColumnSchema] = {}
        for col in columns:
            label_to_col[col.label.strip().lower()] = col
            label_to_col[col.key.strip().lower()] = col

        header_map: dict[int, ColumnSchema] = {}
        for col_idx in range(1, ws.max_column + 1):
            header_val = ws.cell(row=1, column=col_idx).value
            if header_val is None:
                continue
            matched = label_to_col.get(str(header_val).strip().lower())
            if matched is not None:
                header_map[col_idx] = matched

        for row_idx in range(2, ws.max_row + 1):
            row_fields: dict[str, Any] = {}
            has_any_value = False
            source_url = ""

            for col_idx, col in header_map.items():
                cell = ws.cell(row=row_idx, column=col_idx)
                val = cell.hyperlink.target if (cell.hyperlink and cell.hyperlink.target) else cell.value
                if val is not None and str(val).strip() != "":
                    has_any_value = True
                if col.key == "source_url" and val:
                    source_url = str(val).strip()
                row_fields[col.key] = val

            if not has_any_value:
                continue

            rec = merge_and_validate_record(
                existing=None,
                new_raw_fields=row_fields,
                source_url=source_url,
                schema=schema,
                sheet_name=raw_sheet_name,
            )
            records.append(rec)

    wb.close()
    return _dedupe_records(records)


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

