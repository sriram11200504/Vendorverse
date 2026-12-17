"""Deterministic three-way matching: Invoice vs Purchase Order vs Goods Receipt Note.

All money math uses Decimal. The LLM never computes or validates amounts; it only receives
the results of this module.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

TOL = Decimal("1.00")  # 1 rupee rounding tolerance
PRICE_TOL = Decimal("0.01")

CATEGORY = {
    "price_mismatch": "Pricing",
    "quantity_mismatch": "Quantity",
    "unexpected_line_item": "Quantity",
    "unexpected_freight": "Charges",
    "freight_over_allowance": "Charges",
    "tax_rate_mismatch": "Tax",
    "tax_amount_error": "Tax",
    "arithmetic_error": "Tax",
    "missing_po": "Documentation",
    "missing_grn": "Documentation",
    "missing_fields": "Documentation",
    "duplicate_invoice": "Integrity",
    "possible_duplicate": "Integrity",
    "vendor_mismatch": "Integrity",
    "unknown_vendor": "Integrity",
}

TITLES = {
    "price_mismatch": "Unit price differs from PO",
    "quantity_mismatch": "Invoiced quantity exceeds goods received",
    "unexpected_line_item": "Line item not on purchase order",
    "unexpected_freight": "Unexpected freight charge",
    "freight_over_allowance": "Freight exceeds PO allowance",
    "tax_rate_mismatch": "GST rate differs from PO",
    "tax_amount_error": "GST amount miscalculated",
    "arithmetic_error": "Invoice arithmetic does not add up",
    "missing_po": "Purchase order not found",
    "missing_grn": "No goods receipt recorded",
    "missing_fields": "Required fields missing from invoice",
    "duplicate_invoice": "Duplicate invoice number",
    "possible_duplicate": "Possible duplicate (same amount, recent)",
    "vendor_mismatch": "Vendor identity mismatch",
    "unknown_vendor": "Vendor not in vendor master",
}


def D(x: Any) -> Decimal:
    return Decimal(str(x if x is not None else 0))


def money(x: Decimal) -> float:
    return float(x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def norm_invoice_no(s: str | None) -> str:
    return re.sub(r"[\s\-_/]", "", (s or "").upper())


def _severity(etype: str, diff: Decimal | None) -> str:
    if etype in {"duplicate_invoice", "missing_po", "vendor_mismatch", "unknown_vendor"}:
        return "high"
    if etype in {"missing_fields", "missing_grn", "possible_duplicate", "arithmetic_error"}:
        return "medium"
    d = abs(diff or Decimal(0))
    if d >= 25000:
        return "high"
    if d >= 5000:
        return "medium"
    return "low"


def _exc(etype: str, description: str, expected: Any = None, actual: Any = None, difference: Decimal | None = None,
         evidence: list[str] | None = None, line_ref: str | None = None) -> dict[str, Any]:
    return {
        "type": etype,
        "category": CATEGORY[etype],
        "title": TITLES[etype],
        "severity": _severity(etype, difference),
        "description": description,
        "expected": expected,
        "actual": actual,
        "difference": money(difference) if difference is not None else None,
        "evidence": evidence or [],
        "line_ref": line_ref,
    }


def three_way_match(
    invoice: dict[str, Any],
    vendor: dict[str, Any] | None,
    vendor_issues: list[str],
    po: dict[str, Any] | None,
    grns: list[dict[str, Any]],
    prior_invoices: list[dict[str, Any]],
) -> dict[str, Any]:
    exceptions: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []

    def check(name: str, passed: bool, detail: str) -> None:
        checks.append({"check": name, "passed": passed, "detail": detail})

    inv_no = invoice.get("invoice_number")

    # 0. Extraction completeness / arithmetic
    missing = invoice.get("missing_fields") or []
    check("Required fields present", not missing, "All required fields extracted" if not missing else f"Missing: {', '.join(missing)}")
    if missing:
        exceptions.append(_exc("missing_fields", f"Could not read: {', '.join(missing)}. Values were not guessed.",
                               evidence=["Extraction output"]))
    warn = invoice.get("warnings") or []
    check("Invoice arithmetic consistent", not warn, "Line, subtotal, GST and total agree" if not warn else "; ".join(warn))
    if warn:
        exceptions.append(_exc("arithmetic_error", "; ".join(warn), evidence=warn))

    # 1. Vendor identity
    if vendor is None:
        check("Vendor in vendor master", False, "No vendor master record matched code, GSTIN or name")
        exceptions.append(_exc("unknown_vendor", f"Invoice vendor '{invoice.get('vendor_name')}' (code {invoice.get('vendor_id') or 'n/a'}, "
                                                 f"GSTIN {invoice.get('vendor_gstin') or 'n/a'}) is not in the vendor master.",
                               actual=invoice.get("vendor_name"), evidence=["Vendor master lookup"]))
    else:
        check("Vendor in vendor master", True, f"{vendor['name']} ({vendor['id']})")
        if vendor_issues:
            exceptions.append(_exc("vendor_mismatch", "; ".join(vendor_issues), expected=vendor["name"],
                                   actual=invoice.get("vendor_name"), evidence=vendor_issues))
        check("Vendor identity consistent", not vendor_issues, "Code, GSTIN and name agree" if not vendor_issues else "; ".join(vendor_issues))

    # 2. Duplicates
    dup = None
    if vendor and inv_no:
        for p in prior_invoices:
            if p["vendor_id"] == vendor["id"] and norm_invoice_no(p["invoice_number"]) == norm_invoice_no(inv_no):
                dup = p
                break
    check("Not a duplicate", dup is None, "No prior invoice with this number" if dup is None else f"Same number as {dup['id']} ({dup['invoice_date']})")
    if dup:
        exceptions.append(_exc("duplicate_invoice", f"Invoice number {inv_no} was already received from this vendor on {dup['invoice_date']} "
                                                    f"(record {dup['id']}, status {dup['status']}).",
                               expected="Unique invoice number", actual=inv_no, difference=D(invoice.get("total_amount")),
                               evidence=[f"Prior record {dup['id']}: total {dup['total_amount']}"]))
    elif vendor and invoice.get("total_amount") and invoice.get("invoice_date"):
        for p in prior_invoices:
            if p["vendor_id"] == vendor["id"] and p.get("total_amount") and abs(D(p["total_amount"]) - D(invoice["total_amount"])) <= TOL:
                try:
                    days = abs((date.fromisoformat(invoice["invoice_date"]) - date.fromisoformat(p["invoice_date"])).days)
                except (TypeError, ValueError):
                    continue
                if days <= 30:
                    exceptions.append(_exc("possible_duplicate", f"Same total as {p['invoice_number']} ({p['invoice_date']}), {days} days apart.",
                                           actual=invoice["total_amount"], evidence=[f"Prior record {p['id']}"]))
                    break

    # 3. Purchase order
    line_rows: list[dict[str, Any]] = []
    totals: dict[str, Any] = {}
    if po is None:
        check("Purchase order exists", False, f"PO '{invoice.get('po_number') or 'not stated'}' not found")
        exceptions.append(_exc("missing_po", f"Invoice references PO '{invoice.get('po_number') or 'none'}', which does not exist in the PO register.",
                               expected="Valid PO", actual=invoice.get("po_number"), difference=D(invoice.get("total_amount")),
                               evidence=["PO register lookup"]))
    else:
        check("Purchase order exists", True, f"{po['po_number']} dated {po['po_date']}")
        if vendor and po["vendor_id"] != vendor["id"]:
            exceptions.append(_exc("vendor_mismatch", f"PO {po['po_number']} was raised on vendor {po['vendor_id']}, but the invoice is from {vendor['id']}.",
                                   expected=po["vendor_id"], actual=vendor["id"], evidence=[f"PO {po['po_number']} vendor"]))
            check("PO vendor matches invoice vendor", False, f"PO vendor {po['vendor_id']} vs invoice vendor {vendor['id']}")
        elif vendor:
            check("PO vendor matches invoice vendor", True, po["vendor_id"])

    # 4. GRN
    accepted: dict[str, Decimal] = {}
    for g in grns:
        for gl in g["lines"]:
            accepted[gl["item_code"]] = accepted.get(gl["item_code"], Decimal(0)) + D(gl.get("quantity_accepted", gl.get("quantity_received")))
    if po is not None:
        if not grns:
            check("Goods receipt recorded", False, f"No GRN against {po['po_number']}")
            exceptions.append(_exc("missing_grn", f"No goods receipt note exists for {po['po_number']}. Goods may not have been received or GRN not yet posted.",
                                   expected="GRN posted", actual="None", evidence=["GRN register lookup"]))
        else:
            check("Goods receipt recorded", True, ", ".join(f"{g['grn_number']} ({g['received_date']})" for g in grns))

    # 5. Line-level comparison
    if po is not None:
        po_lines = {l["item_code"]: l for l in po["lines"]}
        exp_sub = Decimal(0)
        seen = set()
        for li in invoice.get("line_items", []):
            code = li["item_code"]
            pl = po_lines.get(code)
            row = {
                "item_code": code,
                "description": li["description"],
                "invoice_qty": li["quantity"],
                "invoice_price": li["unit_price"],
                "invoice_amount": li["amount"],
                "po_qty": pl["quantity"] if pl else None,
                "po_price": pl["unit_price"] if pl else None,
                "grn_qty": float(accepted[code]) if code in accepted else (None if not grns else 0.0),
                "qty_status": "ok",
                "price_status": "ok",
            }
            if pl is None:
                row["qty_status"] = row["price_status"] = "not_on_po"
                exceptions.append(_exc("unexpected_line_item", f"'{li['description']}' ({code}) is not on {po['po_number']}.",
                                       expected="Item on PO", actual=code, difference=D(li["amount"]), line_ref=code,
                                       evidence=[f"Invoice line {li['line_no']}: {li['quantity']} x {li['unit_price']}"]))
                line_rows.append(row)
                continue
            seen.add(code)
            inv_q, inv_p, po_p = D(li["quantity"]), D(li["unit_price"]), D(pl["unit_price"])
            if abs(inv_p - po_p) > PRICE_TOL:
                row["price_status"] = "mismatch"
                diff = (inv_p - po_p) * inv_q
                exceptions.append(_exc("price_mismatch", f"{li['description']}: invoiced at {money(inv_p)} per {li['uom']} vs PO price {money(po_p)}.",
                                       expected=money(po_p), actual=money(inv_p), difference=diff, line_ref=code,
                                       evidence=[f"PO {po['po_number']} line {code}: {pl['quantity']} x {pl['unit_price']}",
                                                 f"Invoice line {li['line_no']}: {li['quantity']} x {li['unit_price']}"]))
            cap = accepted.get(code) if grns else D(pl["quantity"])
            cap = min(cap, D(pl["quantity"])) if cap is not None else D(pl["quantity"])
            if grns and inv_q > cap:
                row["qty_status"] = "mismatch"
                diff = (inv_q - cap) * inv_p
                exceptions.append(_exc("quantity_mismatch", f"{li['description']}: invoiced {li['quantity']} {li['uom']} but only {float(cap)} accepted on GRN.",
                                       expected=float(cap), actual=li["quantity"], difference=diff, line_ref=code,
                                       evidence=[f"GRN accepted qty {float(cap)}", f"Invoice qty {li['quantity']}"]))
            elif not grns and inv_q > D(pl["quantity"]):
                row["qty_status"] = "mismatch"
                exceptions.append(_exc("quantity_mismatch", f"{li['description']}: invoiced {li['quantity']} exceeds PO quantity {pl['quantity']}.",
                                       expected=pl["quantity"], actual=li["quantity"], difference=(inv_q - D(pl['quantity'])) * inv_p, line_ref=code))
            exp_sub += min(inv_q, cap) * po_p
            line_rows.append(row)

        # Freight
        inv_freight = D(invoice.get("freight"))
        allowed = D(po.get("freight_allowed", 0))
        if inv_freight > TOL:
            if allowed <= 0:
                exceptions.append(_exc("unexpected_freight", f"Invoice charges freight of {money(inv_freight)}, but {po['po_number']} has no freight line "
                                                             f"(terms: {po.get('freight_terms', 'not stated')}).",
                                       expected=0.0, actual=money(inv_freight), difference=inv_freight,
                                       evidence=[f"PO freight terms: {po.get('freight_terms', 'n/a')}", f"PO freight allowance: {money(allowed)}",
                                                 f"Invoice freight line: {money(inv_freight)}"]))
            elif inv_freight - allowed > TOL:
                exceptions.append(_exc("freight_over_allowance", f"Freight {money(inv_freight)} exceeds PO allowance {money(allowed)}.",
                                       expected=money(allowed), actual=money(inv_freight), difference=inv_freight - allowed,
                                       evidence=[f"PO freight allowance: {money(allowed)}"]))
        check("Freight as per PO", not any(e["type"] in {"unexpected_freight", "freight_over_allowance"} for e in exceptions),
              f"Invoice freight {money(inv_freight)}, PO allowance {money(allowed)}")
        exp_freight = min(inv_freight, allowed)

        # Tax
        po_rate = D(po.get("tax_rate", 18))
        inv_rate = D(invoice["tax_rate"]) if invoice.get("tax_rate") is not None else None
        taxable = D(invoice.get("taxable_value") or (D(invoice.get("subtotal")) + inv_freight))
        if inv_rate is not None and inv_rate != po_rate:
            exceptions.append(_exc("tax_rate_mismatch", f"Invoice applies GST @ {inv_rate}% but the PO specifies {po_rate}%.",
                                   expected=f"{po_rate}%", actual=f"{inv_rate}%", difference=taxable * (inv_rate - po_rate) / 100,
                                   evidence=[f"PO GST rate {po_rate}%", f"Invoice GST line @ {inv_rate}%"]))
        check("GST rate as per PO", inv_rate is None or inv_rate == po_rate, f"Invoice {inv_rate}% vs PO {po_rate}%")

        exp_taxable = exp_sub + exp_freight
        exp_tax = (exp_taxable * po_rate / 100).quantize(Decimal("0.01"))
        exp_total = exp_taxable + exp_tax
        inv_total = D(invoice.get("total_amount"))
        po_sub = sum(D(l["quantity"]) * D(l["unit_price"]) for l in po["lines"])
        grn_value = sum(min(accepted.get(c, Decimal(0)), D(l["quantity"])) * D(l["unit_price"]) for c, l in po_lines.items()) if grns else None
        totals = {
            "po_subtotal": money(po_sub),
            "po_freight_allowed": money(allowed),
            "po_tax_rate": float(po_rate),
            "grn_value": money(grn_value) if grn_value is not None else None,
            "invoice_subtotal": invoice.get("subtotal"),
            "invoice_freight": money(inv_freight),
            "invoice_taxable": money(taxable),
            "invoice_tax": invoice.get("tax_amount"),
            "invoice_total": money(inv_total),
            "expected_taxable": money(exp_taxable),
            "expected_tax": money(exp_tax),
            "expected_total": money(exp_total),
            "taxable_variance": money(taxable - exp_taxable),
            "total_variance": money(inv_total - exp_total),
        }
        for code, pl in po_lines.items():
            if code not in seen:
                line_rows.append({"item_code": code, "description": pl["description"], "invoice_qty": None, "invoice_price": None,
                                  "invoice_amount": None, "po_qty": pl["quantity"], "po_price": pl["unit_price"],
                                  "grn_qty": float(accepted.get(code, 0)) if grns else None, "qty_status": "not_invoiced", "price_status": "not_invoiced"})

    sev_rank = {"high": 0, "medium": 1, "low": 2}
    exceptions.sort(key=lambda e: (sev_rank[e["severity"]], -(abs(e["difference"] or 0))))
    for i, e in enumerate(exceptions, 1):
        e["id"] = f"EX-{i:02d}"

    return {
        "status": "matched" if not exceptions else "exception",
        "exception_types": sorted({e["type"] for e in exceptions}),
        "exceptions": exceptions,
        "checks": checks,
        "lines": line_rows,
        "totals": totals,
        "po_number": po["po_number"] if po else invoice.get("po_number"),
        "grn_numbers": [g["grn_number"] for g in grns],
    }
