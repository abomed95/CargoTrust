"""Seven labelled forgery types applied to SYNTHÉTIQUE documents.

1 bank_account_changed     IBAN redacted and replaced in the original PDF
2 incremental_revision     content added afterwards in an incremental update
3 white_rect_amount        white rectangle over the total + new amount written on top
4 invalid_container        container number with a wrong ISO 6346 check digit (clean re-render)
5 inconsistent_totals      arithmetic no longer adds up (clean re-render)
6 lookalike_email          genuine PDF sent from a look-alike domain, DMARC fail, new IBAN in mail
7 clean_recreation         document fully recreated with the template; 7a new IBAN (registry
                           can catch it), 7b inflated but internally consistent (expected miss)
"""

from __future__ import annotations

import copy
from datetime import timedelta

import pymupdf

from synthetic.common import fake_iban, fmt_amount
from synthetic.generate_genuine import DocSpec, incremental_edit, recompute_totals, render_final
from synthetic.make_eml import auth_results, bec_email

FORGERY_TYPES = {
    1: "bank_account_changed",
    2: "incremental_revision",
    3: "white_rect_amount",
    4: "invalid_container",
    5: "inconsistent_totals",
    6: "lookalike_email",
    7: "clean_recreation",
}
FORGERY_FR = {
    "bank_account_changed": "Compte bancaire modifié dans le PDF",
    "incremental_revision": "Révision incrémentale ajoutée après coup",
    "white_rect_amount": "Rectangle blanc et montant remplacé",
    "invalid_container": "Clé de conteneur ISO 6346 invalide",
    "inconsistent_totals": "Totaux incohérents",
    "lookalike_email": "E-mail depuis un domaine sosie, DMARC en échec",
    "clean_recreation": "Document entièrement recréé proprement",
}
EDITORS = ["PDF Editor Pro 12 (SYNTHÉTIQUE)", "iLovePDF", "Smallpdf", "Sejda PDF Desktop",
           "PDF-XChange Editor 10"]


def _iban_display(iban: str) -> str:
    return " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))


def attacker_iban(rng) -> str:
    return fake_iban(rng, bank_code="99777")


# 1 -------------------------------------------------------------------------
def bank_account_changed(rng, spec: DocSpec, pdf: bytes):
    new_iban = attacker_iban(rng)
    doc = pymupdf.open(stream=pdf, filetype="pdf")
    page = doc[0]
    hits = page.search_for(_iban_display(spec.iban))
    if not hits:
        raise RuntimeError("IBAN not found in PDF")
    r = hits[0]
    page.add_redact_annot(r, fill=(1, 1, 1))
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
    page.insert_text((r.x0, r.y1 - 2.2), _iban_display(new_iban), fontname="helv", fontsize=10)
    meta = dict(doc.metadata)
    edited = spec.issued + timedelta(days=rng.randint(2, 9), hours=rng.randint(1, 8))
    meta["modDate"] = edited.strftime("D:%Y%m%d%H%M%S+03'00'")
    sophisticated = rng.random() < 0.4
    if not sophisticated:
        meta["producer"] = rng.choice(EDITORS)
    else:
        meta["modDate"] = meta["creationDate"]  # forger also cleaned the dates
    doc.set_metadata(meta)
    out = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    desc = ("IBAN remplacé par caviardage (redaction) + réécriture"
            + (", métadonnées nettoyées" if sophisticated else ", outil d'édition visible"))
    return out, new_iban, desc, "sophisticated" if sophisticated else "basic"


# 2 -------------------------------------------------------------------------
def incremental_revision(rng, spec: DocSpec, pdf: bytes):
    if spec.kind == "invoice":
        note = ("Nouvelle échéance : paiement anticipé exigé sous 48 h" if spec.lang == "fr"
                else "Revised terms: advance payment required within 48 h")
    else:
        note = ("Remise autorisée à : Transit Express Rapide (fictif)" if spec.lang == "fr"
                else "Release to: Quick Release Agency (fictitious)")

    def edit(doc):
        doc[0].insert_text((40, 95), note, fontname="helv", fontsize=10)

    with_editor = rng.random() < 0.6
    out = incremental_edit(pdf, edit, spec.issued + timedelta(days=rng.randint(2, 12)),
                           producer=rng.choice(EDITORS) if with_editor else None)
    return out, None, f"Ajout « {note} » dans une mise à jour incrémentale", \
        "editor_visible" if with_editor else "no_editor_trace"


