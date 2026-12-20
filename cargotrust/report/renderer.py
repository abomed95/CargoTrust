"""Render a Report as JSON, French plain text, or standalone HTML."""

from __future__ import annotations

import json
from html import escape

from cargotrust.findings import SEVERITY_FR

DOC_TYPE_FR = {"invoice": "facture", "bill_of_lading": "connaissement (B/L)", "vgm": "déclaration VGM",
               "delivery_order": "bon à délivrer (e-DO)", "unknown": "type non reconnu"}
LEVEL_COLOR = {"low": "#2e7d32", "medium": "#ef6c00", "high": "#c62828"}
SEV_COLOR = {"info": "#607d8b", "low": "#2e7d32", "medium": "#ef6c00", "high": "#c62828",
             "critical": "#6a1b9a"}


def to_json(report, indent: int = 2) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=indent, default=str)


def to_text(report) -> str:
    out = []
    out.append("=" * 72)
    out.append(f"CargoTrust {report.version} — rapport de pré-contrôle")
    out.append("=" * 72)
    out.append(f"Document : {report.file}")
    if report.eml:
        out.append(f"E-mail   : {report.eml}")
    out.append(f"Type     : {DOC_TYPE_FR.get(report.doc_type, report.doc_type)}")
    out.append(f"RISQUE   : {report.level_fr.upper()}  (score {report.score:.0f}/100)")
    out.append("")
    out.append(report.summary)
    out.append("")
    if report.findings:
        out.append("Constats :")
        for i, f in enumerate(report.findings, 1):
            out.append(f"  {i}. [{SEVERITY_FR[f.severity]}] {f.message}")
            ev = {k: v for k, v in f.evidence.items() if v not in (None, [], {}, "")}
            if ev:
                out.append(f"     preuve : {json.dumps(ev, ensure_ascii=False, default=str)[:300]}")
    out.append("")
    out.append("Recommandations :")
    for r in report.recommendations:
        out.append(f"  - {r}")
    if report.limitations:
        out.append("")
        out.append("Limites de cette analyse :")
        for lim in report.limitations:
            out.append(f"  - {lim}")
    if report.llm_summary:
        out.append("")
        out.append("Reformulation (LLM, optionnelle) :")
        out.append("  " + report.llm_summary)
    out.append("")
    out.append(f"{len(report.checks_run)} contrôles effectués en {report.elapsed_ms} ms. "
               "CargoTrust ne certifie jamais qu'un document est authentique.")
    return "\n".join(out)


def gauge_svg(score: float, level: str, size: int = 220) -> str:
    """Half-circle gauge as inline SVG (no JS dependency)."""
    import math
    angle = math.pi * (1 - min(max(score, 0), 100) / 100)
    r, cx, cy = 90, 110, 110
    x, y = cx + r * math.cos(angle), cy - r * math.sin(angle)
    large = 0
    color = LEVEL_COLOR[level]
    return (
        f'<svg width="{size}" height="{size * 0.62:.0f}" viewBox="0 0 220 135" role="img" '
        f'aria-label="Score de risque {score:.0f} sur 100">'
        f'<path d="M20 110 A90 90 0 0 1 200 110" fill="none" stroke="#e0e0e0" stroke-width="18"/>'
        f'<path d="M20 110 A90 90 0 {large} 1 {x:.1f} {y:.1f}" fill="none" stroke="{color}" '
        f'stroke-width="18"/>'
        f'<text x="110" y="100" text-anchor="middle" font-size="34" font-family="sans-serif" '
        f'fill="{color}" font-weight="bold">{score:.0f}</text>'
        f'<text x="110" y="128" text-anchor="middle" font-size="14" font-family="sans-serif" '
        f'fill="#333">/100</text></svg>'
    )


def to_html(report) -> str:
    rows = []
    for f in report.findings:
        ev = "<br>".join(f"<b>{escape(str(k))}</b> : {escape(str(v))[:200]}"
                         for k, v in f.evidence.items() if v not in (None, [], {}, ""))
        rows.append(
            f'<tr><td><span class="sev" style="background:{SEV_COLOR[f.severity]}">'
            f'{SEVERITY_FR[f.severity]}</span></td><td>{escape(f.message)}</td>'
            f'<td class="ev">{ev}</td></tr>')
    recs = "".join(f"<li>{escape(r)}</li>" for r in report.recommendations)
    lims = "".join(f"<li>{escape(x)}</li>" for x in report.limitations)
    findings_html = ("<table><thead><tr><th>Gravité</th><th>Constat</th><th>Preuve</th></tr></thead>"
                     f"<tbody>{''.join(rows)}</tbody></table>") if rows else "<p>Aucun constat.</p>"
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>CargoTrust — {escape(report.file)}</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:1000px;margin:2em auto;color:#222;padding:0 1em}}
h1{{font-size:1.4em}} .level{{font-size:1.3em;font-weight:bold;color:{LEVEL_COLOR[report.level]}}}
table{{border-collapse:collapse;width:100%}} td,th{{border:1px solid #ddd;padding:6px;vertical-align:top;font-size:.92em}}
th{{background:#f5f5f5}} .sev{{color:#fff;padding:2px 6px;border-radius:4px;font-size:.85em;white-space:nowrap}}
.ev{{font-family:monospace;font-size:.8em;color:#444}} .note{{color:#666;font-size:.85em}}
</style></head><body>
<h1>CargoTrust — rapport de pré-contrôle</h1>
<p><b>Document :</b> {escape(report.file)}{'<br><b>E-mail :</b> ' + escape(report.eml) if report.eml else ''}
<br><b>Type :</b> {escape(DOC_TYPE_FR.get(report.doc_type, report.doc_type))}</p>
{gauge_svg(report.score, report.level)}
<p class="level">Risque {escape(report.level_fr)}</p>
<p>{escape(report.summary)}</p>
<h2>Constats</h2>{findings_html}
<h2>Recommandations</h2><ul>{recs}</ul>
{'<h2>Limites de cette analyse</h2><ul>' + lims + '</ul>' if lims else ''}
<p class="note">{len(report.checks_run)} contrôles effectués en {report.elapsed_ms} ms — CargoTrust {escape(report.version)}.
CargoTrust est un pré-contrôle complémentaire : il ne certifie jamais qu'un document est authentique.</p>
</body></html>"""
