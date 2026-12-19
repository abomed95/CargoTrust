"""Render SYNTHÉTIQUE genuine port/logistics documents (invoice, B/L, VGM, e-DO) with reportlab.

Every number is internally consistent: valid ISO 6346 containers, valid IMO numbers,
correct invoice arithmetic, VGM = tare + cargo, and the supplier's registered IBAN.
"""

from __future__ import annotations

import io
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import pymupdf
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from synthetic.common import (CARRIERS, CONSIGNEES, FOOTER, GOODS, PORT_DISCHARGE, PORTS_LOAD,
                              SERVICES_EN, SERVICES_FR, SHIPPERS, Supplier, World,
                              container_number, fmt_amount, fmt_weight)

CREATOR = "PortERP 4.2 (SYNTHÉTIQUE)"
W, H = A4

T = {  # labels per language
    "fr": {
        "invoice": "FACTURE", "bl": "CONNAISSEMENT (BILL OF LADING)", "vgm": "DÉCLARATION VGM — MASSE BRUTE VÉRIFIÉE",
        "edo": "BON À DÉLIVRER ÉLECTRONIQUE (e-DO)", "inv_no": "N° facture", "date": "Date d'émission",
        "issuer": "Émetteur", "email": "E-mail", "phone": "Téléphone", "bank": "Banque", "iban": "IBAN",
        "client": "Client", "vessel": "Navire", "imo": "IMO", "bl_no": "N° B/L", "containers": "Conteneurs",
        "desc": "Description", "qty": "Qté", "unit": "Prix unitaire", "amount": "Montant",
        "subtotal": "Sous-total HT", "tax": "TVA (10 %)", "total": "Total TTC", "currency": "Devise",
        "due": "Échéance", "terms": "Paiement par virement à 30 jours sur le compte ci-dessus.",
        "shipper": "Chargeur", "consignee": "Destinataire", "pol": "Port de chargement",
        "pod": "Port de déchargement", "goods": "Marchandise", "container": "Conteneur",
        "seal": "Scellé", "tare": "Tare (kg)", "cargo": "Poids marchandise (kg)",
        "gross": "Masse brute vérifiée (kg)", "method": "Méthode", "signatory": "Signataire",
        "doc_no": "N° document", "release": "Remise autorisée à", "valid": "Valable jusqu'au",
        "agent": "Agent maritime",
    },
    "en": {
        "invoice": "INVOICE", "bl": "BILL OF LADING", "vgm": "VERIFIED GROSS MASS (VGM) DECLARATION",
        "edo": "ELECTRONIC DELIVERY ORDER (e-DO)", "inv_no": "Invoice No.", "date": "Issue date",
        "issuer": "Issued by", "email": "E-mail", "phone": "Phone", "bank": "Bank", "iban": "IBAN",
        "client": "Bill to", "vessel": "Vessel", "imo": "IMO", "bl_no": "B/L No.", "containers": "Containers",
        "desc": "Description", "qty": "Qty", "unit": "Unit price", "amount": "Amount",
        "subtotal": "Subtotal", "tax": "VAT (10 %)", "total": "Total due", "currency": "Currency",
        "due": "Due date", "terms": "Payment by bank transfer within 30 days to the account above.",
        "shipper": "Shipper", "consignee": "Consignee", "pol": "Port of loading",
        "pod": "Port of discharge", "goods": "Goods", "container": "Container",
        "seal": "Seal", "tare": "Tare (kg)", "cargo": "Cargo weight (kg)",
        "gross": "Verified gross mass (kg)", "method": "Method", "signatory": "Signatory",
        "doc_no": "Document No.", "release": "Release to", "valid": "Valid until",
        "agent": "Shipping agent",
    },
}


