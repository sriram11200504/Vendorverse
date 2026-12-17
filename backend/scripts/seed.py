"""Reset the database to the synthetic baseline and (optionally) seed vendor memory.

  python -m scripts.seed                 # DB + memory (Hindsight if HINDSIGHT_API_KEY is set, else local fallback)
  python -m scripts.seed --no-memory     # DB only
  python -m scripts.seed --reset-memory  # also wipe the memory bank first (demo rehearsal)

Historical invoices are pushed through the real pipeline (extraction -> matching -> human decision),
so historical exceptions are detected by the same engine, and every final human decision is retained
to memory with its original (past) timestamp.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db  # noqa: E402
from app.config import settings  # noqa: E402
from app.services import pipeline  # noqa: E402
from app.services.memory import memory  # noqa: E402

CLEAN_NOTE = "Three-way match clean. Approved per payment terms."


def sync_reference_data() -> dict:
    """Add vendors / POs / GRNs from seed.json that the live database does not have yet (never overwrites or deletes)."""
    data = json.loads(settings.seed_path.read_text())
    added = {"vendors": 0, "purchase_orders": 0, "grns": 0}
    with db.tx() as c:
        for v in data["vendors"]:
            added["vendors"] += c.execute("INSERT OR IGNORE INTO vendors(id, name, gstin, data) VALUES (?,?,?,?)",
                                          (v["id"], v["name"], v["gstin"], db.dumps(v))).rowcount
        for po in data["purchase_orders"]:
            added["purchase_orders"] += c.execute("INSERT OR IGNORE INTO purchase_orders(po_number, vendor_id, po_date, data) VALUES (?,?,?,?)",
                                                  (po["po_number"], po["vendor_id"], po["po_date"], db.dumps(po))).rowcount
        for g in data["grns"]:
            added["grns"] += c.execute("INSERT OR IGNORE INTO grns(grn_number, po_number, received_date, data) VALUES (?,?,?,?)",
                                       (g["grn_number"], g["po_number"], g["received_date"], db.dumps(g))).rowcount
    return added


def seed(with_memory: bool = True, reset_memory: bool = False, verbose: bool = False) -> dict:
    data = json.loads(settings.seed_path.read_text())
    db.reset_all()
    if settings.upload_dir.exists():
        for p in settings.upload_dir.glob("*.pdf"):
            p.unlink()

    with db.tx() as c:
        for v in data["vendors"]:
            c.execute("INSERT INTO vendors(id, name, gstin, data) VALUES (?,?,?,?)", (v["id"], v["name"], v["gstin"], db.dumps(v)))
        for po in data["purchase_orders"]:
            c.execute("INSERT INTO purchase_orders(po_number, vendor_id, po_date, data) VALUES (?,?,?,?)",
                      (po["po_number"], po["vendor_id"], po["po_date"], db.dumps(po)))
        for g in data["grns"]:
            c.execute("INSERT INTO grns(grn_number, po_number, received_date, data) VALUES (?,?,?,?)",
                      (g["grn_number"], g["po_number"], g["received_date"], db.dumps(g)))

    mem_results = []
    if with_memory and reset_memory:
        mem_results.append({"reset": memory.reset_bank()})

    if not with_memory:
        memory_backend_saved = memory.backend
        memory.backend = "disabled"

    log = lambda *a: verbose and print(*a)  # noqa: E731
    try:
        if with_memory:
            for v in data["vendors"]:
                r = pipeline.retain_vendor_profile(v, timestamp=f"{v['onboarded_on']}T09:00:00+05:30")
                mem_results.append({"vendor_profile": v["id"], "ok": r["ok"], "error": r.get("error")})
                log(f"  retain vendor profile {v['id']}: {'ok' if r['ok'] else r.get('error')}")

        summary = []
        for h in data["historical_invoices"]:
            pdf = (settings.sample_dir / h["file"]).read_bytes()
            inv = pipeline.process_document(pdf, Path(h["file"]).name, source="historical",
                                            created_at=f"{h['invoice_date']}T10:00:00+05:30")["invoice"]
            res = h["resolution"]
            if res == "clean":
                if inv["match_result"]["exceptions"]:
                    raise RuntimeError(f"{h['key']} expected clean but got {inv['match_result']['exception_types']}")
                from datetime import date, timedelta
                when = (date.fromisoformat(h["invoice_date"]) + timedelta(days=5)).isoformat() + "T11:00:00+05:30"
                res = {"action": "approve", "reviewer": "Rahul Varma (AP Executive)", "notes": CLEAN_NOTE,
                       "final_outcome": "Approved for payment per vendor payment terms.", "decided_at": when}
            out = pipeline.decide(inv["id"], res, decided_at=res["decided_at"])
            summary.append({"key": h["key"], "invoice_id": inv["id"], "exceptions": inv["match_result"]["exception_types"],
                            "status": out["invoice"]["invoice"]["status"], "retained": (out["memory"] or {}).get("ok")})
            log(f"  {h['key']} {inv['invoice_number']:<18} {','.join(inv['match_result']['exception_types']) or 'matched':<28} "
                f"-> {out['invoice']['invoice']['status']:<20} memory={(out['memory'] or {}).get('ok')}")
    finally:
        if not with_memory:
            memory.backend = memory_backend_saved

    return {"ok": True, "memory_backend": memory.backend if with_memory else "skipped", "historical": summary, "memory": mem_results}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-memory", action="store_true")
    ap.add_argument("--reset-memory", action="store_true")
    args = ap.parse_args()
    print(f"Seeding DB at {settings.database_path} (memory backend: {memory.label})")
    result = seed(with_memory=not args.no_memory, reset_memory=args.reset_memory, verbose=True)
    failed = [m for m in result["memory"] if m.get("ok") is False] + [h for h in result["historical"] if h["retained"] is False]
    print(f"Done. {len(result['historical'])} historical invoices loaded. Memory failures: {len(failed)}")
    if failed:
        print("First failure:", failed[0])
