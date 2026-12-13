from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

from veridoc.auditor import audit_invoices
from veridoc.cli import generate_sample_pdfs, run_batch_audit
from veridoc.extractor import parse_invoice_pdf


def test_end_to_end_pdf_audit_catches_discrepancy(tmp_path: Path) -> None:
    examples_dir = tmp_path / "examples"
    output_xlsx = tmp_path / "audited_report.xlsx"

    generate_sample_pdfs(examples_dir)
    clean_inv = parse_invoice_pdf(examples_dir / "invoice_clean.pdf")
    bad_inv = parse_invoice_pdf(examples_dir / "invoice_math_error.pdf")

    result = audit_invoices([clean_inv, bad_inv])

    assert "INV-2026-1001" in result.verified_invoice_ids
    assert "INV-2026-1002" in result.quarantined_invoice_ids
    assert len(result.discrepancies) == 1

    disc = result.discrepancies[0]
    assert disc.rule_violated == "LINE_MATH_MISMATCH (FRT-88)"
    assert disc.expected_value == Decimal("360.00")
    assert disc.reported_value == Decimal("390.00")
    assert disc.variance == Decimal("30.00")

    run_batch_audit(examples_dir, output_xlsx)
    wb = load_workbook(output_xlsx, data_only=False)
    assert wb.sheetnames == ["Executive_Summary", "Reconciled_Line_Items", "Audit_Exceptions"]
    assert wb["Audit_Exceptions"]["A2"].value == "INV-2026-1002"
