"""IMO ship identification number validation (7 digits, weighted check digit)."""

from __future__ import annotations

import re

from cargotrust.findings import Finding

SEARCH_RE = re.compile(r"\bIMO[\s:°n.No]*?(\d{7})\b", re.IGNORECASE)


def compute_check_digit(first6: str) -> int:
    if not re.fullmatch(r"\d{6}", first6):
        raise ValueError(f"invalid IMO prefix: {first6!r}")
    total = sum(int(d) * w for d, w in zip(first6, (7, 6, 5, 4, 3, 2)))
    return total % 10


def is_valid(number: str) -> bool:
    digits = re.sub(r"\D", "", number)
    return len(digits) == 7 and compute_check_digit(digits[:6]) == int(digits[6])


def make_valid(first6: int) -> str:
    prefix = f"{first6:06d}"
    return prefix + str(compute_check_digit(prefix))


def find_imos(text: str) -> list[str]:
    out: list[str] = []
    for m in SEARCH_RE.finditer(text or ""):
        if m.group(1) not in out:
            out.append(m.group(1))
    return out


def check(imos: list[str]) -> list[Finding]:
    findings = []
    for number in imos:
        if not is_valid(number):
            expected = compute_check_digit(number[:6]) if re.fullmatch(r"\d{7}", number) else None
            findings.append(Finding(
                "IMO_BAD_CHECK_DIGIT", "validators", "high",
                f"Numéro IMO {number} invalide (clé attendue : {expected}).",
                {"imo": number, "expected_check_digit": expected},
                "Contrôlez l'identité du navire (numéro IMO) dans une base maritime de référence.",
            ))
    return findings
