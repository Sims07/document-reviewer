"""Offline XLSX adapter compatible with the legacy VBA FDL workbook."""

import os
import tempfile
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from ..domain import ReadingSheet

HEADERS = (
    "RefFDL",
    "Relecteur",
    "Date ouverture remarque",
    "Priorite",
    "JIRA",
    "BO / FO",
    "Version",
    "Page, Paragraphe",
    "Contenu - Si applicable",
    "Remarque",
)


class ExcelExportError(OSError):
    pass


class OpenpyxlReadingSheetWriter:
    def write(self, sheet: ReadingSheet, destination: Path, overwrite: bool = False) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        workbook = Workbook()
        worksheet = workbook.active
        if worksheet is None:
            raise ExcelExportError("Could not create the Detail worksheet")
        worksheet.title = "Detail"
        for column, header in enumerate(HEADERS, start=1):
            header_cell = worksheet.cell(row=1, column=column, value=header)
            header_cell.font = Font(bold=True)
        worksheet.freeze_panes = "A2"

        for row_number, row in enumerate(sheet.rows, start=2):
            finding = row.finding
            values: tuple[int | str, ...] = (
                row.reference,
                finding.reviewer.name,
                finding.created_at.date().isoformat() if finding.created_at else "",
                finding.priority.value if finding.priority else "",
                finding.jira_reference or "",
                sheet.metadata.bo_fo,
                sheet.metadata.dal_version,
                row.page_and_paragraph,
                row.applicable_content,
                finding.text,
            )
            for column, value in enumerate(values, start=1):
                data_cell = worksheet.cell(row=row_number, column=column)
                if isinstance(value, str):
                    data_cell.value = value
                    data_cell.data_type = "s"
                else:
                    data_cell.value = value
                if column in {8, 9, 10}:
                    data_cell.alignment = Alignment(vertical="top", wrap_text=True)

        for column, header in enumerate(HEADERS, start=1):
            text_values = [
                str(worksheet.cell(row=row, column=column).value or "")
                for row in range(1, worksheet.max_row + 1)
            ]
            width = max(
                (len(line) for value in text_values for line in value.splitlines()),
                default=len(header),
            )
            worksheet.column_dimensions[get_column_letter(column)].width = min(
                max(width + 2, 12), 42
            )
        worksheet.column_dimensions["J"].width = 60
        worksheet.column_dimensions["I"].width = min(
            worksheet.column_dimensions["I"].width or 18, 42
        )

        temporary_path: Path | None = None
        reserved_destination = False
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", suffix=".xlsx", prefix=".fdl-", dir=destination.parent, delete=False
            ) as temporary:
                temporary_path = Path(temporary.name)
            workbook.save(temporary_path)
            if not overwrite:
                descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(descriptor)
                reserved_destination = True
            os.replace(temporary_path, destination)
            temporary_path = None
            # Reopen the final file to catch corrupt or incomplete writes before reporting success.
            reopened = load_workbook(destination, read_only=True, data_only=False)
            try:
                if reopened.sheetnames != ["Detail"]:
                    raise ExcelExportError("The exported workbook has an unexpected sheet layout")
            finally:
                reopened.close()
            return destination
        except FileExistsError:
            raise
        except (OSError, ValueError) as error:
            raise ExcelExportError("Could not write or validate the reading sheet") from error
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            if reserved_destination and destination.exists() and destination.stat().st_size == 0:
                destination.unlink(missing_ok=True)
