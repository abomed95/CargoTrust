import io
from datetime import datetime

import pymupdf
from reportlab.pdfgen import canvas

from cargotrust.extract.text_extract import extract, parse_amount
from cargotrust.forensics import pdf_fonts, pdf_metadata, pdf_overlays, pdf_revisions
from cargotrust.pdfmodel import load_bytes
from synthetic.generate_genuine import add_signature_stamp, incremental_edit


def _pdf(draw) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    draw(c)
    c.save()
    return buf.getvalue()


def _base(c):
    c.setFont("Helvetica", 10)
    for i in range(10):
        c.drawString(50, 800 - 15 * i, f"Ligne de texte numéro {i} du document")
    c.drawString(50, 600, "Total TTC : 1 250,00")


def test_overlay_hidden_text_and_visible_extraction():
    def forged(c):
        _base(c)
        c.setFillColorRGB(1, 1, 1)
        c.rect(110, 596, 60, 14, fill=1, stroke=0)
        c.setFillColorRGB(0, 0, 0)
        c.setFont("Times-Roman", 10)
        c.drawString(112, 600, "9 999,00")
    model = load_bytes(_pdf(forged))
    codes = {f.code for f in pdf_overlays.check(model)}
    assert {"OVERLAY_HIDDEN_TEXT", "OVERLAY_PATCH_WITH_TEXT"} <= codes
    doc = extract(model)
    assert "9 999,00" in doc.text and "1 250,00" not in doc.text  # reads what a human sees
    assert any(f.code == "FONT_MIXED_IN_FIELD" for f in pdf_fonts.check(model))


def test_clean_pdf_has_no_overlay_or_font_finding():
    model = load_bytes(_pdf(_base))
    assert pdf_overlays.check(model) == []
    assert pdf_fonts.check(model) == []
    assert pdf_revisions.check(model) == []


def test_revisions_content_vs_annotation():
    base = _pdf(_base)
    when = datetime(2026, 10, 2, 10, 0)
    stamped = add_signature_stamp(base, when, "VISA")
    f = pdf_revisions.check(load_bytes(stamped))
    assert f and f[0].code == "PDF_INCREMENTAL_ANNOTATION" and f[0].severity == "low"

    def edit(doc):
        doc[0].insert_text((50, 500), "Nouveau texte", fontname="helv", fontsize=10)
    edited = incremental_edit(base, edit, when, producer="iLovePDF")
    model = load_bytes(edited)
    f = pdf_revisions.check(model)
    assert f[0].code == "PDF_INCREMENTAL_UPDATE" and f[0].severity == "medium"
    assert any(x.code == "META_EDITOR_TOOL" for x in pdf_metadata.check(model))


def test_metadata_dates():
    assert pdf_metadata.parse_pdf_date("D:20261001091200+03'00'").year == 2026
    assert pdf_metadata.parse_pdf_date("garbage") is None
    doc = pymupdf.open(stream=_pdf(_base), filetype="pdf")
    doc.set_metadata({"creationDate": "D:20261010120000Z", "modDate": "D:20261001120000Z",
                      "producer": "Smallpdf"})
    model = load_bytes(doc.tobytes())
    codes = {f.code for f in pdf_metadata.check(model, now=datetime(2026, 12, 19).astimezone())}
    assert {"META_DATES_INVERTED", "META_EDITOR_TOOL"} <= codes


def test_parse_amount_formats():
    assert parse_amount("1 250,00") == 1250.0
    assert parse_amount("1,250.00") == 1250.0
    assert parse_amount("1.250,50") == 1250.5
    assert parse_amount("12,500") == 12500.0
    assert parse_amount("USD 99.5") == 99.5
    assert parse_amount("abc") is None
