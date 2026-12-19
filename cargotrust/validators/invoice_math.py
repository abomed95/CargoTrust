"""Arithmetic consistency of invoices: lines, subtotal, tax, total (and VGM weights)."""

from __future__ import annotations

from dataclasses import dataclass, field

from cargotrust.findings import Finding

TOLERANCE = 0.02  # currency units, absorbs rounding


@dataclass
class LineItem:
    description: str
    quantity: float
    unit_price: float
    amount: float


@dataclass
class InvoiceFigures:
    lines: list[LineItem] = field(default_factory=list)
    subtotal: float | None = None
    tax_rate: float | None = None  # percent, e.g. 10.0
    tax_amount: float | None = None
    total: float | None = None
    currency: str | None = None


def _fmt(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ").replace(".", ",")


def check(fig: InvoiceFigures) -> list[Finding]:
    findings: list[Finding] = []
    for i, line in enumerate(fig.lines, 1):
        expected = round(line.quantity * line.unit_price, 2)
        if abs(expected - line.amount) > TOLERANCE:
            findings.append(Finding(
                "INVOICE_LINE_MISMATCH", "validators", "high",
                f"Ligne {i} (« {line.description[:40]} ») : {line.quantity:g} × "
                f"{_fmt(line.unit_price)} = {_fmt(expected)}, mais la facture indique "
                f"{_fmt(line.amount)}.",
                {"line": i, "quantity": line.quantity, "unit_price": line.unit_price,
                 "expected": expected, "found": line.amount},
            ))
    if fig.lines and fig.subtotal is not None:
        s = round(sum(line.amount for line in fig.lines), 2)
        if abs(s - fig.subtotal) > TOLERANCE:
            findings.append(Finding(
                "INVOICE_SUBTOTAL_MISMATCH", "validators", "high",
                f"La somme des lignes ({_fmt(s)}) ne correspond pas au sous-total "
                f"affiché ({_fmt(fig.subtotal)}).",
                {"sum_of_lines": s, "subtotal": fig.subtotal},
            ))
    if fig.subtotal is not None and fig.tax_rate is not None and fig.tax_amount is not None:
        t = round(fig.subtotal * fig.tax_rate / 100, 2)
        if abs(t - fig.tax_amount) > TOLERANCE:
            findings.append(Finding(
                "INVOICE_TAX_MISMATCH", "validators", "medium",
                f"Taxe incohérente : {fig.tax_rate:g} % de {_fmt(fig.subtotal)} = {_fmt(t)}, "
                f"le document indique {_fmt(fig.tax_amount)}.",
                {"expected_tax": t, "found": fig.tax_amount, "rate": fig.tax_rate},
            ))
    if fig.subtotal is not None and fig.total is not None:
        tax = fig.tax_amount or 0.0
        expected_total = round(fig.subtotal + tax, 2)
        if abs(expected_total - fig.total) > TOLERANCE:
            findings.append(Finding(
                "INVOICE_TOTAL_MISMATCH", "validators", "high",
                f"Total incohérent : sous-total {_fmt(fig.subtotal)} + taxe {_fmt(tax)} = "
                f"{_fmt(expected_total)}, mais le total affiché est {_fmt(fig.total)}.",
                {"expected_total": expected_total, "found": fig.total},
                "Demandez au fournisseur une facture corrigée par un canal connu avant tout paiement.",
            ))
    return findings


def check_vgm(tare_kg: float | None, cargo_kg: float | None, gross_kg: float | None) -> list[Finding]:
    """SOLAS VGM: verified gross mass = tare + cargo (method 2), within 1 kg."""
    if None in (tare_kg, cargo_kg, gross_kg):
        return []
    expected = tare_kg + cargo_kg
    if abs(expected - gross_kg) > 1.0:
        return [Finding(
            "VGM_WEIGHT_MISMATCH", "validators", "high",
            f"Masse brute vérifiée incohérente : tare {tare_kg:,.0f} kg + marchandise "
            f"{cargo_kg:,.0f} kg = {expected:,.0f} kg, le VGM déclare {gross_kg:,.0f} kg.".replace(",", " "),
            {"tare_kg": tare_kg, "cargo_kg": cargo_kg, "expected_gross_kg": expected,
             "declared_gross_kg": gross_kg},
            "Faites repeser ou vérifier la déclaration VGM auprès du chargeur.",
        )]
    return []
