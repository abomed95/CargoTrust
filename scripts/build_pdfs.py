"""Export the French documentation to 3-5 PDF files (< 10 MB each) in docs/pdf/.

Engines tried in order (all offline):
  1. pandoc (Markdown -> HTML) + WeasyPrint
  2. pandoc (Markdown -> HTML) + headless Chromium (--print-to-pdf)
  3. pure-Python fallback: built-in Markdown subset rendered with reportlab
Force one with --engine weasyprint|chromium|reportlab.
"""

from __future__ import annotations

import argparse
import glob
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "pdf"
MAX_BYTES = 10 * 1024 * 1024

BUNDLES = [
    ("CargoTrust_01_Dossier_technique.pdf", "Dossier technique — présentation et architecture",
     ["README.md", "docs/architecture.md"]),
    ("CargoTrust_02_Modele_de_menace.pdf", "Modèle de menace — BEC et faux documents portuaires",
     ["docs/threat_model.md"]),
    ("CargoTrust_03_Resultats_evaluation.pdf", "Résultats de l'évaluation (données SYNTHÉTIQUES)",
     ["docs/results.md"]),
    ("CargoTrust_04_Limites_et_decisions.pdf", "Limites, risques et journal des décisions",
     ["docs/limits.md", "DECISIONS.md"]),
    ("CargoTrust_05_Demo_et_bilan.pdf", "Démonstration, lancement et bilan",
     ["docs/demo_script.md", "RAPPORT_FINAL.md"]),
]

CSS = """
@page { size: A4; margin: 18mm 16mm; }
body { font-family: 'DejaVu Sans', Arial, sans-serif; font-size: 10pt; line-height: 1.45; color: #1d1d1d; }
h1 { color: #1c4573; font-size: 18pt; border-bottom: 2px solid #1c4573; padding-bottom: 4px; }
h2 { color: #1c4573; font-size: 14pt; margin-top: 18px; }
h3 { font-size: 11.5pt; }
table { border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 8.5pt; }
th, td { border: 1px solid #bbb; padding: 4px 5px; vertical-align: top; }
th { background: #e8eef5; }
code { font-family: 'DejaVu Sans Mono', monospace; font-size: 8.5pt; background: #f3f3f3; padding: 0 2px; }
pre { background: #f5f5f5; padding: 8px; font-size: 8pt; white-space: pre-wrap; border-left: 3px solid #1c4573; }
blockquote { border-left: 4px solid #ef6c00; margin: 8px 0; padding: 4px 10px; background: #fff6ec; }
.cover { text-align: center; margin-top: 60mm; page-break-after: always; }
.cover h1 { border: none; font-size: 26pt; }
.cover p { font-size: 12pt; color: #444; }
.doc { page-break-before: always; }
"""


def cover_html(title: str) -> str:
    return (f'<div class="cover"><h1>CargoTrust</h1><p><b>{html.escape(title)}</b></p>'
            f"<p>Concours national d'innovation en cybersécurité — ANC Djibouti</p>"
            f"<p>Prototype — version du {date.today():%d/%m/%Y}</p>"
            "<p><i>Toutes les données de démonstration sont SYNTHÉTIQUES (sociétés, domaines et comptes fictifs).</i></p></div>")


