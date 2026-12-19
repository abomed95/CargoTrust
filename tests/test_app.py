"""Smoke test of the Streamlit app (headless, no browser)."""

from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = Path(__file__).resolve().parent.parent / "app" / "streamlit_app.py"


def test_app_starts_and_loads_example():
    at = st_testing.AppTest.from_file(str(APP), default_timeout=60).run()
    assert not at.exception
    assert any("CargoTrust" in t.value for t in at.title)
    next(b for b in at.button if b.label == "Charger un exemple").click().run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "Risque" in text
