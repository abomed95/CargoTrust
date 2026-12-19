"""Metadata consistency: editing tools, date anomalies, Creator/Producer mismatch."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import yaml

from cargotrust.findings import Finding
from cargotrust.pdfmodel import PdfModel

CONFIG = Path(__file__).resolve().parent.parent / "config" / "suspicious_tools.yaml"


@lru_cache(maxsize=1)
def _tools() -> dict:
    with open(CONFIG, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def parse_pdf_date(value: str | None) -> datetime | None:
    if not value:
        return None
    m = re.match(r"D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?([Zz+\-])?(\d{2})?'?(\d{2})?", value)
    if not m:
        return None
    y, mo, d, h, mi, s, sign, oh, om = m.groups()
    try:
        dt = datetime(int(y), int(mo or 1), int(d or 1), int(h or 0), int(mi or 0), int(s or 0))
    except ValueError:
        return None
    if sign in ("+", "-") and oh:
        offset = timedelta(hours=int(oh), minutes=int(om or 0))
        tz = timezone(offset if sign == "+" else -offset)
    else:
        tz = timezone.utc
    return dt.replace(tzinfo=tz)


def check(model: PdfModel, now: datetime | None = None) -> list[Finding]:
    findings: list[Finding] = []
    meta = model.metadata or {}
    producer = (meta.get("producer") or "").strip()
    creator = (meta.get("creator") or "").strip()
    tools = _tools()
    if not producer and not creator:
        findings.append(Finding(
            "META_MISSING", "forensics", "info",
            "Aucune métadonnée Producer/Creator : l'origine logicielle du PDF est inconnue "
            "(fréquent après nettoyage ou reconversion).",
            {},
        ))
    for field_name, value in (("Producer", producer), ("Creator", creator)):
        low = value.lower()
        hit = next((t for t in tools["editors"] if t in low), None)
        if hit:
            findings.append(Finding(
                "META_EDITOR_TOOL", "forensics", "medium",
                f"Le champ {field_name} indique un logiciel d'édition ou de retouche "
                f"(« {value} »). Un document émis par un système métier n'est normalement "
                "pas repassé dans ce type d'outil.",
                {"field": field_name, "value": value, "matched": hit},
            ))
            break
    created = parse_pdf_date(meta.get("creationDate"))
    modified = parse_pdf_date(meta.get("modDate"))
    if created and modified:
        delta = modified - created
        if delta > timedelta(minutes=5):
            sev = "medium" if delta > timedelta(days=1) else "low"
            findings.append(Finding(
                "META_MODIFIED_AFTER_CREATION", "forensics", sev,
                f"Le PDF a été modifié {_human(delta)} après sa création "
                f"(création {created:%d/%m/%Y %H:%M}, modification {modified:%d/%m/%Y %H:%M}).",
                {"creation": meta.get("creationDate"), "modification": meta.get("modDate"),
                 "delta_hours": round(delta.total_seconds() / 3600, 2)},
            ))
        elif delta < timedelta(minutes=-5):
            findings.append(Finding(
                "META_DATES_INVERTED", "forensics", "medium",
                "La date de modification est antérieure à la date de création : métadonnées "
                "incohérentes, probablement réécrites.",
                {"creation": meta.get("creationDate"), "modification": meta.get("modDate")},
            ))
    now = now or datetime.now(timezone.utc)
    for label, dt in (("création", created), ("modification", modified)):
        if dt and dt > now + timedelta(days=1):
            findings.append(Finding(
                "META_FUTURE_DATE", "forensics", "medium",
                f"Date de {label} dans le futur ({dt:%d/%m/%Y}) : métadonnées falsifiées ou horloge erronée.",
                {"date": dt.isoformat()},
            ))
    return findings


def _human(delta: timedelta) -> str:
    hours = delta.total_seconds() / 3600
    if hours < 1:
        return f"{int(delta.total_seconds() // 60)} min"
    if hours < 48:
        return f"{hours:.0f} h"
    return f"{hours / 24:.0f} jours"
