"""Extract visible text and business fields (FR/EN templates) from a PDF.

Text is rebuilt from PyMuPDF's text trace so that characters hidden under an opaque
white rectangle drawn *afterwards* are excluded: the extractor reads what a human sees.
pdfplumber is used as a fallback when the trace is empty or unavailable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from cargotrust.pdfmodel import PdfModel, covered_chars
from cargotrust.validators import bank_account, imo, iso6346
from cargotrust.validators.invoice_math import InvoiceFigures, LineItem

DOC_TYPES = {
    "invoice": [r"\bFACTURE\b", r"\bINVOICE\b"],
    "bill_of_lading": [r"\bCONNAISSEMENT\b", r"BILL OF LADING"],
    "vgm": [r"\bVGM\b", r"VERIFIED GROSS MASS", r"MASSE BRUTE V[ÉE]RIFI[ÉE]E"],
    "delivery_order": [r"\bE-?DO\b", r"DELIVERY ORDER", r"BON [ÀA] D[ÉE]LIVRER"],
}

LABELS = {
    "invoice_number": r"N°\s*facture|Facture\s*n°|Invoice\s*(?:No\.?|number|#)",
    "document_number": r"N°\s*document|Document\s*No\.?|N°\s*e-DO|e-DO\s*No\.?|N°\s*VGM|VGM\s*No\.?",
    "date": r"Date\s*d'émission|Date\s*d’émission|Issue\s*date|Invoice\s*date|Date",
    "issuer": r"Émetteur|Emetteur|Issued\s*by|Fournisseur|Supplier",
    "email": r"E-?mail|Courriel",
    "phone": r"Téléphone|Tél\.?|Phone|Tel\.?",
    "iban": r"IBAN",
    "account": r"N°\s*de\s*compte|Account\s*No\.?",
    "bank": r"Banque|Bank",
    "vessel": r"Navire|Vessel",
    "bl_number": r"N°\s*B/L|B/L\s*No\.?|N°\s*connaissement|Bill\s*of\s*lading\s*No\.?",
    "consignee": r"Destinataire|Consignee",
    "currency": r"Devise|Currency",
    "subtotal": r"Sous-total(?:\s*HT)?|Subtotal",
    "total": r"Total\s*TTC|Total\s*à\s*payer|Total\s*due|Total\s*amount",
    "tare": r"Tare(?:\s*\(kg\))?",
    "cargo_weight": r"Poids\s*(?:net\s*)?marchandise(?:\s*\(kg\))?|Cargo\s*weight(?:\s*\(kg\))?",
    "gross_mass": r"Masse\s*brute\s*vérifiée(?:\s*\(kg\))?|Verified\s*gross\s*mass(?:\s*\(kg\))?",
}
TAX_RE = re.compile(r"(?im)^\s*(?:TVA|VAT|Tax|Taxe)\s*\(?\s*(\d+(?:[.,]\d+)?)\s*%\s*\)?\s*[:：]?\s+(.+?)\s*$")
ITEM_HEADER_RE = re.compile(r"(?i)\b(Qté|Qty|Quantité|Quantity)\b")
ITEM_END_RE = re.compile(r"(?i)^\s*(Sous-total|Subtotal)")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

AMOUNT_TOKEN = r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:,\d{2})?|\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\d{1,3}(?:\.\d{3})+,\d{2}|\d+(?:[.,]\d{1,2})?"
AMOUNT_RE = re.compile(rf"(?<![\d,.])({AMOUNT_TOKEN})(?![\d])")


@dataclass
class ExtractedDocument:
    doc_type: str = "unknown"
    language: str = "unknown"
    fields: dict = field(default_factory=dict)
    containers: list[str] = field(default_factory=list)
    imos: list[str] = field(default_factory=list)
    ibans: list[str] = field(default_factory=list)
    figures: InvoiceFigures = field(default_factory=InvoiceFigures)
    vgm: dict = field(default_factory=dict)
    vgm_entries: list[dict] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    text: str = ""
    method: str = "pymupdf-visible"
    hidden_text: list[dict] = field(default_factory=list)

    @property
    def supplier_email_domain(self) -> str | None:
        email = self.fields.get("email")
        if email and "@" in email:
            return email.split("@", 1)[1].lower().strip(" .>")
        return None


def parse_amount(s: str | None) -> float | None:
    if s is None:
        return None
    m = AMOUNT_RE.search(s.replace("\u00a0", " ").replace("\u202f", " "))
    if not m:
        return None
    tok = m.group(1).replace(" ", "")
    if "," in tok and "." in tok:
        if tok.rfind(",") > tok.rfind("."):
            tok = tok.replace(".", "").replace(",", ".")
        else:
            tok = tok.replace(",", "")
    elif "," in tok:
        tok = tok.replace(",", ".") if re.search(r",\d{1,2}$", tok) else tok.replace(",", "")
    elif "." in tok and re.search(r"\.\d{3}$", tok):
        tok = tok.replace(".", "")
    try:
        return float(tok)
    except ValueError:
        return None


def _visible_lines(model: PdfModel) -> tuple[list[str], list[dict]]:
    lines: list[str] = []
    hidden: list[dict] = []
    for page in model.pages:
        segments = []  # (baseline, x0, x1, text, size)
        for span in page.spans:
            if span.invisible or not span.chars:
                continue
            hid = set(covered_chars(page, span))
            if hid:
                hidden.append({"page": page.number + 1,
                               "text": "".join(span.chars[i].c for i in sorted(hid)),
                               "span": span.text})
            cur: list = []
            for i, ch in enumerate(span.chars):
                if i in hid:
                    if cur:
                        segments.append(cur)
                        cur = []
                    continue
                cur.append(ch)
            if cur:
                segments.append(cur)
        rows: list[list[tuple]] = []
        for seg in segments:
            text = "".join(ch.c for ch in seg)
            if not text.strip():
                continue
            baseline = seg[0].origin[1]
            size = max(seg[0].bbox[3] - seg[0].bbox[1], 1.0)
            item = (baseline, seg[0].bbox[0], seg[-1].bbox[2], text, size)
            for row in rows:
                if abs(row[0][0] - baseline) <= 2.0:
                    row.append(item)
                    break
            else:
                rows.append([item])
        rows.sort(key=lambda r: r[0][0])
        for row in rows:
            row.sort(key=lambda it: it[1])
            out = ""
            prev_x1 = None
            for _, x0, x1, text, size in row:
                if prev_x1 is not None:
                    gap = x0 - prev_x1
                    if gap > size * 1.2:
                        out = out.rstrip() + "  "
                    elif gap > size * 0.15 and not out.endswith(" ") and not text.startswith(" "):
                        out += " "
                out += text
                prev_x1 = x1
            lines.append(re.sub(r"[ ]{3,}", "  ", out.strip()))
    return lines, hidden


def _pdfplumber_lines(path: str) -> list[str]:
    try:
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            text = "\n".join((p.extract_text() or "") for p in pdf.pages)
        return [ln for ln in text.splitlines() if ln.strip()]
    except Exception:
        return []


def _field(text: str, label_re: str) -> str | None:
    m = re.search(rf"(?im)^\s*(?:{label_re})\s*[:：]\s*(.+?)\s*$", text)
    if not m:
        # also allow label in the middle of a line separated by double spaces
        m = re.search(rf"(?im)(?:^|  )(?:{label_re})\s*[:：]\s*(.+?)(?:  |$)", text)
    return m.group(1).strip() if m else None


def _parse_item_line(line: str) -> LineItem | None:
    cols = [c for c in re.split(r"\s{2,}", line.strip()) if c]
    if len(cols) >= 4:
        q, u, a = parse_amount(cols[-3]), parse_amount(cols[-2]), parse_amount(cols[-1])
        if None not in (q, u, a):
            return LineItem(" ".join(cols[:-3]), q, u, a)
    # Fallback: single-spaced line, try every split from the right.
    toks = line.split()
    best = None
    for k_amt in range(1, 4):
        for k_unit in range(1, 4):
            if k_amt + k_unit + 2 > len(toks):
                continue
            amt_s = " ".join(toks[-k_amt:])
            unit_s = " ".join(toks[-k_amt - k_unit:-k_amt])
            qty_s = toks[-k_amt - k_unit - 1]
            if not all(re.fullmatch(AMOUNT_TOKEN, s) for s in (amt_s, unit_s, qty_s)):
                continue
            q, u, a = parse_amount(qty_s), parse_amount(unit_s), parse_amount(amt_s)
            cand = LineItem(" ".join(toks[:-k_amt - k_unit - 1]), q, u, a)
            if abs(q * u - a) <= 0.02:
                return cand
            best = best or cand
    return best


def extract(model: PdfModel) -> ExtractedDocument:
    doc = ExtractedDocument()
    lines, hidden = _visible_lines(model)
    if not lines:
        lines = _pdfplumber_lines(model.path)
        doc.method = "pdfplumber"
    doc.lines = lines
    doc.hidden_text = hidden
    text = "\n".join(lines)
    doc.text = text
    head = text[:600].upper()
    for dtype, pats in DOC_TYPES.items():
        if any(re.search(p, head) for p in pats):
            doc.doc_type = dtype
            break
    fr = len(re.findall(r"(?i)\b(facture|émetteur|navire|destinataire|téléphone|banque|sous-total)\b", text))
    en = len(re.findall(r"(?i)\b(invoice|issued by|vessel|consignee|phone|bank|subtotal)\b", text))
    doc.language = "fr" if fr > en else ("en" if en > fr else "unknown")

    for key, label in LABELS.items():
        val = _field(text, label)
        if val is not None:
            doc.fields[key] = val
    if "email" in doc.fields:
        m = EMAIL_RE.search(doc.fields["email"])
        doc.fields["email"] = m.group(0).lower() if m else doc.fields["email"]
    doc.containers = iso6346.find_containers(text)
    doc.imos = imo.find_imos(text)
    doc.ibans = bank_account.find_ibans(text)
    if "iban" in doc.fields:
        iban = bank_account.normalize(doc.fields["iban"])
        doc.fields["iban"] = iban
        if iban not in doc.ibans:
            doc.ibans.insert(0, iban)

    fig = InvoiceFigures()
    in_items = False
    for ln in lines:
        if ITEM_HEADER_RE.search(ln) and not in_items:
            in_items = True
            continue
        if in_items:
            if ITEM_END_RE.search(ln):
                break
            item = _parse_item_line(ln)
            if item:
                fig.lines.append(item)
    fig.subtotal = parse_amount(doc.fields.get("subtotal"))
    fig.total = parse_amount(doc.fields.get("total"))
    m = TAX_RE.search(text)
    if m:
        fig.tax_rate = parse_amount(m.group(1))
        fig.tax_amount = parse_amount(m.group(2))
    fig.currency = doc.fields.get("currency")
    doc.figures = fig
    # VGM: one (tare, cargo, gross) triple per container, in reading order.
    triples = {k: [parse_amount(v) for v in re.findall(
        rf"(?im)^\s*(?:{LABELS[k]})\s*[:：]\s*(.+?)\s*$", text)]
        for k in ("tare", "cargo_weight", "gross_mass")}
    doc.vgm_entries = [dict(zip(("tare", "cargo_weight", "gross_mass"), t))
                       for t in zip(triples["tare"], triples["cargo_weight"], triples["gross_mass"])]
    if doc.vgm_entries:
        doc.vgm = doc.vgm_entries[0]
    return doc
