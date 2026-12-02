from __future__ import annotations

from pathlib import Path
import zipfile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException


REPORT_NAME = "architecture_review_audit_report.xlsx"


def report_path_for(review_workbook_path: Path) -> Path:
    return review_workbook_path.with_name(REPORT_NAME)


def update_review_audit_report(
    review_workbook_path: Path,
    sheets: dict[str, tuple[list[str], list[list[object]]]],
    *,
    remove_sheets: tuple[str, ...] = (),
) -> Path | None:
    report_path = report_path_for(review_workbook_path)
    if not report_path.exists() and not any(rows for _, rows in sheets.values()):
        return None

    workbook = load_workbook(report_path) if report_path.exists() else Workbook()
    try:
        for name in set(sheets) | set(remove_sheets):
            if name in workbook.sheetnames:
                del workbook[name]
        if workbook.sheetnames == ["Sheet"] and not any(
            cell.value is not None for row in workbook["Sheet"].iter_rows() for cell in row
        ):
            workbook.remove(workbook["Sheet"])

        for name, (headers, rows) in sheets.items():
            if not rows:
                continue
            worksheet = workbook.create_sheet(name)
            for row_number, values in enumerate([headers, *rows], start=1):
                for column, value in enumerate(values, start=1):
                    cell = worksheet.cell(row_number, column, value)
                    if isinstance(value, str):
                        cell.data_type = "s"
                    cell.alignment = Alignment(vertical="top", wrap_text=True)
                    if row_number == 1:
                        cell.font = Font(bold=True, color="FFFFFF")
                        cell.fill = PatternFill("solid", fgColor="1F4E78")
            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = worksheet.dimensions
            for column, header in enumerate(headers, start=1):
                worksheet.column_dimensions[get_column_letter(column)].width = (
                    72 if header in {"gap", "function", "statement"} else 30
                )

        if not workbook.sheetnames:
            workbook.close()
            report_path.unlink(missing_ok=True)
            return None
        workbook.save(report_path)
    finally:
        workbook.close()
    return report_path


def report_has_sheet(review_workbook_path: Path, sheet_name: str) -> bool:
    report_path = report_path_for(review_workbook_path)
    if not report_path.is_file():
        return False
    try:
        workbook = load_workbook(report_path, read_only=True, data_only=True)
        try:
            return sheet_name in workbook.sheetnames
        finally:
            workbook.close()
    except (OSError, ValueError, zipfile.BadZipFile, InvalidFileException) as exc:
        print(f"[WARN] Informational audit report could not be read; continuing without blocking: {exc}")
        return False
