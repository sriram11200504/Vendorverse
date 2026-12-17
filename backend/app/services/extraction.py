"""PDF invoice extraction with PyMuPDF.

Deterministic, layout-tolerant parsing of text-based invoices:
* words are grouped into visual rows by their y-coordinate,
* labelled header fields are read with regexes,
* line-item rows are parsed from both ends (sr-no, item code ... qty, uom, unit price, amount).

Nothing is ever invented: a field that cannot be read is returned as None and listed in
`missing_fields`. Scanned PDFs (no text layer) are rejected with a clear error; OCR is not implemented.
"""
from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import pymupdf as fitz  # PyMuPDF

REQUIRED_FIELDS = ["vendor_name", "invoice_number", "invoice_date", "po_number", "line_items", "total_amount"]

_AMOUNT = r"([0-9][0-9,]*\.[0-9]{2})"
_LABELS = {
    "invoice_number": r"Invoice\s*(?:No\.?|Number|#)\s*[:\-]?\s*(\S+)",
    "invoice_date": r"Invoice\s*Date\s*[:\-]?\s*([0-9]{1,2}[-/ ][A-Za-z0-9]{2,9}[-/ ][0-9]{4})",
    "due_date": r"Due\s*Date\s*[:\-]?\s*([0-9]{1,2}[-/ ][A-Za-z0-9]{2,9}[-/ ][0-9]{4})",
    "po_number": r"(?:PO|P\.O\.|Purchase\s*Order)\s*(?:No\.?|Number|Ref\.?)?\s*[:\-]\s*(\S+)",
    "vendor_id": r"Vendor\s*(?:Code|ID)\s*[:\-]?\s*(\S+)",
    "vendor_gstin": r"GSTIN\s*[:\-]?\s*([0-9]{2}[A-Z0-9]{13})",
    "payment_terms": r"Payment\s*Terms\s*[:\-]?\s*(.+)$",
}
_TOTALS = {
    "subtotal": r"^Sub\s*Total\s+" + _AMOUNT + r"$",
    "freight": r"^(?:Freight|Shipping|Transport)[^0-9]*" + _AMOUNT + r"$",
    "taxable_value": r"^Taxable\s*Value\s+" + _AMOUNT + r"$",
    "tax_amount": r"^(?:GST|IGST|CGST\s*\+\s*SGST|Tax)\b[^0-9]*?(?:[0-9.]+\s*%)?\s+" + _AMOUNT + r"$",
    "total_amount": r"^(?:Total\s*Amount|Grand\s*Total|Invoice\s*Total)[^0-9]*" + _AMOUNT + r"$",
}
_LINE_ROW = re.compile(
    r"^(\d{1,3})\s+([A-Z0-9][A-Z0-9\-/]{2,})\s+(.+?)\s+([0-9][0-9,]*(?:\.[0-9]+)?)\s+([A-Za-z]{2,6})\s+"
    + _AMOUNT + r"\s+" + _AMOUNT + r"$"
)


class ExtractionError(Exception):
    """Raised when a document cannot be read at all."""


def _dec(text: str | None) -> Decimal | None:
    if text is None:
        return None
    try:
        return Decimal(text.replace(",", "").strip())
    except InvalidOperation:
        return None


