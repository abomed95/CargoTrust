"""Opaque white rectangles hiding text, and text written on top of such patches."""

from __future__ import annotations

from cargotrust.findings import Finding
from cargotrust.pdfmodel import PdfModel, _inside, char_center, covered_chars


def check(model: PdfModel) -> list[Finding]:
    findings: list[Finding] = []
    for page in model.pages:
        area = page.width * page.height
        for span in page.spans:
            if span.invisible:
                continue
            hidden = covered_chars(page, span)
            if hidden:
                txt = "".join(span.chars[i].c for i in hidden).strip()
                findings.append(Finding(
                    "OVERLAY_HIDDEN_TEXT", "forensics", "critical",
                    f"Page {page.number + 1} : du texte est masqué par un rectangle blanc "
                    f"posé par-dessus (texte caché : « {txt[:60]} »).",
                    {"page": page.number + 1, "hidden_text": txt[:200], "span": span.text[:200]},
                    "Ne vous fiez pas au montant ou aux coordonnées affichés : obtenez le "
                    "document original auprès de l'émetteur par un canal connu.",
                ))
        # Small white patches drawn late in the page with text on top.
        for rect in page.rects:
            if not rect.is_white:
                continue
            x0, y0, x1, y1 = rect.rect
            r_area = (x1 - x0) * (y1 - y0)
            if r_area <= 0 or r_area > 0.05 * area:
                continue
            late = page.max_seqno and rect.seqno >= 0.8 * page.max_seqno
            on_top = [s for s in page.spans if s.seqno > rect.seqno and not s.invisible
                      and any(_inside(char_center(c), rect.rect) for c in s.chars if not c.c.isspace())]
            if late and on_top:
                findings.append(Finding(
                    "OVERLAY_PATCH_WITH_TEXT", "forensics", "high",
                    f"Page {page.number + 1} : un petit cache blanc a été ajouté tardivement "
                    f"dans le flux de la page, avec du texte réécrit dessus "
                    f"(« {on_top[0].text.strip()[:60]} »).",
                    {"page": page.number + 1, "rect": [round(v, 1) for v in rect.rect],
                     "text_on_top": on_top[0].text.strip()[:200],
                     "rect_seqno": rect.seqno, "max_seqno": page.max_seqno},
                ))
    return _dedupe(findings)


def _dedupe(findings: list[Finding]) -> list[Finding]:
    seen, out = set(), []
    for f in findings:
        key = (f.code, f.evidence.get("page"), f.evidence.get("hidden_text") or f.evidence.get("text_on_top"))
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out
