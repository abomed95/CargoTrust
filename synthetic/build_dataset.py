"""Build the full SYNTHÉTIQUE dataset (fixed seed): PDFs, .eml, labels.csv and registry.db.

Usage: python -m synthetic.build_dataset [--out data/synthetic] [--seed 2026]
"""

from __future__ import annotations

import argparse
import csv
import random
import shutil
from datetime import datetime, timedelta
from pathlib import Path

from reportlab import rl_config

from cargotrust.bec.registry import Registry
from synthetic.common import SEED, build_world
from synthetic.generate_forgeries import (FORGERY_FR, FORGERY_TYPES, bank_account_changed,
                                          clean_recreation, inconsistent_totals,
                                          incremental_revision, invalid_container,
                                          lookalike_email, white_rect_amount)
from synthetic.generate_genuine import add_signature_stamp, make_spec, rasterize, render_final
from synthetic.make_eml import bec_email, genuine_email

rl_config.invariant = 1  # reproducible reportlab output

REPO = Path(__file__).resolve().parent.parent
DEFAULT_OUT = REPO / "data" / "synthetic"
FIELDS = ["id", "pdf", "eml", "label", "forgery_type", "forgery_type_fr", "subtype", "doc_type",
          "supplier", "description"]


def _date(rng) -> datetime:
    start = datetime(2026, 9, 1, 8, 0)
    return start + timedelta(days=rng.randint(0, 95), hours=rng.randint(0, 9), minutes=rng.randint(0, 59))


def build(out: Path = DEFAULT_OUT, seed: int = SEED, n_genuine: int = 35, per_type: int = 5,
          verbose: bool = True) -> Path:
    rng = random.Random(seed)
    world = build_world(rng)
    ds = out / "dataset"
    if ds.exists():
        shutil.rmtree(ds)
    (ds / "genuine").mkdir(parents=True)
    (ds / "forged").mkdir(parents=True)
    rows: list[dict] = []

    # ---------------- registry (history of known suppliers) -----------------
    reg_path = out / "registry.db"
    if reg_path.exists():
        reg_path.unlink()
    reg = Registry(reg_path)
    for sup in world.registered:
        sid = reg.add_supplier(sup.name, [sup.domain], sup.phone, [sup.iban], created_at="2025-01-15")
        for k in range(3):
            reg.record_payment(sid, f"2026-0{6 + k}-1{k}", round(rng.uniform(800, 20000), 2), "USD", sup.iban)
    reg.close()

    # ---------------- genuine documents ------------------------------------
    registered = world.registered
    plan: list[tuple[str, str]] = []
    for i in range(17):
        plan.append(("invoice", registered[i % len(registered)].key))
    plan += [("invoice", "tessaly")] * 3
    for i in range(6):
        plan.append(("bl", registered[(i + 2) % len(registered)].key))
    for i in range(5):
        plan.append(("vgm", registered[(i + 4) % len(registered)].key))
    for i in range(4):
        plan.append(("edo", registered[(i + 1) % len(registered)].key))
    plan = plan[:n_genuine]
    stamp_ids = {3, 22}
    scan_ids = {28}
    for idx, (kind, skey) in enumerate(plan, 1):
        sup = world.suppliers[skey]
        spec = make_spec(rng, world, kind, sup, _date(rng))
        pdf = render_final(spec)
        desc = "Document authentique (SYNTHÉTIQUE)"
        subtype = ""
        if idx in stamp_ids:
            pdf = add_signature_stamp(pdf, spec.issued + timedelta(days=1),
                                      "VISA comptabilité — bon à payer" if sup.lang == "fr" else "Approved for payment")
            desc += " avec visa ajouté légitimement (mise à jour incrémentale)"
            subtype = "legit_incremental_stamp"
        if idx in scan_ids:
            pdf = rasterize(pdf)
            desc += ", numérisé (page image sans texte)"
            subtype = "scanned"
        if not sup.registered:
            subtype = subtype or "new_supplier_not_in_registry"
        name = f"SYNTHETIQUE_G{idx:03d}_{kind}_{skey}"
        (ds / "genuine" / f"{name}.pdf").write_bytes(pdf)
        eml_rel = ""
        if kind == "invoice" and idx % 4 != 0:
            eml = genuine_email(sup, spec.number, spec.bl_number, pdf, f"{spec.number}.pdf", spec.issued)
            (ds / "genuine" / f"{name}.eml").write_bytes(eml)
            eml_rel = f"dataset/genuine/{name}.eml"
            if sup.weak_email_auth:
                subtype = subtype or "weak_email_auth"
            if sup.esp_return_path:
                subtype = subtype or "esp_return_path"
        rows.append({"id": name, "pdf": f"dataset/genuine/{name}.pdf", "eml": eml_rel, "label": "genuine",
                     "forgery_type": "", "forgery_type_fr": "", "subtype": subtype, "doc_type": kind,
                     "supplier": sup.name, "description": desc})

    # ---------------- forged documents -------------------------------------
    for tnum, tname in FORGERY_TYPES.items():
        for v in range(per_type):
            if tnum == 4:
                kind = ["bl", "vgm", "edo", "invoice", "bl"][v]
            elif tnum == 2:
                kind = ["invoice", "bl", "invoice", "edo", "invoice"][v]
            else:
                kind = "invoice"
            sup = registered[(tnum * 3 + v) % len(registered)]
            spec = make_spec(rng, world, kind, sup, _date(rng))
            base_pdf = render_final(spec)
            name = f"SYNTHETIQUE_F{tnum}_{tname}_{v + 1:02d}_{kind}"
            pdf_name = f"{spec.number}.pdf"
            eml = None
            if tnum == 1:
                pdf, new_iban, desc, sub = bank_account_changed(rng, spec, base_pdf)
                if v < 3:  # compromised mailbox: authentic domain, auth passes
                    eml = bec_email(rng, sup, spec.number, pdf, pdf_name, spec.issued, new_iban)
            elif tnum == 2:
                pdf, _, desc, sub = incremental_revision(rng, spec, base_pdf)
            elif tnum == 3:
                pdf, _, desc, sub = white_rect_amount(rng, spec, base_pdf)
            elif tnum == 4:
                pdf, _, desc, sub = invalid_container(rng, spec, base_pdf)
            elif tnum == 5:
                pdf, _, desc, sub = inconsistent_totals(rng, spec, base_pdf, v)
            elif tnum == 6:
                pdf, eml, desc, sub = lookalike_email(rng, spec, base_pdf, v, pdf_name)
            else:
                pdf, new_iban, desc, sub = clean_recreation(rng, spec, base_pdf, v)
                eml = genuine_email(sup, spec.number, spec.bl_number, pdf, pdf_name, spec.issued)
            (ds / "forged" / f"{name}.pdf").write_bytes(pdf)
            eml_rel = ""
            if eml is not None:
                (ds / "forged" / f"{name}.eml").write_bytes(eml)
                eml_rel = f"dataset/forged/{name}.eml"
            rows.append({"id": name, "pdf": f"dataset/forged/{name}.pdf", "eml": eml_rel,
                         "label": "forged", "forgery_type": tname, "forgery_type_fr": FORGERY_FR[tname],
                         "subtype": sub, "doc_type": kind, "supplier": sup.name,
                         "description": desc + " (SYNTHÉTIQUE)"})

    labels = out / "labels.csv"
    with open(labels, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    if verbose:
        n_f = sum(r["label"] == "forged" for r in rows)
        print(f"Jeu SYNTHÉTIQUE généré : {len(rows) - n_f} authentiques, {n_f} falsifiés -> {out}")
    return labels


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args(argv)
    build(args.out, args.seed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
