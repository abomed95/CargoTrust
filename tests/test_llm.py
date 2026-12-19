from cargotrust import llm


def test_llm_is_optional(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert llm.available() is False
    assert llm.rephrase(object()) is None
