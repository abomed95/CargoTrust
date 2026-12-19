from cargotrust.findings import Finding
from cargotrust.report import renderer
from cargotrust.scoring import engine


def F(sev, cat="validators"):
    return Finding("X_" + sev.upper(), cat, sev, "msg", {})


def test_empty_is_low():
    r = engine.score([])
    assert r.score == 0 and r.level == "low"


def test_monotonic_and_bounded():
    s1 = engine.score([F("medium")]).score
    s2 = engine.score([F("medium"), F("medium")]).score
    s3 = engine.score([F("critical")] * 10).score
    assert 0 < s1 < s2 < 100 and s3 <= 100


def test_levels():
    assert engine.score([F("high")]).level == "medium"
    assert engine.score([F("critical")]).level == "high"
    assert engine.score([F("low")]).level == "low"
    assert engine.score([F("info")]).score == 0


def test_contributions_sum_to_score():
    r = engine.score([F("high"), F("medium"), F("low", "language")])
    assert abs(sum(c["points_added"] for c in r.contributions) - r.score) < 0.5


def test_custom_weights():
    cfg = engine.load_config()
    cfg["category_weights"]["language"] = 0.0
    assert engine.score([F("high", "language")], cfg).score == 0
