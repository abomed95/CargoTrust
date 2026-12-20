"""ISO 6346 container number validation (owner code + category + serial + check digit)."""

from __future__ import annotations

import re

from cargotrust.findings import Finding

LETTER_VALUES = {
    "A": 10, "B": 12, "C": 13, "D": 14, "E": 15, "F": 16, "G": 17, "H": 18, "I": 19,
    "J": 20, "K": 21, "L": 23, "M": 24, "N": 25, "O": 26, "P": 27, "Q": 28, "R": 29,
    "S": 30, "T": 31, "U": 32, "V": 34, "W": 35, "X": 36, "Y": 37, "Z": 38,
}

FORMAT_RE = re.compile(r"^[A-Z]{3}[UJZ]\d{7}$")
# In free text: allow spaces/dashes between the parts (e.g. "CSQU 305438-3").
SEARCH_RE = re.compile(r"\b([A-Z]{3}[UJZ])[\s-]?(\d{6})[\s-]?(\d)\b")


def normalize(code: str) -> str:
    return re.sub(r"[\s-]", "", code.upper())


def compute_check_digit(first10: str) -> int:
    """Check digit for the first 10 characters (4 letters + 6 digits)."""
    first10 = normalize(first10)
    if not re.fullmatch(r"[A-Z]{4}\d{6}", first10):
        raise ValueError(f"invalid ISO 6346 prefix: {first10!r}")
    total = 0
    for i, ch in enumerate(first10):
        value = LETTER_VALUES[ch] if ch.isalpha() else int(ch)
        total += value * (2**i)
    return (total % 11) % 10  # a remainder of 10 becomes 0


def is_valid(code: str) -> bool:
    code = normalize(code)
    if not FORMAT_RE.fullmatch(code):
        return False
    return compute_check_digit(code[:10]) == int(code[10])


def make_valid(owner_and_category: str, serial: int) -> str:
    """Build a valid container number, e.g. make_valid('CTXU', 123456)."""
    prefix = f"{owner_and_category.upper()}{serial:06d}"
    return prefix + str(compute_check_digit(prefix))


def find_containers(text: str) -> list[str]:
    seen: list[str] = []
    for m in SEARCH_RE.finditer(text or ""):
        code = "".join(m.groups())
        if code not in seen:
            seen.append(code)
    return seen


def check(containers: list[str]) -> list[Finding]:
    findings = []
    for code in containers:
        code = normalize(code)
        if not FORMAT_RE.fullmatch(code):
            findings.append(Finding(
                "ISO6346_BAD_FORMAT", "validators", "medium",
                f"Le numéro de conteneur « {code} » ne respecte pas le format ISO 6346.",
                {"container": code},
            ))
            continue
        expected = compute_check_digit(code[:10])
        if expected != int(code[10]):
            findings.append(Finding(
                "ISO6346_BAD_CHECK_DIGIT", "validators", "high",
                f"Clé de contrôle invalide pour le conteneur {code} : "
                f"la clé attendue est {expected}, le document indique {code[10]}.",
                {"container": code, "expected_check_digit": expected, "found": int(code[10])},
                "Vérifiez le numéro de conteneur auprès de l'armateur ou du terminal "
                "avant toute opération : un numéro invalide n'existe pas physiquement.",
            ))
    return findings