@dataclass
class DocSpec:
    """Everything needed to (re)render a document; forgeries mutate a copy of this."""
    kind: str  # invoice | bl | vgm | edo
    supplier: Supplier
    lang: str
    number: str
    issued: datetime
    consignee: str
    vessel: tuple[str, str]
    bl_number: str
    containers: list[str]
    currency: str = "USD"
    lines: list[tuple[str, float, float, float]] = field(default_factory=list)
    subtotal: float = 0.0
    tax: float = 0.0
    total: float = 0.0
    iban: str = ""
    phone: str = ""
    email: str = ""
    shipper: str = ""
    pol: str = ""
    goods: str = ""
    weights: list[tuple[float, float, float]] = field(default_factory=list)  # tare, cargo, gross
    seals: list[str] = field(default_factory=list)
    note: str = ""  # optional extra line printed on the document


def make_spec(rng, world: World, kind: str, supplier: Supplier, issued: datetime) -> DocSpec:
    lang = supplier.lang
    carrier = rng.choice(CARRIERS)
    vessel = rng.choice(world.vessels)
    n_cont = rng.randint(1, 3)
    containers = [container_number(rng, carrier[2]) for _ in range(n_cont)]
    if carrier[0] == "CTXL":
        bl = f"CTXL{rng.randint(10**8, 10**9 - 1)}"
    elif carrier[0] == "RSLN":
        bl = f"RSLN{rng.choice(['DJ', 'AE', 'IN'])}{rng.randint(10**6, 10**7 - 1)}"
    else:
        bl = f"GOTA{rng.randint(10**9, 10**10 - 1)}"
    spec = DocSpec(kind, supplier, lang, "", issued, rng.choice(CONSIGNEES), vessel, bl, containers,
                   currency=rng.choice(["USD", "USD", "DJF"]), iban=supplier.iban, phone=supplier.phone,
                   email=f"facturation@{supplier.domain}" if lang == "fr" else f"billing@{supplier.domain}",
                   shipper=rng.choice(SHIPPERS), pol=rng.choice(PORTS_LOAD), goods=rng.choice(GOODS))
    year = issued.year
    if kind == "invoice":
        spec.number = f"{supplier.key[:3].upper()}-{year}-{rng.randint(1000, 9999)}"
        services = SERVICES_FR if lang == "fr" else SERVICES_EN
        factor = 177.72 if spec.currency == "DJF" else 1.0
        for name in rng.sample(services, rng.randint(2, 5)):
            qty = rng.randint(1, 4) if "Fret" not in name and "freight" not in name else n_cont
            unit = round(rng.uniform(80, 2400) * factor, 2)
            spec.lines.append((name, qty, unit, round(qty * unit, 2)))
        recompute_totals(spec)
    else:
        prefix = {"bl": "BL", "vgm": "VGM", "edo": "DO"}[kind]
        spec.number = f"{prefix}-{year}-{rng.randint(10000, 99999)}"
        for _ in containers:
            tare = rng.choice([2200, 2250, 3750, 3800, 3900])
            cargo = rng.randint(8000, 26000)
            spec.weights.append((tare, cargo, tare + cargo))
            spec.seals.append(f"SL{rng.randint(100000, 999999)}")
    return spec


def recompute_totals(spec: DocSpec) -> None:
    spec.subtotal = round(sum(line[3] for line in spec.lines), 2)
    spec.tax = round(spec.subtotal * 0.10, 2)
    spec.total = round(spec.subtotal + spec.tax, 2)


# --------------------------------------------------------------------------- rendering

def _header(c: canvas.Canvas, spec: DocSpec, title: str) -> float:
    c.setFillColorRGB(0.11, 0.27, 0.45)
    c.rect(0, H - 70, W, 70, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(40, H - 40, spec.supplier.name)
    c.setFont("Helvetica", 9)
    c.drawString(40, H - 56, f"Djibouti — {spec.supplier.domain}")
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, H - 100, title)
    return H - 125


def _kv(c: canvas.Canvas, y: float, label: str, value: str, x: float = 40) -> float:
    c.setFont("Helvetica", 10)
    c.drawString(x, y, f"{label} : {value}")
    return y - 15


