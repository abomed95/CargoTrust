"""Bank account validation: IBAN modulo 97 when present, else a normalized fingerprint."""

from __future__ import annotations

import hashlib
import re

from cargotrust.findings import Finding

# Expected IBAN lengths for the countries most relevant to the Djibouti corridor.
IBAN_LENGTHS = {
    "DJ": 27, "FR": 27, "AE": 23, "SA": 24, "EG": 29, "DE": 22, "BE": 16, "CH": 21,
    "GB": 22, "IT": 27, "ES": 24, "NL": 18, "TR": 26, "MA": 28, "TN": 24, "QA": 29,
}

IBAN_SEARCH_RE = re.compile(r"\b([A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,4})?)\b")


def normalize(account: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (account or "").upper())


def iban_checksum_ok(iban: str) -> bool:
    iban = normalize(iban)
    if len(iban) < 15 or not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]+", iban):
        return False
    rearranged = iban[4:] + iban[:4]
    digits = "".join(str(int(c, 36)) for c in rearranged)
    return int(digits) % 97 == 1


def iban_is_valid(iban: str) -> bool:
    iban = normalize(iban)
    expected = IBAN_LENGTHS.get(iban[:2])
    if expected is not None and len(iban) != expected:
        return False
    return iban_checksum_ok(iban)


def make_iban(country: str, bban: str) -> str:
    """Compute the two IBAN check digits for a (fictitious) BBAN."""
    bban = normalize(bban)
    rearranged = bban + country.upper() + "00"
    digits = "".join(str(int(c, 36)) for c in rearranged)
    check = 98 - int(digits) % 97
    return f"{country.upper()}{check:02d}{bban}"


def fingerprint(account: str) -> str:
    """Stable fingerprint used by the supplier registry (no clear-text storage needed)."""
    return hashlib.sha256(normalize(account).encode()).hexdigest()[:16]


def mask(account: str) -> str:
    acc = normalize(account)
    if len(acc) <= 6:
        return "…" + acc[-2:]
    return f"{acc[:4]}…{acc[-4:]}"


def looks_like_iban(account: str) -> bool:
    return bool(re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", normalize(account)))


def find_ibans(text: str) -> list[str]:
    out: list[str] = []
    for m in IBAN_SEARCH_RE.finditer((text or "").upper()):
        cand = normalize(m.group(1))
        if cand[:2] in IBAN_LENGTHS and cand not in out:
            # Trim greedy matches to the expected country length.
            cand = cand[: IBAN_LENGTHS[cand[:2]]]
            out.append(cand)
    return out


def check(accounts: list[str]) -> list[Finding]:
    findings = []
    for acc in accounts:
        if looks_like_iban(acc) and not iban_is_valid(acc):
            findings.append(Finding(
                "IBAN_INVALID", "validators", "high",
                f"L'IBAN {mask(acc)} ne passe pas le contrôle modulo 97 (ou sa longueur est "
                "incorrecte pour le pays).",
                {"iban_masked": mask(acc), "length": len(normalize(acc))},
                "Ne payez pas : un IBAN invalide signale une erreur de saisie ou une falsification.",
            ))
    return findings
