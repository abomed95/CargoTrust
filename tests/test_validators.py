import pytest

from cargotrust.validators import bank_account, bl_format, imo, invoice_math, iso6346
from cargotrust.validators.invoice_math import InvoiceFigures, LineItem


def test_iso6346_reference_number():
    assert iso6346.is_valid("CSQU3054383")
    assert iso6346.compute_check_digit("CSQU305438") == 3


@pytest.mark.parametrize("last", [d for d in "0123456789" if d != "3"])
def test_iso6346_wrong_check_digit(last):
    assert not iso6346.is_valid("CSQU305438" + last)


def test_iso6346_format_and_search():
    assert not iso6346.is_valid("CSQX3054383")  # category must be U/J/Z
    assert iso6346.find_containers("Conteneurs : CSQU 305438-3, ABCU1234567") == ["CSQU3054383", "ABCU1234567"]
    made = iso6346.make_valid("CTXU", 42)
    assert iso6346.is_valid(made)
    f = iso6346.check(["CSQU3054384"])
    assert f[0].code == "ISO6346_BAD_CHECK_DIGIT" and f[0].evidence["expected_check_digit"] == 3


def test_iso6346_remainder_10_becomes_0():
    # find a prefix whose weighted sum mod 11 == 10 and check its digit is 0
    for serial in range(0, 5000):
        prefix = f"CTXU{serial:06d}"
        total = sum((iso6346.LETTER_VALUES[c] if c.isalpha() else int(c)) * 2**i for i, c in enumerate(prefix))
        if total % 11 == 10:
            assert iso6346.compute_check_digit(prefix) == 0
            return
    pytest.fail("no prefix with remainder 10 found")


def test_imo():
    assert imo.is_valid("9074729")
    assert imo.is_valid("IMO 9074729")
    assert not imo.is_valid("9074728")
    assert imo.find_imos("Navire : MV X\nIMO : 9074729") == ["9074729"]
    assert imo.check(["9074728"])[0].code == "IMO_BAD_CHECK_DIGIT"


def test_iban():
    fake = bank_account.make_iban("DJ", "99001" + "12345" + "00000000001" + "17")
    assert len(fake) == 27
    assert bank_account.iban_is_valid(fake)
    broken = fake[:-1] + str((int(fake[-1]) + 1) % 10)
    assert not bank_account.iban_is_valid(broken)
    assert bank_account.check([broken])[0].code == "IBAN_INVALID"
    assert bank_account.fingerprint("dj" + fake[2:].lower()) == bank_account.fingerprint(fake)
    spaced = " ".join(fake[i:i + 4] for i in range(0, 27, 4))
    assert bank_account.find_ibans(f"IBAN : {spaced}") == [fake]
    assert bank_account.mask(fake).startswith("DJ") and "…" in bank_account.mask(fake)


def test_invoice_math_ok_and_errors():
    fig = InvoiceFigures([LineItem("Fret", 2, 100.0, 200.0), LineItem("THC", 1, 50.0, 50.0)],
                         subtotal=250.0, tax_rate=10, tax_amount=25.0, total=275.0)
    assert invoice_math.check(fig) == []
    fig.total = 300.0
    assert [f.code for f in invoice_math.check(fig)] == ["INVOICE_TOTAL_MISMATCH"]
    fig.lines[0] = LineItem("Fret", 2, 100.0, 260.0)
    codes = {f.code for f in invoice_math.check(fig)}
    assert {"INVOICE_LINE_MISMATCH", "INVOICE_SUBTOTAL_MISMATCH"} <= codes


def test_vgm():
    assert invoice_math.check_vgm(2200, 10000, 12200) == []
    assert invoice_math.check_vgm(2200, 10000, 12900)[0].code == "VGM_WEIGHT_MISMATCH"


def test_bl_format():
    assert bl_format.check("CTXL123456789") == []
    assert bl_format.check("CTXL12345")[0].code == "BL_BAD_FORMAT"
    assert bl_format.check("ZZZZ123456")[0].code == "BL_UNKNOWN_CARRIER"
