from __future__ import annotations

import argparse
from pathlib import Path

from fpdf import FPDF

from veridoc.auditor import audit_invoices
from veridoc.exporter import export_audit_workbook
from veridoc.extractor import parse_invoice_pdf


def generate_sample_pdfs(examples_dir: Path) -> None:
    """Generates two synthetic PDF invoices (1 clean, 1 with intentional math error)."""
    examples_dir.mkdir(parents=True, exist_ok=True)

    samples = {
        "invoice_clean.pdf": [
            "INVOICE_ID: INV-2026-1001 | VENDOR: Apex Cloud Systems | DATE: 2026-12-01",
            "SKU-101 | GPU Compute Cluster Hours | QTY: 10 | UNIT: $45.00 | TOTAL: $450.00",
            "SKU-204 | Dedicated NVMe Block Storage | QTY: 4 | UNIT: $25.00 | TOTAL: $100.00",
            "SUBTOTAL: $550.00 | TAX: $44.00 | GRAND_TOTAL: $594.00",
        ],
        "invoice_math_error.pdf": [
            "INVOICE_ID: INV-2026-1002 | VENDOR: Northstar Logistics | DATE: 2026-12-05",
            "FRT-88 | Express Pallet Freight | QTY: 3 | UNIT: $120.00 | TOTAL: $390.00",
            "PKG-12 | Thermal Shrink Wrap Kit | QTY: 5 | UNIT: $18.00 | TOTAL: $90.00",
            "SUBTOTAL: $480.00 | TAX: $38.40 | GRAND_TOTAL: $518.40",
        ],
    }

    for filename, lines in samples.items():
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", size=11)
        for line in lines:
            pdf.cell(0, 10, text=line, new_x="LMARGIN", new_y="NEXT")
        pdf.output(str(examples_dir / filename))


def run_batch_audit(input_dir: Path, output_xlsx: Path) -> None:
    pdf_files = sorted(input_dir.glob("*.pdf"))
    if not pdf_files:
        raise FileNotFoundError(f"No PDF files found in {input_dir}")

    invoices = [parse_invoice_pdf(pdf) for pdf in pdf_files]
    result = audit_invoices(invoices)
    export_audit_workbook(result, output_xlsx)

    print(
        f"Processed {len(result.invoices)} invoices | "
        f"Verified: {len(result.verified_invoice_ids)} | "
        f"Quarantined: {len(result.quarantined_invoice_ids)} | "
        f"Discrepancies: {len(result.discrepancies)}"
    )
    print(f"Report written to: {output_xlsx}")


def main() -> None:
    parser = argparse.ArgumentParser(description="VeriDoc Financial Audit Engine CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    seed_cmd = subparsers.add_parser("seed-examples", help="Generate sample clean & faulty PDFs")
    seed_cmd.add_argument("--dir", type=Path, default=Path("examples"))

    audit_cmd = subparsers.add_parser("audit", help="Audit a folder of PDF invoices into Excel")
    audit_cmd.add_argument("input_dir", type=Path)
    audit_cmd.add_argument("--out", type=Path, default=Path("examples/audited_report.xlsx"))

    args = parser.parse_args()
    if args.command == "seed-examples":
        generate_sample_pdfs(args.dir)
    elif args.command == "audit":
        run_batch_audit(args.input_dir, args.out)


if __name__ == "__main__":
    main()
