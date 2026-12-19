"""Bill of lading number format check, configurable per carrier prefix (YAML)."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

from cargotrust.findings import Finding

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "bl_formats.yaml"


@lru_cache(maxsize=8)
def load_formats(path: str | None = None) -> dict:
    with open(path or DEFAULT_CONFIG, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def check(bl_number: str | None, config_path: str | None = None) -> list[Finding]:
    if not bl_number:
        return []
    cfg = load_formats(config_path)
    bl = bl_number.strip().upper()
    prefix = bl[:4]
    pattern = cfg.get("carriers", {}).get(prefix)
    if pattern:
        if not re.fullmatch(pattern, bl):
            return [Finding(
                "BL_BAD_FORMAT", "validators", "medium",
                f"Le numéro de connaissement {bl} ne respecte pas le format connu du "
                f"transporteur {prefix}.",
                {"bl_number": bl, "expected_pattern": pattern},
                "Vérifiez le connaissement sur le portail du transporteur.",
            )]
        return []
    if not re.fullmatch(cfg.get("generic", r"^[A-Z0-9]{8,16}$"), bl):
        return [Finding(
            "BL_BAD_FORMAT", "validators", "low",
            f"Le numéro de connaissement {bl} a un format inhabituel (transporteur non répertorié).",
            {"bl_number": bl},
        )]
    return [Finding(
        "BL_UNKNOWN_CARRIER", "validators", "info",
        f"Préfixe transporteur {prefix} non répertorié : format du B/L non vérifiable.",
        {"bl_number": bl},
    )]