def _footer(c: canvas.Canvas) -> None:
    c.setFont("Helvetica-Oblique", 7)
    c.setFillColorRGB(0.4, 0.4, 0.4)
    c.drawString(40, 30, FOOTER)
    c.setFillColorRGB(0, 0, 0)


def _common_block(c, spec: DocSpec, y: float, t: dict) -> float:
    no_label = t["inv_no"] if spec.kind == "invoice" else t["doc_no"]
    y = _kv(c, y, no_label, spec.number)
    y = _kv(c, y, t["date"], spec.issued.strftime("%d/%m/%Y"))
    y = _kv(c, y, t["issuer"], spec.supplier.name)
    y = _kv(c, y, t["email"], spec.email)
    y = _kv(c, y, t["phone"], spec.phone)
    return y - 6


def render(spec: DocSpec) -> bytes:
    t = T[spec.lang]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"{spec.kind} {spec.number} ({'SYNTHÉTIQUE'})")
    c.setAuthor(spec.supplier.name)
    c.setCreator(CREATOR)
    title = {"invoice": t["invoice"], "bl": t["bl"], "vgm": t["vgm"], "edo": t["edo"]}[spec.kind]
    y = _header(c, spec, title)
    y = _common_block(c, spec, y, t)
    if spec.kind == "invoice":
        y = _kv(c, y, t["client"], spec.consignee)
        y = _kv(c, y, t["vessel"], spec.vessel[0])
        y = _kv(c, y, t["imo"], spec.vessel[1])
        y = _kv(c, y, t["bl_no"], spec.bl_number)
        y = _kv(c, y, t["containers"], ", ".join(spec.containers))
        y = _kv(c, y, t["currency"], spec.currency)
        y -= 10
        c.setFont("Helvetica-Bold", 10)
        c.drawString(40, y, t["desc"])
        c.drawRightString(330, y, t["qty"])
        c.drawRightString(440, y, t["unit"])
        c.drawRightString(550, y, t["amount"])
        c.line(40, y - 4, 555, y - 4)
        y -= 18
        c.setFont("Helvetica", 10)
        for desc, qty, unit, amount in spec.lines:
            c.drawString(40, y, desc)
            c.drawRightString(330, y, f"{qty:g}")
            c.drawRightString(440, y, fmt_amount(unit, spec.lang))
            c.drawRightString(550, y, fmt_amount(amount, spec.lang))
            y -= 15
        c.line(40, y + 8, 555, y + 8)
        y -= 6
        for label, value in ((t["subtotal"], spec.subtotal), (t["tax"], spec.tax), (t["total"], spec.total)):
            c.setFont("Helvetica-Bold" if label == t["total"] else "Helvetica", 10)
            c.drawString(330, y, f"{label} :")
            c.drawRightString(550, y, fmt_amount(value, spec.lang))
            y -= 15
        y -= 15
        y = _kv(c, y, t["bank"], spec.supplier.bank)
        y = _kv(c, y, t["iban"], " ".join(spec.iban[i:i + 4] for i in range(0, len(spec.iban), 4)))
        y = _kv(c, y, t["due"], (spec.issued + timedelta(days=30)).strftime("%d/%m/%Y"))
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(40, y - 5, t["terms"])
        y -= 20
    else:
        y = _kv(c, y, t["vessel"], spec.vessel[0])
        y = _kv(c, y, t["imo"], spec.vessel[1])
        y = _kv(c, y, t["bl_no"], spec.bl_number)
        if spec.kind in ("bl", "edo"):
            y = _kv(c, y, t["shipper"], spec.shipper)
            y = _kv(c, y, t["consignee"], spec.consignee)
            y = _kv(c, y, t["pol"], spec.pol)
            y = _kv(c, y, t["pod"], PORT_DISCHARGE)
            y = _kv(c, y, t["goods"], spec.goods)
        if spec.kind == "edo":
            y = _kv(c, y, t["release"], spec.consignee)
            y = _kv(c, y, t["valid"], (spec.issued + timedelta(days=10)).strftime("%d/%m/%Y"))
        if spec.kind == "vgm":
            y = _kv(c, y, t["shipper"], spec.shipper)
            y = _kv(c, y, t["method"], "SOLAS méthode 2" if spec.lang == "fr" else "SOLAS method 2")
        y -= 10
        for i, cont in enumerate(spec.containers):
            tare, cargo, gross = spec.weights[i]
            y = _kv(c, y, t["container"], cont)
            if spec.kind == "vgm":
                y = _kv(c, y, t["tare"], fmt_weight(tare, spec.lang), x=60)
                y = _kv(c, y, t["cargo"], fmt_weight(cargo, spec.lang), x=60)
                y = _kv(c, y, t["gross"], fmt_weight(gross, spec.lang), x=60)
            else:
                y = _kv(c, y, t["seal"], spec.seals[i], x=60)
            y -= 4
        if spec.kind == "vgm":
            y = _kv(c, y, t["signatory"], spec.supplier.contact)
    if spec.note:
        c.setFont("Helvetica-Bold", 10)
        c.drawString(40, y - 10, spec.note)
    _footer(c)
    c.showPage()
    c.save()
    return buf.getvalue()


