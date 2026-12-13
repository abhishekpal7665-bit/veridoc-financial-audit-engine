from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import fitz  # PyMuPDF

from veridoc.models import ExtractedInvoice, LineItem

HEADER_PATTERN = re.compile(
    r"INVOICE_ID:\s*(?P<invoice_id>\S+)\s*\|\s*VENDOR:\s*(?P<vendor>[^|]+?)\s*\|\s*DATE:\s*(?P<date>\d{4}-\d{2}-\d{2})"
)
LINE_PATTERN = re.compile(
    r"^(?P<sku>[A-Z0-9-]+)\s*\|\s*(?P<desc>[^|]+?)\s*\|\s*QTY:\s*(?P<qty>\d+(?:\.\d+)?)\s*\|\s*UNIT:\s*\$?(?P<unit>\d+(?:\.\d+)?)\s*\|\s*TOTAL:\s*\$?(?P<total>\d+(?:\.\d+)?)$"
)
SUMMARY_PATTERN = re.compile(
    r"SUBTOTAL:\s*\$?(?P<subtotal>\d+(?:\.\d+)?)\s*\|\s*TAX:\s*\$?(?P<tax>\d+(?:\.\d+)?)\s*\|\s*GRAND_TOTAL:\s*\$?(?P<grand>\d+(?:\.\d+)?)"
)


def extract_text_from_pdf(pdf_path: Path) -> str:
    """Extracts layout-ordered text across all pages of a PDF using PyMuPDF."""
    chunks: list[str] = []
    with fitz.open(pdf_path) as doc:
        for page in doc:
            chunks.append(page.get_text("text"))
    return "\n".join(chunks)


def parse_invoice_pdf(pdf_path: Path) -> ExtractedInvoice:
    """Parses a PDF invoice into a strict Pydantic v2 ExtractedInvoice model."""
    raw_text = extract_text_from_pdf(pdf_path)
    header_match = HEADER_PATTERN.search(raw_text)
    summary_match = SUMMARY_PATTERN.search(raw_text)

    if not header_match or not summary_match:
        raise ValueError(f"Unrecognized invoice structure in {pdf_path.name}")

    items: list[LineItem] = []
    for raw_line in raw_text.splitlines():
        line_match = LINE_PATTERN.match(raw_line.strip())
        if line_match:
            items.append(
                LineItem(
                    sku=line_match.group("sku").strip(),
                    description=line_match.group("desc").strip(),
                    quantity=Decimal(line_match.group("qty")),
                    unit_price=Decimal(line_match.group("unit")),
                    line_total=Decimal(line_match.group("total")),
                )
            )

    if not items:
        raise ValueError(f"No valid line items extracted from {pdf_path.name}")

    return ExtractedInvoice(
        invoice_id=header_match.group("invoice_id").strip(),
        vendor_name=header_match.group("vendor").strip(),
        invoice_date=date.fromisoformat(header_match.group("date")),
        line_items=items,
        reported_subtotal=Decimal(summary_match.group("subtotal")),
        reported_tax=Decimal(summary_match.group("tax")),
        reported_grand_total=Decimal(summary_match.group("grand")),
        source_file=pdf_path.name,
    )
