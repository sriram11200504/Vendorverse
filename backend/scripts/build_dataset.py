"""Generate the internally consistent synthetic dataset and invoice PDFs.

ALL DATA IS FICTIONAL: company, vendors, GSTINs, people and amounts are synthetic demo data.

Outputs:
  data/seed.json                          vendors, POs, GRNs, historical invoices + resolutions
  data/invoices/historical/*.pdf          12 historical invoices (loaded by the seed script)
  data/invoices/demo/*.pdf                3 live-demo invoices
  data/invoices/scenarios/*.pdf           8 edge-case invoices
  data/invoices/testing/*.pdf             11 extra test invoices (T01-T11)
  data/invoices/manifest.json             descriptions shown in the UI

Run:  python -m scripts.build_dataset                  (everything)
      python -m scripts.build_dataset --only-testing   (testing pack + reference data only)
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pymupdf as fitz  # PyMuPDF

REPO = Path(__file__).resolve().parents[2]
DATA = REPO / "data"

COMPANY = {
    "name": "Deccan Precision Components Pvt. Ltd.",
    "address": ["Plot 42, IDA Pashamylaram, Patancheru Mandal", "Sangareddy District, Telangana 502307"],
    "gstin": "36AADCD7712M1Z3",
}

VENDORS = [
    {"id": "V-1001", "name": "Sri Lakshmi Industrial Supplies", "city": "Hyderabad",
     "address": ["Plot 17, Phase II, IDA Balanagar", "Hyderabad, Telangana 500037"], "gstin": "36AAKFS4821K1Z5",
     "category": "Machine parts & bearings", "payment_terms": "Net 45 days", "net_days": 45,
     "freight_terms": "FOR Destination - freight included in unit price", "contact_name": "K. Srinivas Rao",
     "contact_email": "accounts@srilakshmi-industrial.example", "onboarded_on": "2023-04-12", "tax_label": "GST", "bank": "HDFC Bank, A/c ending 4421"},
    {"id": "V-1002", "name": "Godavari Packaging Solutions", "city": "Rajahmundry",
     "address": ["D.No 4-12, Industrial Estate", "Rajahmundry, Andhra Pradesh 533101"], "gstin": "37AAHCG7310P1Z8",
     "category": "Corrugated & export packaging", "payment_terms": "Net 30 days", "net_days": 30,
     "freight_terms": "FOR Destination - freight included in unit price", "contact_name": "P. Venkata Ramana",
     "contact_email": "billing@godavaripack.example", "onboarded_on": "2022-11-03", "tax_label": "IGST", "bank": "State Bank of India, A/c ending 7810"},
    {"id": "V-1003", "name": "Nizam Fasteners & Tools", "city": "Hyderabad",
     "address": ["Shed 9, IDA Jeedimetla", "Hyderabad, Telangana 500055"], "gstin": "36AABFN2290Q1Z2",
     "category": "Fasteners & cutting tools", "payment_terms": "Net 60 days", "net_days": 60,
     "freight_terms": "Ex-Works - freight billed at actuals up to the PO freight allowance", "contact_name": "Mohd. Arif Khan",
     "contact_email": "accounts@nizamfasteners.example", "onboarded_on": "2021-07-19", "tax_label": "GST", "bank": "ICICI Bank, A/c ending 2290"},
    {"id": "V-1004", "name": "Kakatiya Hydraulics Pvt. Ltd.", "city": "Warangal",
     "address": ["Survey No. 112, Mamidipally", "Warangal, Telangana 506166"], "gstin": "36AAICK5567H1Z9",
     "category": "Hydraulic cylinders & fittings", "payment_terms": "Net 45 days", "net_days": 45,
     "freight_terms": "FOR Destination - freight included in unit price", "contact_name": "B. Raghavendra",
     "contact_email": "finance@kakatiyahydraulics.example", "onboarded_on": "2026-11-28", "tax_label": "GST", "bank": "Axis Bank, A/c ending 5567"},
]
V = {v["id"]: v for v in VENDORS}

ITEMS = {
    "BRG-7014": ("Spindle bearing SKF 7014", "Nos"), "GRL-1200": ("Hardened guide rail 1200mm", "Nos"),
    "CPM-050": ("Coolant pump 0.5 HP", "Nos"), "BRG-32210": ("Taper roller bearing 32210", "Nos"),
    "BSC-2580": ("Ball screw 25mm x 800mm", "Nos"), "LMB-20": ("Linear motion block 20mm", "Nos"),
    "CHK-160": ("3-jaw lathe chuck 160mm", "Nos"),
    "CTN-3PLY": ("3-ply carton 400x300x300", "Nos"), "CTN-5PLY": ("5-ply export carton 600x400x400", "Nos"),
    "STR-PP12": ("PP strapping roll 12mm", "Roll"), "FOAM-EPE": ("EPE foam sheet 10mm", "Sheet"),
    "PLT-HT": ("Heat-treated wooden pallet", "Nos"),
    "HXB-M12": ("Hex bolt M12x60 Gr 8.8", "Nos"), "HXN-M12": ("Hex nut M12 Gr 8", "Nos"),
    "DRL-HSS10": ("HSS drill bit 10mm", "Nos"), "END-C12": ("Carbide end mill 12mm", "Nos"),
    "WSH-M12": ("Spring washer M12", "Nos"),
    "HYC-63": ("Hydraulic cylinder 63mm bore", "Nos"), "HHK-38": ("Hydraulic hose kit 3/8in", "Set"),
    # New-vendor journey (Nallamala Hydraulics)
    "PMP-GR20": ("Gear pump 20 cc/rev", "Nos"), "VLV-DC10": ("Directional control valve NG10", "Nos"),
    "SEL-63": ("Cylinder seal kit 63mm", "Set"), "FIL-RL10": ("Return-line filter element 10 micron", "Nos"),
    "PRG-250": ("Pressure gauge 0-250 bar", "Nos"),
}

# PO: (po_number, vendor, po_date, [(code, qty, po_price)], freight_allowed, grn)  grn: (grn_no, date, {code: accepted}) or None
POS = [
    ("PO-2026-0142", "V-1001", "2026-07-20", [("BRG-7014", 40, 4500), ("LMB-20", 30, 2650)], 0, ("GRN-2026-0388", "2026-08-01", {})),
    ("PO-2026-0167", "V-1001", "2026-08-10", [("BRG-32210", 40, 1780), ("GRL-1200", 20, 3000)], 0, ("GRN-2026-0431", "2026-08-25", {})),
    ("PO-2026-0189", "V-1001", "2026-09-15", [("CHK-160", 5, 18400), ("CPM-050", 12, 3000)], 0, ("GRN-2026-0476", "2026-09-27", {})),
    ("PO-2026-0204", "V-1001", "2026-10-12", [("BSC-2580", 10, 7100), ("BRG-7014", 20, 4500)], 0, ("GRN-2026-0519", "2026-10-24", {})),
    ("PO-2026-0151", "V-1002", "2026-07-28", [("CTN-5PLY", 2000, 82), ("STR-PP12", 40, 640)], 0, ("GRN-2026-0402", "2026-08-09", {})),
    ("PO-2026-0172", "V-1002", "2026-08-22", [("CTN-3PLY", 5000, 35), ("FOAM-EPE", 300, 48)], 0, ("GRN-2026-0447", "2026-09-02", {})),
    ("PO-2026-0193", "V-1002", "2026-09-24", [("CTN-5PLY", 1500, 82), ("PLT-HT", 40, 1150)], 0, ("GRN-2026-0488", "2026-10-05", {})),
    ("PO-2026-0215", "V-1002", "2026-10-28", [("CTN-3PLY", 5000, 35)], 0, ("GRN-2026-0534", "2026-11-07", {"CTN-3PLY": 4600})),
    ("PO-2026-0158", "V-1003", "2026-08-05", [("HXB-M12", 3000, 14), ("HXN-M12", 3000, 4)], 2500, ("GRN-2026-0419", "2026-08-17", {})),
    ("PO-2026-0198", "V-1003", "2026-09-29", [("DRL-HSS10", 60, 185), ("END-C12", 24, 1650)], 1800, ("GRN-2026-0495", "2026-10-11", {})),
    ("PO-2026-0221", "V-1003", "2026-11-03", [("HXB-M12", 4000, 14), ("WSH-M12", 4000, 1.5)], 2200, ("GRN-2026-0541", "2026-11-15", {})),
    # live demo
    ("PO-2026-0231", "V-1001", "2026-11-18", [("BRG-7014", 60, 4500), ("GRL-1200", 40, 3000), ("CPM-050", 20, 3000)], 0, ("GRN-2026-0562", "2026-11-29", {})),
    ("PO-2026-0258", "V-1001", "2026-12-01", [("BRG-32210", 100, 1780), ("BSC-2580", 20, 7100)], 0, ("GRN-2026-0589", "2026-12-11", {})),
    ("PO-2026-0263", "V-1004", "2026-12-02", [("HYC-63", 8, 14500), ("HHK-38", 10, 2400)], 0, ("GRN-2026-0593", "2026-12-12", {})),
    # scenarios
    ("PO-2026-0270", "V-1003", "2026-11-25", [("END-C12", 30, 1650), ("DRL-HSS10", 100, 185)], 2000, ("GRN-2026-0577", "2026-12-06", {})),
    ("PO-2026-0272", "V-1002", "2026-11-26", [("CTN-3PLY", 4000, 35), ("FOAM-EPE", 200, 48)], 0, ("GRN-2026-0580", "2026-12-05", {})),
    ("PO-2026-0274", "V-1003", "2026-11-27", [("HXB-M12", 2000, 14), ("HXN-M12", 2000, 4)], 1500, ("GRN-2026-0583", "2026-12-07", {"HXB-M12": 1800})),
    ("PO-2026-0276", "V-1003", "2026-12-01", [("WSH-M12", 5000, 1.5), ("HXN-M12", 5000, 4)], 1200, None),
    ("PO-2026-0278", "V-1002", "2026-12-02", [("STR-PP12", 60, 640)], 0, ("GRN-2026-0591", "2026-12-12", {})),
    # testing pack (T01-T11)
    ("PO-2026-0285", "V-1002", "2026-12-03", [("CTN-5PLY", 1200, 82)], 0, ("GRN-2026-0602", "2026-12-13", {})),
    ("PO-2026-0287", "V-1001", "2026-12-04", [("BRG-7014", 30, 4500)], 0, ("GRN-2026-0605", "2026-12-14", {})),
    ("PO-2026-0289", "V-1003", "2026-12-04", [("END-C12", 20, 1650), ("DRL-HSS10", 80, 185)], 2000, ("GRN-2026-0607", "2026-12-14", {})),
    ("PO-2026-0291", "V-1004", "2026-12-05", [("HYC-63", 4, 14500), ("HHK-38", 6, 2400)], 0, ("GRN-2026-0609", "2026-12-15", {})),
    ("PO-2026-0293", "V-1004", "2026-12-06", [("HYC-63", 6, 14500), ("HHK-38", 12, 2400)], 0, ("GRN-2026-0611", "2026-12-15", {})),
    ("PO-2026-0295", "V-1003", "2026-12-06", [("HXB-M12", 1000, 14), ("HXN-M12", 1000, 4)], 1500, ("GRN-2026-0613", "2026-12-16", {})),
    ("PO-2026-0299", "V-1001", "2026-12-07", [("CHK-160", 3, 18400), ("CPM-050", 6, 3000)], 0, ("GRN-2026-0615", "2026-12-16", {})),
    ("PO-2026-0301", "V-1002", "2026-12-08", [("CTN-3PLY", 3000, 35), ("STR-PP12", 20, 640)], 0, ("GRN-2026-0617", "2026-12-16", {"CTN-3PLY": 2750})),
    ("PO-2026-0303", "V-1001", "2026-12-08", [("LMB-20", 25, 2650), ("GRL-1200", 10, 3000)], 0, ("GRN-2026-0619", "2026-12-17", {})),
]

# Not in the vendor master: used only to render the "unknown vendor" test invoice.
UNLISTED_VENDORS = {
    "X-CHARMINAR": {"id": "CE-221", "name": "Charminar Electricals & Controls", "address": ["5-9-22, Abids Road", "Hyderabad, Telangana 500001"],
                    "gstin": "36AAGCC4410L1Z6", "contact_email": "accounts@charminar-electricals.example", "payment_terms": "Net 30 days",
                    "net_days": 30, "tax_label": "GST", "bank": "Canara Bank, A/c ending 4410"},
}

# ---- New-vendor journey: a supplier procurement has started buying from, but AP has never set up in the vendor master.
NALLAMALA = {"id": "NHT-064", "name": "Nallamala Hydraulics & Tools", "address": ["Plot 112, IDA Cherlapally", "Hyderabad, Telangana 500051"],
             "gstin": "36AAFCN5182H1Z7", "contact_email": "accounts@nallamalahydraulics.example", "payment_terms": "Net 30 days",
             "net_days": 30, "tax_label": "GST", "bank": "State Bank of India, A/c ending 5182"}
UNLISTED_VENDORS["X-NALLAMALA"] = NALLAMALA
UNLISTED_VENDORS["X-NALLAMALA-TYPO"] = {**NALLAMALA, "gstin": "36AAFCN5182H1Z8"}  # one character wrong

# POs raised before the vendor exists in the master: vendor_id is empty, the supplier is identified by GSTIN.
# (po_number, po_date, [(code, qty, price)], grn) grn: (grn_no, date, {code: accepted}) or None
PROSPECT_POS = [
    ("PO-2026-0331", "2026-12-01", [("PMP-GR20", 4, 6200), ("VLV-DC10", 6, 3850)], ("GRN-2026-0631", "2026-12-06", {})),
    ("PO-2026-0333", "2026-12-02", [("VLV-DC10", 10, 3850)], ("GRN-2026-0633", "2026-12-08", {})),
    ("PO-2026-0335", "2026-12-03", [("SEL-63", 40, 780)], ("GRN-2026-0635", "2026-12-09", {})),
    ("PO-2026-0337", "2026-12-04", [("FIL-RL10", 50, 640)], ("GRN-2026-0637", "2026-12-10", {"FIL-RL10": 42})),
    ("PO-2026-0339", "2026-12-05", [("PRG-250", 30, 520), ("SEL-63", 20, 780)], ("GRN-2026-0639", "2026-12-11", {})),
    ("PO-2026-0341", "2026-12-06", [("PMP-GR20", 3, 6200)], ("GRN-2026-0641", "2026-12-12", {})),
    ("PO-2026-0343", "2026-12-08", [("VLV-DC10", 8, 3850)], None),
    ("PO-2026-0345", "2026-12-09", [("VLV-DC10", 12, 3850), ("PRG-250", 10, 520)], ("GRN-2026-0645", "2026-12-14", {})),
    ("PO-2026-0347", "2026-12-10", [("SEL-63", 30, 780)], ("GRN-2026-0647", "2026-12-15", {})),
    ("PO-2026-0349", "2026-12-11", [("PMP-GR20", 2, 6200), ("FIL-RL10", 20, 640)], ("GRN-2026-0649", "2026-12-16", {})),
]
PROSPECT_FREIGHT_TERMS = "FOR Destination - freight included in unit price"

# (key, vendor, invoice_no, date, po, [(code, qty, price)], freight, tax_rate, what it tests, total_override)
NEW_VENDOR_JOURNEY = [
    ("J01", "X-NALLAMALA", "NHT/26-27/0101", "2026-12-08", "PO-2026-0331", [("PMP-GR20", 4, 6200), ("VLV-DC10", 6, 3850)], 0, 18,
     "FIRST invoice. Vendor not in the database: review & add it. After adding, the invoice matches perfectly", None),
    ("J02", "X-NALLAMALA", "NHT/26-27/0108", "2026-12-10", "PO-2026-0333", [("VLV-DC10", 10, 4100)], 0, 18,
     "Price mistake: valve billed at 4,100 vs PO 3,850 (overbilled 2,500 + GST)", None),
    ("J03", "X-NALLAMALA", "NHT/26-27/0101", "2026-12-12", "PO-2026-0331", [("PMP-GR20", 4, 6200), ("VLV-DC10", 6, 3850)], 0, 18,
     "Duplicate: J01 sent again with the same invoice number and a new date", None),
    ("J04", "X-NALLAMALA", "NHT/26-27/0115", "2026-12-11", "PO-2026-0335", [("SEL-63", 40, 780)], 3500, 18,
     "Freight charged (3,500) although PO terms are FOR destination", None),
    ("J05", "X-NALLAMALA", "NHT/26-27/0119", "2026-12-12", "PO-2026-0337", [("FIL-RL10", 50, 640)], 0, 18,
     "Short delivery: 50 filters billed, stores accepted only 42", None),
    ("J06", "X-NALLAMALA", "NHT/26-27/0124", "2026-12-13", "PO-2026-0339", [("PRG-250", 30, 520), ("SEL-63", 20, 780)], 0, 18,
     "Arithmetic error: printed total is 1,000 more than lines + GST", "PLUS_1000"),
    ("J07", "X-NALLAMALA", "NHT/26-27/0127", "2026-12-14", "PO-2026-0341", [("PMP-GR20", 3, 6200), ("FIL-RL10", 10, 640)], 0, 18,
     "Item not on the PO: 10 filter elements added to a pumps-only order", None),
    ("J08", "X-NALLAMALA", "NHT/26-27/0131", "2026-12-15", "PO-2026-0343", [("VLV-DC10", 8, 3850)], 0, 18,
     "Billed before delivery: no goods receipt (GRN) exists yet for this PO", None),
    ("J09", "X-NALLAMALA", "NHT/26-27/0136", "2026-12-16", "PO-2026-0345", [("VLV-DC10", 12, 4100), ("PRG-250", 10, 520)], 0, 18,
     "SAME price mistake again (valve 4,100). Resolve J02 first: Deja vu should recall it", None),
    ("J10", "X-NALLAMALA-TYPO", "NHT/26-27/0140", "2026-12-16", "PO-2026-0347", [("SEL-63", 30, 780)], 0, 18,
     "Identity check: GSTIN printed with one wrong character (...Z8 instead of ...Z7)", None),
    ("J11", "X-NALLAMALA", "NHT/26-27/0144", "2026-12-17", "PO-2026-0349", [("PMP-GR20", 2, 6200), ("FIL-RL10", 20, 640)], 0, 18,
     "Clean invoice: everything matches. Approve it as good behaviour", None),
]

# Testing pack: (key, vendor, invoice_no, date, po, [(code, qty, price)], freight, tax_rate, description, total_override)
TESTING = [
    ("T01", "V-1002", "GPS/26-27/1338", "2026-12-16", "PO-2026-0285", [("CTN-5PLY", 1200, 82)], 7600, 18,
     "Godavari's THIRD unsupported freight charge (INR 7,600). Déjà vu should show two earlier credit notes", None),
    ("T02", "V-1001", "SLIS/26-27/0471", "2026-12-16", "PO-2026-0287", [("BRG-7014", 30, 4650)], 0, 18,
     "Sri Lakshmi bills an old price again (4,650 vs PO 4,500). Déjà vu should recall credit note CN-SLIS-0031", None),
    ("T03", "V-1003", "NFT/2627/0668", "2026-12-17", "PO-2026-0289", [("END-C12", 20, 1650), ("DRL-HSS10", 80, 185)], 3400, 18,
     "Freight above the PO allowance (3,400 vs 2,000 allowed, Ex-Works terms)", None),
    ("T04", "V-1003", "NFT/2627/0672", "2026-12-16", "PO-2026-0221", [("HXB-M12", 4000, 14), ("WSH-M12", 4000, 1.5)], 2200, 18,
     "Possible duplicate: new invoice number but same amount as NFT/2627/0590 from 28 days earlier", None),
    ("T05", "V-1004", "KHPL/INV/0011", "2026-12-17", "PO-2026-0291", [("HYC-63", 4, 14500), ("HHK-38", 6, 2400)], 0, 18,
     "New vendor, perfectly matched invoice (approve it to give Kakatiya its first clean lesson)", None),
    ("T06", "V-1004", "KHPL/INV/0014", "2026-12-18", "PO-2026-0293", [("HYC-63", 6, 14500), ("HHK-38", 12, 2600)], 4000, 18,
     "Two problems at once: hose kit price 2,600 vs 2,400 AND unexpected freight of 4,000", None),
    ("T07", "V-1003", "NFT/2627/0675", "2026-12-18", "PO-2026-0295", [("HXB-M12", 1000, 14), ("HXN-M12", 1000, 4), ("DRL-HSS10", 20, 185)], 1500, 18,
     "Item not on the PO: 20 drill bits added to a bolts-and-nuts order", None),
    ("T08", "X-CHARMINAR", "CEC/2026/1183", "2026-12-18", "PO-2026-0450", [("CPM-050", 4, 3200)], 0, 18,
     "Unknown vendor (not in vendor master) quoting a PO that does not exist. Memory must not be written for it", None),
    ("T09", "V-1001", "SLIS/26-27/0479", "2026-12-19", "PO-2026-0299", [("CHK-160", 3, 18400), ("CPM-050", 6, 3000)], 0, 18,
     "Arithmetic error: printed total is INR 1,000 more than lines + GST", "PLUS_1000"),
    ("T10", "V-1002", "GPS/26-27/1344", "2026-12-19", "PO-2026-0301", [("CTN-3PLY", 3000, 35), ("STR-PP12", 20, 640)], 0, 18,
     "Short delivery: 3,000 cartons invoiced, only 2,750 accepted at stores", None),
    ("T11", "V-1001", "SLIS/26-27/0483", "2026-12-20", "PO-2026-0303", [("LMB-20", 25, 2650), ("GRL-1200", 10, 3000)], 0, 18,
     "Clean invoice from Sri Lakshmi (perfect match)", None),
]

AP_LEAD = "Anitha Rao (AP Lead)"
AP_EXEC = "Rahul Varma (AP Executive)"

# Invoice: key, group, vendor, invoice_no, date, po, [(code, qty, inv_price)], freight, tax_rate, resolution, scenario
INVOICES = [
    ("H01", "historical", "V-1001", "SLIS/26-27/0211", "2026-08-04", "PO-2026-0142", [("BRG-7014", 40, 4500), ("LMB-20", 30, 2650)], 0, 18, "clean", None),
    ("H02", "historical", "V-1001", "SLIS/26-27/0248", "2026-08-28", "PO-2026-0167", [("BRG-32210", 40, 1850), ("GRL-1200", 20, 3000)], 0, 18,
     {"action": "approve", "reviewer": AP_LEAD, "decided_at": "2026-09-03T11:20:00+05:30",
      "notes": "Vendor billed bearings from its superseded July price list. Buyer (Ramesh, Procurement) confirmed PO price of 1,780 per unit stands.",
      "final_outcome": "Vendor issued a credit note for the price difference plus GST; invoice approved net of the credit note.",
      "credit_note_number": "CN-SLIS-0031", "credit_note_amount": 3304.00}, None),
    ("H03", "historical", "V-1001", "SLIS/26-27/0290", "2026-09-30", "PO-2026-0189", [("CHK-160", 5, 18400), ("CPM-050", 12, 3000)], 0, 18, "clean", None),
    ("H04", "historical", "V-1001", "SLIS/26-27/0335", "2026-10-27", "PO-2026-0204", [("BSC-2580", 10, 7100), ("BRG-7014", 20, 4500)], 0, 18, "clean", None),
    ("H05", "historical", "V-1002", "GPS/26-27/1187", "2026-08-12", "PO-2026-0151", [("CTN-5PLY", 2000, 82), ("STR-PP12", 40, 640)], 12400, 18,
     {"action": "approve", "reviewer": AP_EXEC, "decided_at": "2026-08-19T15:05:00+05:30",
      "notes": "Freight of 12,400 is not on the PO and PO terms are FOR destination. Asked vendor for a freight authorisation; none could be produced.",
      "final_outcome": "Vendor issued a credit note for the freight plus GST; invoice approved net of the credit note.",
      "credit_note_number": "CN-GPS-0092", "credit_note_amount": 14632.00}, None),
    ("H06", "historical", "V-1002", "GPS/26-27/1203", "2026-09-05", "PO-2026-0172", [("CTN-3PLY", 5000, 35), ("FOAM-EPE", 300, 48)], 0, 18, "clean", None),
    ("H07", "historical", "V-1002", "GPS/26-27/1241", "2026-10-08", "PO-2026-0193", [("CTN-5PLY", 1500, 82), ("PLT-HT", 40, 1150)], 9800, 18,
     {"action": "approve", "reviewer": AP_LEAD, "decided_at": "2026-10-15T12:40:00+05:30",
      "notes": "Second unsupported freight charge from this vendor in two months under the same FOR-destination terms. Procurement (Suresh K.) informed and vendor reminded of PO terms in writing.",
      "final_outcome": "Credit note received for the freight plus GST; invoice approved net. Vendor flagged for procurement review of freight billing.",
      "credit_note_number": "CN-GPS-0107", "credit_note_amount": 11564.00}, None),
    ("H08", "historical", "V-1002", "GPS/26-27/1266", "2026-11-10", "PO-2026-0215", [("CTN-3PLY", 5000, 35)], 0, 18,
     {"action": "under_investigation", "reviewer": AP_EXEC, "decided_at": "2026-11-14T10:10:00+05:30",
      "notes": "Stores confirms only 4,600 cartons received against 5,000 invoiced. Awaiting the vendor's delivery challan for the balance 400."}, None),
    ("H09", "historical", "V-1003", "NFT/2627/0516", "2026-08-20", "PO-2026-0158", [("HXB-M12", 3000, 14), ("HXN-M12", 3000, 4)], 2500, 18, "clean", None),
    ("H10", "historical", "V-1003", "NFT/2627/0516", "2026-09-12", "PO-2026-0158", [("HXB-M12", 3000, 14), ("HXN-M12", 3000, 4)], 2500, 18,
     {"action": "reject", "reviewer": AP_LEAD, "decided_at": "2026-09-14T16:30:00+05:30",
      "notes": "Same invoice number and amount as NFT/2627/0516, already approved on 25-Aug-2026.",
      "final_outcome": "Rejected as duplicate. Vendor confirmed the invoice was re-sent by their new billing clerk."}, None),
    ("H11", "historical", "V-1003", "NFT/2627/0561", "2026-10-14", "PO-2026-0198", [("DRL-HSS10", 60, 185), ("END-C12", 24, 1650)], 1800, 18, "clean", None),
    ("H12", "historical", "V-1003", "NFT/2627/0590", "2026-11-18", "PO-2026-0221", [("HXB-M12", 4000, 14), ("WSH-M12", 4000, 1.5)], 2200, 18, "clean", None),
    # ---- live demo
    ("D1", "demo", "V-1001", "SLIS/26-27/0418", "2026-12-02", "PO-2026-0231", [("BRG-7014", 60, 4500), ("GRL-1200", 40, 3000), ("CPM-050", 20, 3000)], 30000, 18, None,
     "Interaction 1 - Sri Lakshmi bills an unexpected INR 30,000 freight charge (first occurrence for this vendor)"),
    ("D2", "demo", "V-1001", "SLIS/26-27/0457", "2026-12-14", "PO-2026-0258", [("BRG-32210", 100, 1780), ("BSC-2580", 20, 7100)], 18500, 18, None,
     "Interaction 2 - same vendor repeats an unsupported freight charge (INR 18,500); memory should change the recommendation"),
    ("D3", "demo", "V-1004", "KHPL/INV/0007", "2026-12-15", "PO-2026-0263", [("HYC-63", 8, 14500), ("HHK-38", 10, 2400)], 6500, 18, None,
     "Isolation test - new vendor with a similar freight charge and no memory; must not inherit other vendors' history"),
    # ---- scenarios
    ("S1", "scenarios", "V-1003", "NFT/2627/0633", "2026-12-09", "PO-2026-0270", [("END-C12", 30, 1650), ("DRL-HSS10", 100, 185)], 2000, 18, None, "Perfectly matched invoice (freight within PO allowance)"),
    ("S2", "scenarios", "V-1002", "GPS/26-27/1302", "2026-12-08", "PO-2026-0272", [("CTN-3PLY", 4000, 38), ("FOAM-EPE", 200, 48)], 0, 18, None, "Price discrepancy (38 vs PO 35 per carton)"),
    ("S3", "scenarios", "V-1003", "NFT/2627/0641", "2026-12-10", "PO-2026-0274", [("HXB-M12", 2000, 14), ("HXN-M12", 2000, 4)], 1500, 18, None, "Quantity discrepancy (2,000 invoiced, 1,800 accepted)"),
    ("S4", "scenarios", "V-1001", "SLIS/26-27/0335", "2026-12-11", "PO-2026-0204", [("BSC-2580", 10, 7100), ("BRG-7014", 20, 4500)], 0, 18, None, "Duplicate invoice number"),
    ("S5", "scenarios", "V-1002", "GPS/26-27/1310", "2026-12-12", "PO-2026-0999", [("PLT-HT", 30, 1150)], 0, 18, None, "Missing purchase order"),
    ("S6", "scenarios", "V-1003", "NFT/2627/0652", "2026-12-13", "PO-2026-0276", [("WSH-M12", 5000, 1.5), ("HXN-M12", 5000, 4)], 1200, 18, None, "Missing goods receipt"),
    ("S7", "scenarios", "V-1002", "GPS/26-27/1315", "2026-12-14", "PO-2026-0278", [("STR-PP12", 60, 640)], 0, 28, None, "Tax discrepancy (GST 28% vs PO 18%)"),
    ("S8", "scenarios", "V-1001", "SLIS/26-27/0462", "2026-12-15", "PO-2026-0278", [("LMB-20", 12, 2650)], 0, 18, None, "Vendor identity mismatch (PO belongs to another vendor)"),
]


def inr(x: float) -> str:
    """Indian digit grouping: 566400 -> 5,66,400.00"""
    neg = x < 0
    s = f"{abs(x):.2f}"
    whole, frac = s.split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    return ("-" if neg else "") + whole + "." + frac


def qty_fmt(q: float) -> str:
    return f"{int(q):,}" if float(q).is_integer() else f"{q:,.2f}"


def ddmmmyyyy(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d-%b-%Y")


def vendor_for(vid: str) -> dict:
    return V.get(vid) or UNLISTED_VENDORS[vid]


def build_invoice_doc(inv: dict) -> dict:
    v = vendor_for(inv["vendor_id"])
    lines = [{"line_no": i, "item_code": c, "description": ITEMS[c][0], "uom": ITEMS[c][1], "quantity": q, "unit_price": p,
              "amount": round(q * p, 2)} for i, (c, q, p) in enumerate(inv["lines"], 1)]
    subtotal = round(sum(l["amount"] for l in lines), 2)
    taxable = round(subtotal + inv["freight"], 2)
    tax = round(taxable * inv["tax_rate"] / 100, 2)
    due = (date.fromisoformat(inv["date"]) + timedelta(days=v["net_days"])).isoformat()
    total = round(taxable + tax, 2)
    if inv.get("total_override") == "PLUS_1000":  # deliberate arithmetic error for testing
        total = round(total + 1000, 2)
    return {**inv, "line_items": lines, "subtotal": subtotal, "taxable": taxable, "tax": tax, "total": total, "due_date": due}


def render_pdf(doc_data: dict, path: Path) -> None:
    v = vendor_for(doc_data["vendor_id"])
    pdf = fitz.open()
    page = pdf.new_page(width=595, height=842)
    navy, grey, light = (0.09, 0.16, 0.29), (0.35, 0.38, 0.45), (0.93, 0.95, 0.98)

    def text(x, y, s, size=9, bold=False, color=(0.1, 0.1, 0.12), right=False):
        font = "hebo" if bold else "helv"
        if right:
            x = x - fitz.get_text_length(s, fontname=font, fontsize=size)
        page.insert_text((x, y), s, fontsize=size, fontname=font, color=color)

    text(40, 56, v["name"], 17, True, navy)
    y = 72
    for a in v["address"]:
        text(40, y, a, 9, color=grey)
        y += 12
    text(40, y, f"GSTIN: {v['gstin']}", 9, color=grey)
    text(40, y + 12, f"Email: {v['contact_email']}", 9, color=grey)
    page.draw_line((40, 128), (555, 128), color=navy, width=1.2)
    text(297 - fitz.get_text_length("TAX INVOICE", fontname="hebo", fontsize=14) / 2, 150, "TAX INVOICE", 14, True, navy)

    fields = [("Invoice No", doc_data["invoice_number"]), ("Invoice Date", ddmmmyyyy(doc_data["date"])),
              ("Due Date", ddmmmyyyy(doc_data["due_date"])), ("PO Number", doc_data["po"]),
              ("Vendor Code", v["id"]), ("Payment Terms", v["payment_terms"])]
    y = 178
    for k, val in fields:
        text(40, y, f"{k}: {val}", 9.5)
        y += 14
    y += 6
    text(40, y, "Bill To:", 9.5, True)
    y += 13
    text(40, y, COMPANY["name"], 9.5)
    for a in COMPANY["address"]:
        y += 12
        text(40, y, a, 9, color=grey)
    y += 12
    text(40, y, f"GSTIN: {COMPANY['gstin']}", 9, color=grey)

    # table
    top = y + 26
    cols = [(40, "#", False), (62, "Item Code", False), (140, "Description", False), (372, "Qty", True), (380, "UOM", False),
            (480, "Unit Price (INR)", True), (555, "Amount (INR)", True)]
    page.draw_rect(fitz.Rect(36, top - 13, 559, top + 5), color=None, fill=light)
    for x, h, r in cols:
        text(x, top, h, 8.5, True, navy, right=r)
    yy = top + 20
    for li in doc_data["line_items"]:
        vals = [str(li["line_no"]), li["item_code"], li["description"], qty_fmt(li["quantity"]), li["uom"], inr(li["unit_price"]), inr(li["amount"])]
        for (x, _, r), s in zip(cols, vals):
            text(x, yy, s, 9, right=r)
        page.draw_line((36, yy + 6), (559, yy + 6), color=(0.85, 0.87, 0.9), width=0.5)
        yy += 20

    yy += 12
    tl = "IGST" if v["tax_label"] == "IGST" else "GST"
    rate = doc_data["tax_rate"]
    rate_s = f"{int(rate)}" if float(rate).is_integer() else f"{rate}"
    totals = [("Sub Total", doc_data["subtotal"])]
    if doc_data["freight"]:
        totals.append(("Freight & Handling", doc_data["freight"]))
    totals += [("Taxable Value", doc_data["taxable"]), (f"{tl} @ {rate_s}%", doc_data["tax"])]
    for k, val in totals:
        text(360, yy, k, 9.5)
        text(555, yy, inr(val), 9.5, right=True)
        yy += 16
    page.draw_line((355, yy - 9), (559, yy - 9), color=navy, width=0.8)
    yy += 4
    text(360, yy, "Total Amount (INR)", 10.5, True, navy)
    text(555, yy, inr(doc_data["total"]), 10.5, True, navy, right=True)

    yy += 50
    text(40, yy, f"Bank details: {v['bank']} (synthetic)", 8.5, color=grey)
    text(40, yy + 12, "Declaration: We declare that this invoice shows the actual price of the goods described.", 8.5, color=grey)
    text(40, yy + 24, "This is a computer generated invoice. SYNTHETIC DEMO DATA - not a real business document.", 8.5, color=grey)
    text(555, 800, f"For {v['name']}", 9, True, right=True)
    text(555, 812, "Authorised Signatory", 8.5, color=grey, right=True)
    pdf.set_metadata({"title": f"Invoice {doc_data['invoice_number']}", "author": v["name"], "subject": "Synthetic demo invoice"})
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf.save(path)
    pdf.close()


def file_name(inv: dict) -> str:
    return f"{inv['key']}_{inv['invoice_number'].replace('/', '-')}.pdf"


def build_testing() -> list[dict]:
    out = []
    for key, vid, no, d, po, lines, freight, rate, desc, override in TESTING:
        inv = build_invoice_doc({"key": key, "vendor_id": vid, "invoice_number": no, "date": d, "po": po, "lines": lines,
                                 "freight": freight, "tax_rate": rate, "total_override": override})
        fn = file_name(inv)
        render_pdf(inv, DATA / "invoices" / "testing" / fn)
        out.append({"file": fn, "key": key, "vendor": vendor_for(vid)["name"], "invoice_number": no, "total": inv["total"], "description": desc})
    return out


def prospect_reference_data() -> tuple[list[dict], list[dict]]:
    pos, grns = [], []
    for po_no, d, lines, grn in PROSPECT_POS:
        pos.append({"po_number": po_no, "vendor_id": "", "vendor_gstin": NALLAMALA["gstin"], "vendor_name_on_po": NALLAMALA["name"],
                    "po_date": d, "currency": "INR", "tax_rate": 18, "freight_allowed": 0, "freight_terms": PROSPECT_FREIGHT_TERMS,
                    "buyer": "Ramesh Goud (Procurement)",
                    "lines": [{"item_code": c, "description": ITEMS[c][0], "uom": ITEMS[c][1], "quantity": q, "unit_price": p} for c, q, p in lines]})
        if grn:
            gno, gd, overrides = grn
            grns.append({"grn_number": gno, "po_number": po_no, "received_date": gd, "received_by": "Stores - Pashamylaram",
                         "lines": [{"item_code": c, "quantity_received": overrides.get(c, q), "quantity_accepted": overrides.get(c, q)} for c, q, _ in lines]})
    return pos, grns


def build_new_vendor() -> list[dict]:
    out = []
    folder = DATA / "invoices" / "new_vendor"
    for key, vid, no, d, po, lines, freight, rate, desc, override in NEW_VENDOR_JOURNEY:
        inv = build_invoice_doc({"key": key, "vendor_id": vid, "invoice_number": no, "date": d, "po": po, "lines": lines,
                                 "freight": freight, "tax_rate": rate, "total_override": override})
        fn = file_name(inv)
        render_pdf(inv, folder / fn)
        out.append({"file": fn, "key": key, "vendor": vendor_for(vid)["name"], "invoice_number": no, "total": inv["total"], "description": desc})
    return out


def main(only_testing: bool = False) -> None:
    vendors_out = [{k: v[k] for k in ("id", "name", "city", "address", "gstin", "category", "payment_terms", "freight_terms",
                                       "contact_name", "contact_email", "onboarded_on")} for v in VENDORS]
    pos_out, grns_out = [], []
    for po_no, vid, d, lines, fa, grn in POS:
        pos_out.append({"po_number": po_no, "vendor_id": vid, "po_date": d, "currency": "INR", "tax_rate": 18,
                        "freight_allowed": fa, "freight_terms": V[vid]["freight_terms"], "buyer": "Ramesh Goud (Procurement)",
                        "lines": [{"item_code": c, "description": ITEMS[c][0], "uom": ITEMS[c][1], "quantity": q, "unit_price": p} for c, q, p in lines]})
        if grn:
            gno, gd, overrides = grn
            grns_out.append({"grn_number": gno, "po_number": po_no, "received_date": gd, "received_by": "Stores - Pashamylaram",
                             "lines": [{"item_code": c, "quantity_received": overrides.get(c, q), "quantity_accepted": overrides.get(c, q)} for c, q, _ in lines]})

    ppos, pgrns = prospect_reference_data()
    pos_out += ppos
    grns_out += pgrns
    testing = build_testing()
    seed = {"_note": "SYNTHETIC DEMO DATA. All companies, people, GSTINs and amounts are fictional.",
            "company": COMPANY, "vendors": vendors_out, "purchase_orders": pos_out, "grns": grns_out}
    if only_testing:
        # Keep existing demo/scenario/historical PDFs untouched; refresh reference data + testing pack only.
        old = json.loads((DATA / "seed.json").read_text())
        (DATA / "seed.json").write_text(json.dumps({**seed, "historical_invoices": old["historical_invoices"]}, indent=2))
        journey = build_new_vendor()
        man = [m for m in json.loads((DATA / "invoices" / "manifest.json").read_text()) if not m["key"].startswith(("T", "J"))]
        (DATA / "invoices" / "manifest.json").write_text(json.dumps(man + testing + journey, indent=2))
        print(f"Wrote {len(testing)} testing PDFs; {len(pos_out)} POs, {len(grns_out)} GRNs in seed.json")
        return

    manifest, hist = [], []
    for key, group, vid, no, d, po, lines, freight, rate, resolution, scenario in INVOICES:
        inv = build_invoice_doc({"key": key, "vendor_id": vid, "invoice_number": no, "date": d, "po": po, "lines": lines,
                                 "freight": freight, "tax_rate": rate})
        fn = file_name(inv)
        render_pdf(inv, DATA / "invoices" / group / fn)
        if group == "historical":
            hist.append({"key": key, "file": f"historical/{fn}", "invoice_date": d, "resolution": resolution})
        else:
            manifest.append({"file": fn, "key": key, "vendor": V[vid]["name"], "invoice_number": no, "total": inv["total"], "description": scenario})

    seed = {"_note": "SYNTHETIC DEMO DATA. All companies, people, GSTINs and amounts are fictional.",
            "company": COMPANY, "vendors": vendors_out, "purchase_orders": pos_out, "grns": grns_out, "historical_invoices": hist}
    (DATA / "seed.json").write_text(json.dumps(seed, indent=2))
    (DATA / "invoices" / "manifest.json").write_text(json.dumps(manifest + testing + build_new_vendor(), indent=2))
    print(f"Wrote {len(hist)} historical, {len(manifest)} demo/scenario, {len(testing)} testing PDFs, {len(pos_out)} POs, {len(grns_out)} GRNs")


if __name__ == "__main__":
    import sys
    main(only_testing="--only-testing" in sys.argv)