def _parse_date(text: str | None) -> str | None:
    if not text:
        return None
    text = text.strip().replace(" ", "-")
    for fmt in ("%d-%b-%Y", "%d-%B-%Y", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _rows(page: fitz.Page) -> list[str]:
    """Group words into visual rows (same baseline +-3pt), left to right."""
    words = page.get_text("words")
    words.sort(key=lambda w: (round(w[3]), w[0]))
    rows: list[list[tuple]] = []
    for w in words:
        if rows and abs(rows[-1][0][3] - w[3]) <= 3:
            rows[-1].append(w)
        else:
            rows.append([w])
    return [" ".join(x[4] for x in sorted(r, key=lambda x: x[0])) for r in rows]


def extract_invoice(pdf_bytes: bytes) -> dict[str, Any]:
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:  # corrupt / not a PDF
        raise ExtractionError(f"Could not open PDF: {exc}") from exc
    if doc.page_count == 0:
        raise ExtractionError("PDF has no pages.")
    if doc.page_count > 10:
        raise ExtractionError("PDF has more than 10 pages; not supported for invoices in this MVP.")

    rows: list[str] = []
    for page in doc:
        rows.extend(_rows(page))
    doc.close()

    full_text = "\n".join(rows)
    if len(full_text.strip()) < 40:
        raise ExtractionError(
            "No text layer found. This looks like a scanned/image PDF. OCR is not implemented in this MVP; "
            "please upload a text-based PDF."
        )

    out: dict[str, Any] = {k: None for k in _LABELS}
    for key, pattern in _LABELS.items():
        for row in rows:
            m = re.search(pattern, row, flags=re.IGNORECASE)
            if m:
                out[key] = m.group(1).strip().rstrip(",;")
                break

    # Vendor name: the first non-empty row above the "TAX INVOICE" title, else the very first row.
    vendor_name = None
    for i, row in enumerate(rows):
        if re.fullmatch(r"(TAX\s+)?INVOICE", row.strip(), flags=re.IGNORECASE):
            vendor_name = rows[0] if i > 0 else None
            break
    out["vendor_name"] = (vendor_name or (rows[0] if rows else None))
    if out["vendor_name"] and re.search(r"invoice", out["vendor_name"], re.IGNORECASE):
        out["vendor_name"] = None

    out["invoice_date"] = _parse_date(out["invoice_date"])
    out["due_date"] = _parse_date(out["due_date"])

    # Totals
    totals: dict[str, Decimal | None] = {k: None for k in _TOTALS}
    tax_rate = None
    for row in rows:
        for key, pattern in _TOTALS.items():
            if totals[key] is None:
                m = re.search(pattern, row.strip(), flags=re.IGNORECASE)
                if m:
                    totals[key] = _dec(m.group(1))
                    if key == "tax_amount":
                        rm = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*%", row)
                        tax_rate = _dec(rm.group(1)) if rm else None

    # Line items
    items = []
    for row in rows:
        m = _LINE_ROW.match(row.strip())
        if m:
            items.append(
                {
                    "line_no": int(m.group(1)),
                    "item_code": m.group(2),
                    "description": m.group(3).strip(),
                    "quantity": float(_dec(m.group(4)) or 0),
                    "uom": m.group(5),
                    "unit_price": float(_dec(m.group(6)) or 0),
                    "amount": float(_dec(m.group(7)) or 0),
                }
            )

    out.update(
        {
            "line_items": items,
            "subtotal": _f(totals["subtotal"]),
            "freight": _f(totals["freight"]) if totals["freight"] is not None else 0.0,
            "freight_present": totals["freight"] is not None,
            "taxable_value": _f(totals["taxable_value"]),
            "tax_rate": _f(tax_rate),
            "tax_amount": _f(totals["tax_amount"]),
            "total_amount": _f(totals["total_amount"]),
            "currency": "INR",
        }
    )
    out["missing_fields"] = [f for f in REQUIRED_FIELDS if not out.get(f)]
    out["warnings"] = validate_arithmetic(out)
    out["raw_text_preview"] = full_text[:4000]
    return out


def _f(d: Decimal | None) -> float | None:
    return float(d) if d is not None else None


def validate_arithmetic(inv: dict[str, Any]) -> list[str]:
    """Check the invoice's own arithmetic. Pure Decimal math, 1-rupee tolerance."""
    warnings: list[str] = []
    tol = Decimal("1.00")
    D = lambda x: Decimal(str(x)) if x is not None else None  # noqa: E731

    for li in inv.get("line_items", []):
        exp = D(li["quantity"]) * D(li["unit_price"])
        if abs(exp - D(li["amount"])) > tol:
            warnings.append(f"Line {li['line_no']} ({li['item_code']}): qty x price = {exp:.2f} but amount shows {li['amount']:.2f}")

    if inv.get("line_items") and inv.get("subtotal") is not None:
        s = sum(D(li["amount"]) for li in inv["line_items"])
        if abs(s - D(inv["subtotal"])) > tol:
            warnings.append(f"Sum of line amounts {s:.2f} does not equal Sub Total {inv['subtotal']:.2f}")

    if inv.get("subtotal") is not None and inv.get("taxable_value") is not None:
        exp = D(inv["subtotal"]) + D(inv.get("freight") or 0)
        if abs(exp - D(inv["taxable_value"])) > tol:
            warnings.append(f"Sub Total + Freight = {exp:.2f} but Taxable Value shows {inv['taxable_value']:.2f}")

    if inv.get("taxable_value") is not None and inv.get("tax_rate") is not None and inv.get("tax_amount") is not None:
        exp = (D(inv["taxable_value"]) * D(inv["tax_rate"]) / 100).quantize(Decimal("0.01"))
        if abs(exp - D(inv["tax_amount"])) > tol:
            warnings.append(f"GST @ {inv['tax_rate']}% on {inv['taxable_value']:.2f} = {exp:.2f} but invoice shows {inv['tax_amount']:.2f}")

    if inv.get("taxable_value") is not None and inv.get("tax_amount") is not None and inv.get("total_amount") is not None:
        exp = D(inv["taxable_value"]) + D(inv["tax_amount"])
        if abs(exp - D(inv["total_amount"])) > tol:
            warnings.append(f"Taxable Value + GST = {exp:.2f} but Total shows {inv['total_amount']:.2f}")
    return warnings