def set_dates(pdf: bytes, created: datetime, modified: datetime | None = None,
              producer: str | None = None, creator: str | None = None) -> bytes:
    """Rewrite metadata dates with a full (non-incremental) save."""
    doc = pymupdf.open(stream=pdf, filetype="pdf")
    meta = dict(doc.metadata)
    meta["creationDate"] = pdf_date(created)
    meta["modDate"] = pdf_date(modified or created)
    if producer:
        meta["producer"] = producer
    if creator:
        meta["creator"] = creator
    doc.set_metadata(meta)
    out = doc.tobytes(garbage=0, deflate=True)
    doc.close()
    return out


def render_final(spec: DocSpec) -> bytes:
    return set_dates(render(spec), spec.issued)


def write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def rasterize(pdf: bytes, dpi: int = 110) -> bytes:
    """Turn a PDF into an image-only PDF (simulates a scan; no text layer)."""
    src = pymupdf.open(stream=pdf, filetype="pdf")
    out = pymupdf.open()
    for page in src:
        pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
        p = out.new_page(width=page.rect.width, height=page.rect.height)
        p.insert_image(p.rect, stream=pix.tobytes("png"))
    meta = dict(src.metadata)
    meta["producer"] = "ScanStation 3 (SYNTHÉTIQUE)"
    out.set_metadata(meta)
    data = out.tobytes(garbage=3, deflate=True)
    src.close()
    out.close()
    return data


def pdf_date(dt: datetime) -> str:
    return dt.strftime("D:%Y%m%d%H%M%S+03'00'")


def incremental_edit(pdf: bytes, edit, modified: datetime, producer: str | None = None) -> bytes:
    """Apply `edit(doc)` then save as an *incremental update* (appended revision)."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "doc.pdf"
        path.write_bytes(pdf)
        doc = pymupdf.open(path)
        edit(doc)
        meta = dict(doc.metadata)
        meta["modDate"] = pdf_date(modified)
        if producer:
            meta["producer"] = producer
        doc.set_metadata(meta)
        doc.saveIncr()
        doc.close()
        return path.read_bytes()


def add_signature_stamp(pdf: bytes, when: datetime, label: str) -> bytes:
    """Legitimate incremental update: a reviewer adds a 'visa' stamp annotation (genuine noise)."""
    def edit(doc):
        annot = doc[0].add_freetext_annot(pymupdf.Rect(400, 80, 560, 110), label, fontsize=8,
                                          text_color=(0, 0.3, 0))
        annot.update()
    return incremental_edit(pdf, edit, when)
