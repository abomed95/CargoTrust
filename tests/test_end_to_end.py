import csv
import json

from cargotrust.analyzer import analyze
from cargotrust.cli import main
from cargotrust.report import renderer


def _rows(dataset):
    return list(csv.DictReader(open(dataset / "labels.csv", encoding="utf-8")))


def test_dataset_size_and_labels(dataset):
    rows = _rows(dataset)
    assert sum(r["label"] == "genuine" for r in rows) >= 30
    assert sum(r["label"] == "forged" for r in rows) >= 30
    assert len({r["forgery_type"] for r in rows if r["forgery_type"]}) >= 7
    assert all("SYNTHETIQUE" in r["pdf"] for r in rows)


def _analyze(dataset, row):
    return analyze(dataset / row["pdf"], dataset / row["eml"] if row["eml"] else None,
                   registry=dataset / "registry.db")


def test_never_says_authentic(dataset):
    row = next(r for r in _rows(dataset) if r["id"] == "SYNTHETIQUE_G001_invoice_bayrak")
    rep = _analyze(dataset, row)
    assert rep.level == "low"
    text = renderer.to_text(rep).lower()
    assert "aucun signal" in text and "ne prouve pas" in text
    assert "document authentique" not in text.replace("ne certifie jamais qu'un document est authentique", "")


def test_each_forgery_type_signal(dataset):
    expected = {
        "bank_account_changed": "BANK_ACCOUNT_CHANGED",
        "incremental_revision": "PDF_INCREMENTAL_UPDATE",
        "white_rect_amount": "OVERLAY_HIDDEN_TEXT",
        "invalid_container": "ISO6346_BAD_CHECK_DIGIT",
        "lookalike_email": "DOMAIN_LOOKALIKE",
    }
    rows = _rows(dataset)
    for ftype, code in expected.items():
        row = next(r for r in rows if r["forgery_type"] == ftype)
        rep = _analyze(dataset, row)
        assert code in {f.code for f in rep.findings}, (ftype, [f.code for f in rep.findings])
        assert rep.level in ("medium", "high")


def test_inconsistent_totals_detected(dataset):
    row = next(r for r in _rows(dataset) if r["forgery_type"] == "inconsistent_totals" and r["subtype"] == "total")
    codes = {f.code for f in _analyze(dataset, row).findings}
    assert "INVOICE_TOTAL_MISMATCH" in codes


def test_clean_recreation_is_honestly_missed(dataset):
    row = next(r for r in _rows(dataset) if r["subtype"] == "7b_consistent_inflation")
    rep = _analyze(dataset, row)
    assert rep.level == "low"  # documented limitation, not a bug


def test_scanned_page_limitation(dataset):
    row = next(r for r in _rows(dataset) if r["subtype"] == "scanned")
    rep = _analyze(dataset, row)
    assert any(f.code == "PAGE_IMAGE_ONLY" for f in rep.findings)
    assert rep.limitations


def test_renderers(dataset):
    row = next(r for r in _rows(dataset) if r["forgery_type"] == "white_rect_amount")
    rep = _analyze(dataset, row)
    assert json.loads(renderer.to_json(rep))["level"] == rep.level
    html = renderer.to_html(rep)
    assert "<svg" in html and "Constats" in html


def test_eval_metrics(dataset, tmp_path):
    from eval.run_eval import run
    m = run(dataset, out_json=tmp_path / "m.json", out_md=tmp_path / "r.md", verbose=False)
    assert m["n_documents"] >= 60
    assert m["detection_rate"] >= 0.7
    assert m["false_positive_rate"] <= 0.2
    assert "SYNTHÉTIQUE" in (tmp_path / "r.md").read_text(encoding="utf-8")


def test_cli_analyze_json(dataset, capsys):
    row = next(r for r in _rows(dataset) if r["forgery_type"] == "lookalike_email")
    code = main(["analyze", str(dataset / row["pdf"]), "--eml", str(dataset / row["eml"]),
                 "--registry", str(dataset / "registry.db"), "--format", "json", "--fail-on", "high"])
    out = json.loads(capsys.readouterr().out)
    assert out["level"] == "high" and code == 1
