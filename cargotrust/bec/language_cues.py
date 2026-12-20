"""French/English social-engineering cues typical of BEC and CEO fraud."""

from __future__ import annotations

import re

from cargotrust.findings import Finding

CUES = {
    "urgence": [
        r"\burgent\w*", r"imm[ée]diat\w*", r"aujourd'hui m[êe]me", r"d[èe]s que possible",
        r"dans les plus brefs d[ée]lais", r"avant (?:ce soir|\d{1,2} ?h)", r"sans d[ée]lai",
        r"\basap\b", r"\bimmediately\b", r"as soon as possible", r"\btoday\b", r"without delay",
        r"by end of (?:day|today)", r"p[ée]nalit[ée]s? de retard", r"blocage (?:du|de la) (?:conteneur|marchandise)",
    ],
    "nouveau_compte": [
        r"nouv\w+ (?:compte|rib|iban|coordonn[ée]es bancaires|banque)",
        r"changement (?:de|d'|du) (?:compte|banque|rib|coordonn[ée]es)",
        r"coordonn[ée]es bancaires (?:ont chang[ée]|mises? [àa] jour|modifi[ée]es)",
        r"new (?:bank )?(?:account|banking details|bank details|iban)",
        r"updated (?:bank|banking|payment) (?:details|information)", r"change of bank",
        r"(?:ancien|old|previous) (?:compte|account) (?:n'est plus|is no longer|est bloqu|is blocked|is under audit)",
    ],
    "confidentialite": [
        r"\bconfidentiel\w*", r"ne (?:pas )?en parler", r"en toute discr[ée]tion", r"\bdiscr[èe]t\w*",
        r"\bconfidential\w*", r"do not (?:discuss|share|mention)", r"keep (?:this|it) between us",
    ],
    "contournement": [
        r"exceptionnellement", r"sans passer par", r"ne (?:pas )?(?:appeler|rappeler|t[ée]l[ée]phoner)",
        r"pas joignable", r"injoignable", r"par (?:e-?mail|courriel) uniquement",
        r"proc[ée]dure (?:habituelle|normale) ne", r"exceptionally", r"do not call",
        r"(?:cannot|can't|unable to) (?:be reached|take calls)", r"outside the (?:usual|normal) (?:process|procedure)",
        r"skip the usual",
    ],
    "autorite": [
        r"directeur g[ée]n[ée]ral", r"\bpr[ée]sident\b", r"\bPDG\b", r"\bCEO\b", r"managing director",
        r"(?:de la part|on behalf) (?:du|of the) (?:directeur|director|DG|CEO)",
    ],
}
LABEL_FR = {
    "urgence": "urgence / pression temporelle",
    "nouveau_compte": "changement de coordonnées bancaires",
    "confidentialite": "demande de confidentialité",
    "contournement": "contournement de la procédure habituelle",
    "autorite": "invocation d'une autorité (direction)",
}
SEVERITY = {"urgence": "low", "nouveau_compte": "medium", "confidentialite": "medium",
            "contournement": "medium", "autorite": "low"}


def detect(text: str) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {}
    for cat, patterns in CUES.items():
        for pat in patterns:
            for m in re.finditer(pat, text or "", re.IGNORECASE):
                hits.setdefault(cat, [])
                snippet = m.group(0)
                if snippet.lower() not in [h.lower() for h in hits[cat]]:
                    hits[cat].append(snippet)
    return hits


def check(text: str, source: str = "l'e-mail") -> list[Finding]:
    hits = detect(text)
    findings = [
        Finding(
            f"LANG_{cat.upper()}", "language", SEVERITY[cat],
            f"Indice de langage dans {source} : {LABEL_FR[cat]} "
            f"(« {' », « '.join(words[:3])} »).",
            {"source": source, "category": cat, "matches": words[:10]},
        )
        for cat, words in hits.items()
    ]
    pressure = {"urgence", "confidentialite", "contournement", "autorite"} & hits.keys()
    if "nouveau_compte" in hits and pressure:
        findings.append(Finding(
            "LANG_BEC_PATTERN", "language", "high",
            f"Schéma typique de fraude au virement dans {source} : changement de compte "
            f"bancaire associé à {', '.join(LABEL_FR[c] for c in sorted(pressure))}.",
            {"source": source, "categories": sorted(hits)},
            "Appliquez la règle des « quatre yeux » et un rappel téléphonique sur un numéro connu.",
        ))
    return findings
