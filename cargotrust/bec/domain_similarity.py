"""Look-alike domains: edit distance, homoglyphs and punycode/IDN (rapidfuzz)."""

from __future__ import annotations

from rapidfuzz.distance import Levenshtein

from cargotrust.findings import Finding

CONFUSABLES = {
    # Cyrillic / Greek letters that look Latin
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i",
    "ј": "j", "ѕ": "s", "ԁ": "d", "ɡ": "g", "һ": "h", "ӏ": "l", "ο": "o", "ν": "v",
    "α": "a", "ε": "e", "κ": "k", "τ": "t", "ι": "i", "ρ": "p",
    # Digits used as letters
    "0": "o", "1": "l", "3": "e", "5": "s", "|": "l", "i": "l",
}
MULTI = [("rn", "m"), ("vv", "w"), ("cl", "d"), ("nn", "m")]


def to_unicode(domain: str) -> str:
    domain = domain.lower().strip().rstrip(".")
    try:
        return domain.encode("ascii").decode("idna") if "xn--" in domain else domain
    except Exception:
        return domain


def skeleton(domain: str) -> str:
    d = to_unicode(domain)
    d = "".join(CONFUSABLES.get(ch, ch) for ch in d)
    for a, b in MULTI:
        d = d.replace(a, b)
    return d.replace("-", "")


def _label(domain: str) -> str:
    parts = domain.split(".")
    return ".".join(parts[:-1]) if len(parts) > 1 else domain


def compare(sender: str, known: str) -> dict | None:
    s_u, k_u = to_unicode(sender), to_unicode(known)
    if s_u == k_u:
        return None
    reasons = []
    if skeleton(s_u) == skeleton(k_u):
        reasons.append("homoglyphe")
    dist = Levenshtein.distance(s_u, k_u)
    if dist <= 2:
        reasons.append(f"distance d'édition {dist}")
    if _label(s_u) == _label(k_u):
        reasons.append("même nom, extension différente")
    elif Levenshtein.distance(_label(s_u), _label(k_u)) <= 1 and "distance d'édition" not in " ".join(reasons):
        reasons.append("nom quasi identique")
    if not reasons:
        return None
    return {"sender": sender, "sender_unicode": s_u, "known": known, "distance": dist,
            "reasons": reasons}


def check(sender_domain: str | None, known_domains: dict[str, str]) -> list[Finding]:
    if not sender_domain:
        return []
    sender_domain = sender_domain.lower()
    findings: list[Finding] = []
    if "xn--" in sender_domain:
        findings.append(Finding(
            "DOMAIN_PUNYCODE", "bec", "medium",
            f"Le domaine {sender_domain} est un nom internationalisé (punycode), affiché "
            f"« {to_unicode(sender_domain)} » : technique fréquente d'usurpation visuelle.",
            {"domain": sender_domain, "unicode": to_unicode(sender_domain)},
        ))
    if sender_domain in known_domains:
        return findings
    for known, supplier in known_domains.items():
        match = compare(sender_domain, known)
        if match:
            findings.append(Finding(
                "DOMAIN_LOOKALIKE", "bec", "critical",
                f"Le domaine expéditeur « {sender_domain} » imite le domaine connu "
                f"« {known} » de {supplier} ({', '.join(match['reasons'])}).",
                {**match, "supplier": supplier},
                "Ne répondez pas à cet e-mail et ne payez pas : contactez le fournisseur sur "
                "ses coordonnées connues et signalez la tentative à votre équipe sécurité.",
            ))
            break
    return findings
