"""Data model shared by every check: a finding = severity + French message + evidence."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

SEVERITIES = ("info", "low", "medium", "high", "critical")
SEVERITY_FR = {
    "info": "information",
    "low": "faible",
    "medium": "moyenne",
    "high": "élevée",
    "critical": "critique",
}


@dataclass
class Finding:
    code: str  # stable identifier, e.g. "ISO6346_BAD_CHECK_DIGIT"
    category: str  # validators | forensics | bec | email | language | extraction
    severity: str  # one of SEVERITIES
    message: str  # French, human readable
    evidence: dict[str, Any] = field(default_factory=dict)
    recommendation: str | None = None  # French, optional

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"unknown severity {self.severity!r}")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