def find_chromium() -> str | None:
    for cand in [os.environ.get("CHROME_BIN"), shutil.which("chromium"), shutil.which("chromium-browser"),
                 shutil.which("google-chrome"), *sorted(glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome"))]:
        if cand and Path(cand).exists():
            return cand
    return None


def md_to_html_pandoc(paths: list[Path], title: str) -> str:
    parts = [cover_html(title)]
    for p in paths:
        body = subprocess.run(["pandoc", "-f", "gfm", "-t", "html", str(p)], capture_output=True,
                              text=True, check=True).stdout
        parts.append(f'<div class="doc">{body}</div>')
    return (f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f"<style>{CSS}</style></head><body>{''.join(parts)}</body></html>")


def render_weasyprint(doc_html: str, out: Path) -> None:
    from weasyprint import HTML  # type: ignore
    HTML(string=doc_html, base_url=str(ROOT)).write_pdf(out)


def render_chromium(doc_html: str, out: Path, chrome: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "doc.html"
        src.write_text(doc_html, encoding="utf-8")
        subprocess.run([chrome, "--headless", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={out}", src.as_uri()], check=True, capture_output=True, timeout=120)


# ---------------------------------------------------------------- reportlab fallback
def render_reportlab(paths: list[Path], title: str, out: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table,
                                    TableStyle)

    font, mono = "Helvetica", "Courier"
    dejavu = Path("/usr/share/fonts/truetype/dejavu")
    if (dejavu / "DejaVuSans.ttf").exists():
        pdfmetrics.registerFont(TTFont("DejaVu", str(dejavu / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(dejavu / "DejaVuSans-Bold.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVuMono", str(dejavu / "DejaVuSansMono.ttf")))
        from reportlab.pdfbase.pdfmetrics import registerFontFamily
        registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu", boldItalic="DejaVu-Bold")
        font, mono = "DejaVu", "DejaVuMono"
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontName=font, fontSize=9.5, leading=13)
    h = {1: ParagraphStyle("h1", parent=body, fontSize=16, leading=20, textColor=colors.HexColor("#1c4573"), spaceBefore=6, spaceAfter=6),
         2: ParagraphStyle("h2", parent=body, fontSize=13, leading=17, textColor=colors.HexColor("#1c4573"), spaceBefore=8, spaceAfter=4),
         3: ParagraphStyle("h3", parent=body, fontSize=11, leading=14, spaceBefore=6, spaceAfter=3)}
    cell = ParagraphStyle("c", parent=body, fontSize=7.5, leading=9.5)
    code = ParagraphStyle("code", parent=body, fontName=mono, fontSize=7.5, leading=9.5, backColor=colors.HexColor("#f4f4f4"))

    def inline(t: str) -> str:
        t = html.escape(t, quote=False)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"`([^`]+)`", rf'<font name="{mono}">\1</font>', t)
        t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", t)
        t = re.sub(r"(?<!\w)\*(.+?)\*(?!\w)", r"<i>\1</i>", t)
        return t

    story = [Spacer(1, 60 * mm), Paragraph("CargoTrust", ParagraphStyle("t", parent=h[1], fontSize=28, leading=34, alignment=1)),
             Paragraph(f"<b>{html.escape(title)}</b>", ParagraphStyle("s", parent=body, fontSize=13, leading=18, alignment=1)),
             Spacer(1, 8 * mm),
             Paragraph("Concours national d'innovation en cybersécurité — ANC Djibouti<br/>"
                       f"Prototype — version du {date.today():%d/%m/%Y}<br/><i>Données de démonstration SYNTHÉTIQUES.</i>",
                       ParagraphStyle("s2", parent=body, alignment=1)), PageBreak()]
    for p in paths:
        lines = p.read_text(encoding="utf-8").splitlines()
        i = 0
        while i < len(lines):
            ln = lines[i]
            if ln.startswith("```"):
                block = []
                i += 1
                while i < len(lines) and not lines[i].startswith("```"):
                    block.append(lines[i])
                    i += 1
                story.append(Preformatted("\n".join(block), code))
            elif ln.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
                rows = []
                while i < len(lines) and lines[i].startswith("|"):
                    if not re.match(r"^\|[\s:|-]+\|$", lines[i].strip()):
                        rows.append([Paragraph(inline(c.strip()), cell) for c in lines[i].strip().strip("|").split("|")])
                    i += 1
                ncol = max(len(r) for r in rows)
                rows = [r + [Paragraph("", cell)] * (ncol - len(r)) for r in rows]
                t = Table(rows, repeatRows=1, colWidths=[(A4[0] - 32 * mm) / ncol] * ncol)
                t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                                       ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                                       ("VALIGN", (0, 0), (-1, -1), "TOP")]))
                story.append(t)
                continue
            elif m := re.match(r"^(#{1,3})\s+(.*)", ln):
                story.append(Paragraph(inline(m.group(2)), h[len(m.group(1))]))
            elif re.match(r"^\s*[-*]\s+", ln):
                story.append(Paragraph("• " + inline(re.sub(r"^\s*[-*]\s+", "", ln)), ParagraphStyle("li", parent=body, leftIndent=10)))
            elif re.match(r"^\s*\d+\.\s+", ln):
                story.append(Paragraph(inline(ln.strip()), ParagraphStyle("ol", parent=body, leftIndent=10)))
            elif ln.startswith(">"):
                story.append(Paragraph(inline(ln.lstrip("> ")), ParagraphStyle("q", parent=body, leftIndent=8, backColor=colors.HexColor("#fff6ec"))))
            elif ln.strip() in ("", "---"):
                story.append(Spacer(1, 4))
            else:
                story.append(Paragraph(inline(ln), body))
            i += 1
        story.append(PageBreak())
    SimpleDocTemplate(str(out), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm,
                      bottomMargin=16 * mm, title=f"CargoTrust — {title}", author="CargoTrust").build(story)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--engine", choices=["auto", "weasyprint", "chromium", "reportlab"], default="auto")
    args = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    engine = args.engine
    chrome = find_chromium()
    if engine == "auto":
        try:
            import weasyprint  # type: ignore  # noqa: F401
            has_weasy = True
        except Exception:
            has_weasy = False
        has_pandoc = shutil.which("pandoc") is not None
        engine = ("weasyprint" if has_pandoc and has_weasy else
                  "chromium" if has_pandoc and chrome else "reportlab")
    print(f"Moteur PDF : {engine}")
    ok = True
    for name, title, files in BUNDLES:
        paths = [ROOT / f for f in files if (ROOT / f).exists()]
        if not paths:
            print(f"  ! {name} : sources absentes, ignoré")
            continue
        out = OUT / name
        try:
            if engine == "reportlab":
                render_reportlab(paths, title, out)
            else:
                doc_html = md_to_html_pandoc(paths, title)
                if engine == "weasyprint":
                    render_weasyprint(doc_html, out)
                else:
                    render_chromium(doc_html, out, chrome)
        except Exception as exc:  # degrade gracefully to the pure-Python engine
            print(f"  ! {name} : échec du moteur {engine} ({exc}) -> repli reportlab")
            render_reportlab(paths, title, out)
        size = out.stat().st_size
        flag = "OK" if size < MAX_BYTES else "TROP GROS"
        ok &= size < MAX_BYTES
        print(f"  {flag}  {out.relative_to(ROOT)}  ({size / 1024:.0f} Ko)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
