from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from veridoc.models import AuditBatchResult

HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
ALERT_FILL = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
ALERT_FONT = Font(color="C00000", bold=True)
OK_FILL = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
OK_FONT = Font(color="375623", bold=True)
CURRENCY_FMT = "$#,##0.00"


def _style_header(ws, headers: list[str]) -> None:
    ws.append(headers)
    ws.freeze_panes = "A2"
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")


def _auto_fit_columns(ws) -> None:
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val = str(cell.value or "")
            if not val.startswith("="):
                max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = max(max_len + 4, 14)


def export_audit_workbook(result: AuditBatchResult, output_path: Path) -> Path:
    """
    Exports a 3-tab executive Excel workbook with live SUM/SUMIFS formulas:
      1. Executive_Summary
      2. Reconciled_Line_Items
      3. Audit_Exceptions
    """
    wb = Workbook()

    ws_sum = wb.active
    ws_sum.title = "Executive_Summary"
    _style_header(ws_sum, ["Metric", "Value", "Notes"])

    ws_sum.append(
        ["Total Invoices Processed", len(result.invoices), "All PDFs parsed via Pydantic v2"]
    )
    ws_sum.append(
        ["Verified Invoices", len(result.verified_invoice_ids), "Passed 100% of math & tax rules"]
    )
    ws_sum.append(
        [
            "Quarantined Invoices",
            len(result.quarantined_invoice_ids),
            "Blocked from payout pending review",
        ]
    )
    ws_sum.append(
        [
            "Total Verified Spend",
            '=SUMIFS(Reconciled_Line_Items!G:G, Reconciled_Line_Items!H:H, "VERIFIED")',
            "Live formula summing verified rows only",
        ]
    )
    ws_sum.append(
        [
            "Total Quarantined Exposure",
            '=SUMIFS(Reconciled_Line_Items!G:G, Reconciled_Line_Items!H:H, "QUARANTINED")',
            "Live formula isolating disputed line totals",
        ]
    )
    ws_sum["B5"].number_format = CURRENCY_FMT
    ws_sum["B6"].number_format = CURRENCY_FMT

    ws_lines = wb.create_sheet(title="Reconciled_Line_Items")
    _style_header(
        ws_lines,
        [
            "Invoice ID",
            "Vendor",
            "SKU",
            "Description",
            "Qty",
            "Unit Price",
            "Line Total",
            "Audit Status",
        ],
    )

    for inv in result.invoices:
        status = (
            "QUARANTINED" if inv.invoice_id in result.quarantined_invoice_ids else "VERIFIED"
        )
        for item in inv.line_items:
            ws_lines.append(
                [
                    inv.invoice_id,
                    inv.vendor_name,
                    item.sku,
                    item.description,
                    float(item.quantity),
                    float(item.unit_price),
                    float(item.line_total),
                    status,
                ]
            )
            r = ws_lines.max_row
            ws_lines.cell(row=r, column=6).number_format = CURRENCY_FMT
            ws_lines.cell(row=r, column=7).number_format = CURRENCY_FMT
            status_cell = ws_lines.cell(row=r, column=8)
            if status == "QUARANTINED":
                status_cell.fill = ALERT_FILL
                status_cell.font = ALERT_FONT
            else:
                status_cell.fill = OK_FILL
                status_cell.font = OK_FONT

    last_line_row = ws_lines.max_row
    if last_line_row >= 2:
        total_row = last_line_row + 1
        ws_lines.cell(row=total_row, column=6, value="Batch Total:").font = Font(bold=True)
        tot_cell = ws_lines.cell(row=total_row, column=7, value=f"=SUM(G2:G{last_line_row})")
        tot_cell.font = Font(bold=True)
        tot_cell.number_format = CURRENCY_FMT

    ws_exc = wb.create_sheet(title="Audit_Exceptions")
    _style_header(
        ws_exc,
        [
            "Invoice ID",
            "Vendor",
            "Rule Violated",
            "Expected Value",
            "Reported Value",
            "Variance",
            "Source File",
        ],
    )

    for d in result.discrepancies:
        ws_exc.append(
            [
                d.invoice_id,
                d.vendor_name,
                d.rule_violated,
                float(d.expected_value),
                float(d.reported_value),
                float(d.variance),
                d.source_file,
            ]
        )
        r = ws_exc.max_row
        for c in (4, 5, 6):
            ws_exc.cell(row=r, column=c).number_format = CURRENCY_FMT
        ws_exc.cell(row=r, column=6).fill = ALERT_FILL
        ws_exc.cell(row=r, column=6).font = ALERT_FONT

    for sheet in (ws_sum, ws_lines, ws_exc):
        _auto_fit_columns(sheet)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return output_path
