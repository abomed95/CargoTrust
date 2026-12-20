"""Load a PDF once (bytes + PyMuPDF + draw order) and share it between all modules."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)


@dataclass
class Char:
    c: str
    bbox: tuple[float, float, float, float]
    origin: tuple[float, float]


@dataclass
class Span:
    page: int
    text: str
    font: str
    size: float
    color: tuple
    seqno: int
    bbox: tuple[float, float, float, float]
    chars: list[Char]
    invisible: bool  # render mode 3 (invisible) or fully transparent

    @property
    def base_font(self) -> str:
        # Remove subset prefix "ABCDEF+" and style suffixes for family comparison.
        name = self.font.split("+", 1)[-1]
        return name


@dataclass
class FilledRect:
    page: int
    rect: tuple[float, float, float, float]
    fill: tuple
    seqno: int

    @property
    def is_white(self) -> bool:
        return self.fill is not None and len(self.fill) >= 3 and min(self.fill[:3]) >= 0.97


@dataclass
class PageInfo:
    number: int
    width: float
    height: float
    spans: list[Span] = field(default_factory=list)
    rects: list[FilledRect] = field(default_factory=list)
    image_count: int = 0
    image_coverage: float = 0.0  # fraction of page area covered by images
    max_seqno: int = 0


@dataclass
class PdfModel:
    path: str
    raw: bytes
    pages: list[PageInfo]
    metadata: dict
    page_count: int
    error: str | None = None


def _is_invisible(span: dict) -> bool:
    if span.get("type") == 3:
        return True
    opacity = span.get("opacity", 1.0)
    return opacity is not None and opacity < 0.05


def load(path: str | Path) -> PdfModel:
    raw = Path(path).read_bytes()
    return load_bytes(raw, str(path))


def load_bytes(raw: bytes, name: str = "<memory>") -> PdfModel:
    try:
        doc = pymupdf.open(stream=io.BytesIO(raw), filetype="pdf")
    except Exception as exc:  # corrupted or not a PDF
        return PdfModel(name, raw, [], {}, 0, error=f"PDF illisible : {exc}")
    pages: list[PageInfo] = []
    for pno, page in enumerate(doc):
        info = PageInfo(pno, page.rect.width, page.rect.height)
        try:
            for s in page.get_texttrace():
                chars = [Char(chr(ch[0]), tuple(ch[3]), tuple(ch[2])) for ch in s["chars"]]
                text = "".join(ch.c for ch in chars)
                info.spans.append(Span(pno, text, s.get("font", ""), float(s.get("size", 0)),
                                       tuple(s.get("color") or ()), int(s.get("seqno", 0)),
                                       tuple(s["bbox"]), chars, _is_invisible(s)))
        except Exception:
            pass
        try:
            for d in page.get_drawings():
                if d.get("fill") is not None and "f" in (d.get("type") or ""):
                    r = d["rect"]
                    info.rects.append(FilledRect(pno, (r.x0, r.y0, r.x1, r.y1),
                                                 tuple(d["fill"]), int(d.get("seqno", 0))))
        except Exception:
            pass
        area = max(page.rect.width * page.rect.height, 1)
        covered = 0.0
        for img in page.get_images(full=True):
            info.image_count += 1
            try:
                for r in page.get_image_rects(img[0]):
                    covered += abs(r.width * r.height)
            except Exception:
                pass
        info.image_coverage = min(covered / area, 1.0)
        seqs = [s.seqno for s in info.spans] + [r.seqno for r in info.rects]
        info.max_seqno = max(seqs) if seqs else 0
        pages.append(info)
    meta = dict(doc.metadata or {})
    count = doc.page_count
    doc.close()
    return PdfModel(name, raw, pages, meta, count)


def _inside(pt: tuple[float, float], rect: tuple[float, float, float, float], pad: float = 0.5) -> bool:
    x, y = pt
    return rect[0] - pad <= x <= rect[2] + pad and rect[1] - pad <= y <= rect[3] + pad


def char_center(ch: Char) -> tuple[float, float]:
    x0, y0, x1, y1 = ch.bbox
    return ((x0 + x1) / 2, (y0 + y1) / 2)


def covered_chars(page: PageInfo, span: Span) -> list[int]:
    """Indexes of chars of `span` hidden by an opaque white rectangle drawn after it."""
    hidden = []
    later = [r for r in page.rects if r.is_white and r.seqno > span.seqno]
    if not later:
        return hidden
    for i, ch in enumerate(span.chars):
        if ch.c.isspace():
            continue
        center = char_center(ch)
        if any(_inside(center, r.rect) for r in later):
            hidden.append(i)
    return hidden
