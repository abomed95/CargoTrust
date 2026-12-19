"""Weighted, explainable aggregation of findings into a 0-100 score and a risk level."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from cargotrust.findings import SEVERITIES, Finding

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "scoring.yaml"
LEVEL_FR = {"low": "faible", "medium": "moyen", "high": "élevé"}


def load_config(path: str | Path | None = None) -> dict:
    with open(path or DEFAULT_CONFIG, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


@dataclass
class ScoreResult:
    score: float
    level: str  # low | medium | high
    contributions: list[dict]

    @property
    def level_fr(self) -> str:
        return LEVEL_FR[self.level]


def finding_probability(f: Finding, cfg: dict) -> float:
    pts = cfg.get("code_points", {}).get(f.code, cfg["severity_points"][f.severity])
    weight = cfg.get("category_weights", {}).get(f.category, 1.0)
    return max(0.0, min(0.95, pts * weight / 100.0))


def level_for(score: float, cfg: dict) -> str:
    th = cfg["thresholds"]
    if score >= th["high"]:
        return "high"
    if score >= th["medium"]:
        return "medium"
    return "low"


def score(findings: list[Finding], cfg: dict | None = None) -> ScoreResult:
    cfg = cfg or load_config()
    remaining = 1.0
    contributions = []
    ordered = sorted(findings, key=lambda f: -SEVERITIES.index(f.severity))
    for f in ordered:
        p = finding_probability(f, cfg)
        if p <= 0:
            continue
        gain = remaining * p * 100
        remaining *= 1 - p
        contributions.append({"code": f.code, "severity": f.severity, "category": f.category,
                              "probability": round(p, 3), "points_added": round(gain, 1)})
    total = round((1 - remaining) * 100, 1)
    return ScoreResult(total, level_for(total, cfg), contributions)
