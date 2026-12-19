"""OPTIONAL LLM layer: rephrase the French explanation of a report for a non-technical reader.

CargoTrust works entirely without it. It is used only when ANTHROPIC_API_KEY is set and the
`anthropic` package is installed. The score, the level and the findings are NEVER produced by
the LLM: it only receives the already computed report (IBANs are masked) and rewrites it.
"""

from __future__ import annotations

import os

DEFAULT_MODEL = "claude-opus-5-5"
SYSTEM = (
    "Tu reformules en français simple un rapport de pré-contrôle anti-fraude destiné à un "
    "comptable ou un agent de transit à Djibouti. Règles : n'invente aucun fait, ne change ni "
    "le niveau de risque ni le score, n'affirme jamais qu'un document est authentique, "
    "termine par l'action concrète recommandée. 5 phrases maximum."
)


def available() -> bool:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def _report_digest(report) -> str:
    lines = [f"Niveau de risque : {report.level_fr} (score {report.score:.0f}/100)",
             f"Type de document : {report.doc_type}", "Constats :"]
    lines += [f"- [{f.severity}] {f.message}" for f in report.findings if f.severity != "info"] or ["- aucun"]
    lines.append("Recommandations : " + " | ".join(report.recommendations))
    return "\n".join(lines)


def rephrase(report, timeout: float = 30.0) -> str | None:
    """Return a rephrased summary, or None if the LLM is unavailable or fails (never raises)."""
    if not available():
        return None
    import anthropic

    client = anthropic.Anthropic(timeout=timeout, max_retries=1)
    try:
        response = client.beta.messages.create(
            model=os.environ.get("CARGOTRUST_LLM_MODEL", DEFAULT_MODEL),
            max_tokens=2000,
            system=SYSTEM,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": _report_digest(report)}],
        )
    except anthropic.APIConnectionError:
        return None  # offline: the product keeps working
    except anthropic.APIStatusError:
        return None
    except Exception:
        return None
    if response.stop_reason == "refusal":
        return None
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    return text or None
