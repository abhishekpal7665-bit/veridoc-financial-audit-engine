from __future__ import annotations

from decimal import Decimal

import polars as pl

from veridoc.models import (
    AuditBatchResult,
    DiscrepancyRecord,
    ExtractedInvoice,
)

TOLERANCE = Decimal("0.01")


def audit_invoices(
    invoices: list[ExtractedInvoice],
    tolerance: Decimal = TOLERANCE,
) -> AuditBatchResult:
    """
    Runs vectorized Polars + exact Decimal reconciliation checks across extracted invoices:
      1. Line math: quantity * unit_price == line_total
      2. Subtotal math: sum(line_totals) == reported_subtotal
      3. Grand total math: reported_subtotal + reported_tax == reported_grand_total
      4. Duplicate invoice ID detection across batch
    """
    discrepancies: list[DiscrepancyRecord] = []
    seen_ids: set[str] = set()

    line_rows: list[dict[str, object]] = []
    for inv in invoices:
        if inv.invoice_id in seen_ids:
            discrepancies.append(
                DiscrepancyRecord(
                    invoice_id=inv.invoice_id,
                    vendor_name=inv.vendor_name,
                    rule_violated="DUPLICATE_INVOICE_ID",
                    expected_value=Decimal("1"),
                    reported_value=Decimal("2"),
                    variance=Decimal("1"),
                    source_file=inv.source_file,
                )
            )
        seen_ids.add(inv.invoice_id)

        for item in inv.line_items:
            line_rows.append(
                {
                    "invoice_id": inv.invoice_id,
                    "vendor_name": inv.vendor_name,
                    "sku": item.sku,
                    "qty": float(item.quantity),
                    "unit_price": float(item.unit_price),
                    "reported_line_total": float(item.line_total),
                    "source_file": inv.source_file,
                }
            )

    if line_rows:
        df = pl.DataFrame(line_rows).with_columns(
            (pl.col("qty") * pl.col("unit_price")).round(2).alias("expected_line_total")
        ).with_columns(
            (pl.col("reported_line_total") - pl.col("expected_line_total"))
            .round(2)
            .alias("line_variance")
        )

        bad_lines = df.filter(pl.col("line_variance").abs() > float(tolerance))
        for row in bad_lines.iter_rows(named=True):
            discrepancies.append(
                DiscrepancyRecord(
                    invoice_id=str(row["invoice_id"]),
                    vendor_name=str(row["vendor_name"]),
                    rule_violated=f"LINE_MATH_MISMATCH ({row['sku']})",
                    expected_value=Decimal(f"{row['expected_line_total']:.2f}"),
                    reported_value=Decimal(f"{row['reported_line_total']:.2f}"),
                    variance=Decimal(f"{row['line_variance']:.2f}"),
                    source_file=str(row["source_file"]),
                )
            )

    for inv in invoices:
        computed_subtotal = sum((item.line_total for item in inv.line_items), Decimal("0.00"))
        subtotal_var = inv.reported_subtotal - computed_subtotal
        if abs(subtotal_var) > tolerance:
            discrepancies.append(
                DiscrepancyRecord(
                    invoice_id=inv.invoice_id,
                    vendor_name=inv.vendor_name,
                    rule_violated="SUBTOTAL_SUM_MISMATCH",
                    expected_value=computed_subtotal.quantize(Decimal("0.01")),
                    reported_value=inv.reported_subtotal.quantize(Decimal("0.01")),
                    variance=subtotal_var.quantize(Decimal("0.01")),
                    source_file=inv.source_file,
                )
            )

        expected_grand = inv.reported_subtotal + inv.reported_tax
        grand_var = inv.reported_grand_total - expected_grand
        if abs(grand_var) > tolerance:
            discrepancies.append(
                DiscrepancyRecord(
                    invoice_id=inv.invoice_id,
                    vendor_name=inv.vendor_name,
                    rule_violated="GRAND_TOTAL_MISMATCH",
                    expected_value=expected_grand.quantize(Decimal("0.01")),
                    reported_value=inv.reported_grand_total.quantize(Decimal("0.01")),
                    variance=grand_var.quantize(Decimal("0.01")),
                    source_file=inv.source_file,
                )
            )

    quarantined = {d.invoice_id for d in discrepancies}
    verified = {inv.invoice_id for inv in invoices if inv.invoice_id not in quarantined}

    return AuditBatchResult(
        invoices=invoices,
        discrepancies=discrepancies,
        verified_invoice_ids=verified,
        quarantined_invoice_ids=quarantined,
    )
