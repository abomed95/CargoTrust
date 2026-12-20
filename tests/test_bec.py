from cargotrust.bec import domain_similarity, email_headers, language_cues
from cargotrust.bec.registry import Registry
from cargotrust.validators import bank_account

KNOWN = {"sabeen-maritime.example": "Sabeen", "nordal-shipping.example": "Nordal"}


def test_lookalikes():
    for fake in ["sabeen-rnaritime.example", "sabeen-maritime.test", "sabeenmaritime.example",
                 "saben-maritime.example", "nordal-shippinq.example"]:
        f = domain_similarity.check(fake, KNOWN)
        assert any(x.code == "DOMAIN_LOOKALIKE" for x in f), fake
    assert domain_similarity.check("sabeen-maritime.example", KNOWN) == []
    assert domain_similarity.check("totally-other.example", KNOWN) == []


def test_idn_homoglyph():
    idn = "s\u0430been-maritime".encode("idna").decode() + ".example"
    codes = {f.code for f in domain_similarity.check(idn, KNOWN)}
    assert {"DOMAIN_PUNYCODE", "DOMAIN_LOOKALIKE"} <= codes


EML = b"""Return-Path: <x@bounce.example>
Authentication-Results: mx.test; spf=softfail smtp.mailfrom=evil.example; dkim=none; dmarc=fail header.from=evil.example
From: "Comptable (compta@good.example)" <billing@evil.example>
Reply-To: pay@other.invalid
Subject: Urgent
Content-Type: text/plain; charset=utf-8

Bonjour, merci d'utiliser notre nouveau compte, c'est urgent et confidentiel.
"""


def test_email_headers():
    info = email_headers.parse_eml(EML)
    assert info.from_domain == "evil.example"
    assert info.auth == {"spf": "softfail", "dkim": "none", "dmarc": "fail"}
    codes = {f.code for f in email_headers.check(info)}
    assert {"EMAIL_DMARC_FAIL", "EMAIL_SPF_SOFTFAIL", "EMAIL_REPLYTO_MISMATCH",
            "EMAIL_RETURNPATH_MISMATCH", "EMAIL_DISPLAYNAME_SPOOF"} <= codes


def test_language_cues_fr_en():
    fr = {f.code for f in language_cues.check("Nos coordonnées bancaires ont changé, paiement urgent, en toute discrétion.")}
    assert {"LANG_NOUVEAU_COMPTE", "LANG_URGENCE", "LANG_CONFIDENTIALITE", "LANG_BEC_PATTERN"} <= fr
    en = {f.code for f in language_cues.check("Please use our new bank account, do not call, process immediately")}
    assert "LANG_BEC_PATTERN" in en
    assert language_cues.check("Veuillez trouver ci-joint notre facture.") == []


def test_registry_bank_change(tmp_path):
    good = bank_account.make_iban("DJ", "9900100001000000000011")
    bad = bank_account.make_iban("DJ", "9977700001000000000022")
    reg = Registry(tmp_path / "r.db")
    sid = reg.add_supplier("Sabeen Maritime Agency", ["sabeen-maritime.example"], "+253 00 11 22 33", [good])
    reg.record_payment(sid, "2026-06-01", 1000, "USD", good)
    f, sup = reg.check("Sabeen Maritime Agency", "sabeen-maritime.example", [good], "+253 00 11 22 33")
    assert f == [] and sup["name"] == "Sabeen Maritime Agency"
    f, _ = reg.check("Sabeen Maritime", None, [bad], "+253 00 99 99 99")
    codes = {x.code for x in f}
    assert {"BANK_ACCOUNT_CHANGED", "PHONE_CHANGED"} <= codes
    f, sup = reg.check("Inconnu SARL", "inconnu.example", [bad], None)
    assert sup is None and f[0].code == "SUPPLIER_UNKNOWN"
    reg.close()
