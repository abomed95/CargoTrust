"""Incremental updates: count %%EOF markers / startxref sections and objects added later."""

from __future__ import annotations

import re

import pymupdf

from cargotrust.findings import Finding
from cargotrust.pdfmodel import PdfModel

EOF_RE = re.compile(rb"%%EOF")
OBJ_RE = re.compile(rb"(\d+)\s+(\d+)\s+obj\b")
SIG_RE = re.compile(rb"/Type\s*/Sig\b|/ByteRange\s*\[")


def analyze(raw: bytes) -> dict:
    eofs = [m.end() for m in EOF_RE.finditer(raw)]
    # Ignore a trailing %%EOF that only differs by whitespace from the end of file.
    revisions = max(len(eofs), 1)
    added_objects: list[int] = []
    content_touched = False
    annots_changed = False
    if len(eofs) > 1:
        tail = raw[eofs[0]:]
        added_objects = sorted({int(m.group(1)) for m in OBJ_RE.finditer(tail)})
        content_touched, annots_changed = compare_first_revision(raw, eofs[0])
    return {
        "revisions": revisions,
        "eof_offsets": eofs,
        "objects_added_after_first_revision": added_objects[:50],
        "content_touched": content_touched,
        "annotations_changed": annots_changed,
        "has_signature": bool(SIG_RE.search(raw)),
    }


def compare_first_revision(raw: bytes, first_eof: int) -> tuple[bool, bool]:
    """Re-open the original revision and compare page content streams and annotations.

    Returns (page_content_changed, annotations_changed). An update that only adds
    annotations (stamp, comment, signature appearance) is far less suspicious than one
    that rewrites what the page itself displays.
    """
    try:
        first = pymupdf.open(stream=raw[:first_eof], filetype="pdf")
        last = pymupdf.open(stream=raw, filetype="pdf")
    except Exception:
        return True, False  # cannot tell: stay conservative
    try:
        if first.page_count != last.page_count:
            return True, False
        content, annots = False, False
        for p1, p2 in zip(first, last):
            if p1.read_contents() != p2.read_contents():
                content = True
            n1 = len(list(p1.annots() or []))
            n2 = len(list(p2.annots() or []))
            if n1 != n2:
                annots = True
        return content, annots
    except Exception:
        return True, False
    finally:
        first.close()
        last.close()


def check(model: PdfModel) -> list[Finding]:
    info = analyze(model.raw)
    if info["revisions"] <= 1:
        return []
    n_upd = info["revisions"] - 1
    if info["has_signature"]:
        return [Finding(
            "PDF_INCREMENTAL_SIGNED", "forensics", "low",
            f"{n_upd} mise(s) à jour incrémentale(s) dans un PDF signé : normal pour une "
            "signature électronique, mais vérifiez que la signature couvre la dernière révision.",
            info,
        )]
    if info["content_touched"]:
        return [Finding(
            "PDF_INCREMENTAL_UPDATE", "forensics", "medium",
            f"Le PDF contient {info['revisions']} révisions : le contenu affiché de la page a été "
            f"modifié dans une mise à jour incrémentale ajoutée après la version d'origine "
            f"({len(info['objects_added_after_first_revision'])} objet(s) ajouté(s) ou remplacé(s)).",
            info,
            "Demandez la version d'origine du document directement à l'émetteur.",
        )]
    what = "des annotations (tampon, commentaire)" if info["annotations_changed"] else "des métadonnées ou objets annexes"
    return [Finding(
        "PDF_INCREMENTAL_ANNOTATION", "forensics", "low",
        f"Le PDF contient {info['revisions']} révisions ; la mise à jour ajoute {what} sans "
        "modifier le contenu de la page (pratique courante : visa, signature, commentaire).",
        info,
    )]