# 3 -------------------------------------------------------------------------
def white_rect_amount(rng, spec: DocSpec, pdf: bytes):
    doc = pymupdf.open(stream=pdf, filetype="pdf")
    page = doc[0]
    old = fmt_amount(spec.total, spec.lang)
    hits = [r for r in page.search_for(old) if r.x0 > 400]
    if not hits:
        raise RuntimeError("total not found")
    r = hits[-1]
    new_total = round(spec.total * rng.uniform(1.3, 2.4), 2)
    new_s = fmt_amount(new_total, spec.lang)
    patch = pymupdf.Rect(r.x0 - 25, r.y0 - 1, r.x1 + 2, r.y1 + 1)
    page.draw_rect(patch, color=None, fill=(1, 1, 1), overlay=True)
    font = rng.choice(["helv", "helv", "tiro", "cour"])
    width = pymupdf.get_text_length(new_s, fontname=font, fontsize=10)
    page.insert_text((550 - width, r.y1 - 2.2), new_s, fontname=font, fontsize=10)
    meta = dict(doc.metadata)
    meta["modDate"] = (spec.issued + timedelta(days=rng.randint(1, 6))).strftime("D:%Y%m%d%H%M%S+03'00'")
    doc.set_metadata(meta)
    out = doc.tobytes(garbage=0, deflate=True)
    doc.close()
    return out, None, f"Total {old} masqué et remplacé par {new_s} (police {font})", font


# 4 -------------------------------------------------------------------------
def invalid_container(rng, spec: DocSpec, pdf: bytes):
    s = copy.deepcopy(spec)
    i = rng.randrange(len(s.containers))
    c = s.containers[i]
    bad = c[:10] + str((int(c[10]) + rng.randint(1, 9)) % 10)
    s.containers[i] = bad
    return render_final(s), None, f"Conteneur {c} remplacé par {bad} (clé invalide)", s.kind


# 5 -------------------------------------------------------------------------
def inconsistent_totals(rng, spec: DocSpec, pdf: bytes, variant: int):
    s = copy.deepcopy(spec)
    if variant % 3 == 0:
        s.total = round(s.total * rng.uniform(1.1, 1.6), 2)
        desc, sub = "Total gonflé sans modifier les lignes", "total"
    elif variant % 3 == 1:
        name, qty, unit, amount = s.lines[0]
        new_amount = round(amount * rng.uniform(1.5, 3.0), 2)
        s.lines[0] = (name, qty, unit, new_amount)
        recompute_totals(s)
        desc, sub = "Montant d'une ligne gonflé (quantité × prix unitaire faux), totaux recalculés", "line"
    else:
        s.tax = round(s.tax * rng.uniform(1.4, 2.0), 2)
        s.total = round(s.subtotal + s.tax, 2)
        desc, sub = "Taxe gonflée, total recalculé", "tax"
    return render_final(s), None, desc, sub


# 6 -------------------------------------------------------------------------
def lookalike_domain(rng, domain: str, variant: int) -> tuple[str, str]:
    label, tld = domain.rsplit(".", 1)
    v = variant % 5
    if v == 0 and "m" in label:
        return label.replace("m", "rn", 1) + "." + tld, "rn_for_m"
    if v == 1:
        return label + ".test", "tld_swap"
    if v == 2 and "-" in label:
        return label.replace("-", "", 1) + "." + tld, "hyphen_removed"
    if v == 3:
        cyr = label.replace("a", "\u0430", 1)  # Cyrillic a
        return cyr.encode("idna").decode("ascii") + "." + tld, "idn_homoglyph"
    i = rng.randrange(1, len(label) - 1)
    return label[:i] + label[i + 1:] + "." + tld, "letter_dropped"


def lookalike_email(rng, spec: DocSpec, pdf: bytes, variant: int, pdf_name: str):
    fake_domain, sub = lookalike_domain(rng, spec.supplier.domain, variant)
    new_iban = attacker_iban(rng)
    auth = auth_results(fake_domain, spf=rng.choice(["pass", "softfail"]), dkim="none", dmarc="fail")
    reply_to = f"paiements.{spec.supplier.key}@relay-mail.invalid" if variant % 2 == 0 else None
    eml = bec_email(rng, spec.supplier, spec.number, pdf, pdf_name, spec.issued, new_iban,
                    from_domain=fake_domain, auth=auth, reply_to=reply_to)
    return pdf, eml, f"E-mail depuis {fake_domain} (sosie de {spec.supplier.domain}), DMARC fail", sub


# 7 -------------------------------------------------------------------------
def clean_recreation(rng, spec: DocSpec, pdf: bytes, variant: int):
    s = copy.deepcopy(spec)
    if variant < 3:
        s.iban = attacker_iban(rng)
        return render_final(s), s.iban, "Facture recréée à l'identique avec un IBAN de l'attaquant", "7a_new_iban"
    inflated = []
    for name, qty, unit, _ in s.lines:
        q = qty + rng.randint(1, 3)
        inflated.append((name, q, unit, round(q * unit, 2)))
    s.lines = inflated
    recompute_totals(s)
    return render_final(s), None, ("Facture recréée avec des quantités gonflées, arithmétique "
                                   "cohérente, coordonnées inchangées"), "7b_consistent_inflation"
