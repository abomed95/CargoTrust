"""Font consistency: mixed fonts within one field/line, rare fonts on amounts; image-only pages."""

from __future__ import annotations

import re
from collections import Counter

from cargotrust.findings import Finding
from cargotrust.pdfmodel import PdfModel

DIGITS_RE = re.compile(r"\d")


def _family(font: str) -> str:
    name = font.split("+", 1)[-1].lower()
    name = re.sub(r"[-,](bold|italic|oblique|regular|roman|bolditalic|boldoblique|medium|light).*$", "", name)
    aliases = {"helv": "helvetica", "arial": "helvetica", "arialmt": "helvetica",
               "tiro": "times", "times-roman": "times", "timesnewroman": "times",
               "cour": "courier", "couriernew": "courier"}
    return aliases.get(name, name)


def check(model: PdfModel) -> list[Finding]:
    findings: list[Finding] = []
    families = Counter()
    for page in model.pages:
        for s in page.spans:
            if not s.invisible and s.text.strip():
                families[_family(s.font)] += len(s.text.strip())
    total = sum(families.values()) or 1
    for page in model.pages:
        rows: list[list] = []
        for s in page.spans:
            if s.invisible or not s.text.strip() or not s.chars:
                continue
            base = s.chars[0].origin[1]
            for row in rows:
                if abs(row[0].chars[0].origin[1] - base) <= 2.0:
                    row.append(s)
                    break
            else:
                rows.append([s])
        for row in rows:
            fams = {_family(s.font) for s in row}
            if len(fams) < 2:
                continue
            row.sort(key=lambda s: s.bbox[0])
            # A rare font family (<3% of the document) carrying digits on a line.
            rare = [s for s in row if families[_family(s.font)] / total < 0.03 and DIGITS_RE.search(s.text)]
            if rare:
                line_text = " ".join(s.text.strip() for s in row)
                findings.append(Finding(
                    "FONT_MIXED_IN_FIELD", "forensics", "high",
                    f"Page {page.number + 1} : police différente au sein d'une même ligne "
                    f"(« {line_text[:70]} ») ; la valeur « {rare[0].text.strip()[:30]} » utilise "
                    f"la police {rare[0].font}, rare dans le document.",
                    {"page": page.number + 1, "line": line_text[:200],
                     "fonts": sorted({s.font for s in row}), "rare_value": rare[0].text.strip()},
                    "Comparez avec un document antérieur du même émetteur : une valeur "
                    "réécrite dans une autre police est un signe classique de retouche.",
                ))
    # Image-only pages: forensic text analysis impossible.
    for page in model.pages:
        visible = sum(len(s.text.strip()) for s in page.spans if not s.invisible)
        if page.image_count and visible < 20 and page.image_coverage > 0.5:
            findings.append(Finding(
                "PAGE_IMAGE_ONLY", "forensics", "low",
                f"Page {page.number + 1} : page constituée d'une image sans couche texte "
                "(scan ou impression-numérisation). Les contrôles de texte, de police et de "
                "recouvrement ne peuvent pas s'appliquer ; l'OCR n'est pas activé dans ce prototype.",
                {"page": page.number + 1, "image_coverage": round(page.image_coverage, 2)},
                "Exigez la version numérique native du document (PDF émis par le système de l'émetteur).",
            ))
    return findings
