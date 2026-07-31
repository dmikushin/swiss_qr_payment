"""The Swiss QR Code must be readable from the printed slip.

This is the closest a test can get to what a bank application does: render
the bill, rasterise it at a realistic print resolution, and decode the symbol
with an independent reader.  What comes back must be the payload the
generator produced, byte for byte.

The reader used here is ZXing (``zxing-cpp``), the library behind most mobile
banking scanners.  zbar is checked too, but only to record a limitation of
that library -- see :func:`test_zbar_cannot_read_the_recognition_symbol`.
"""

from __future__ import annotations

import io

import pytest

from conftest import ZBAR_AVAILABLE
from specimens import SPECIMENS
from swiss_qr_payment import Address, PrintOptions, QRBill, decode, layout_bill
from swiss_qr_payment.fonts import resolve_font
from swiss_qr_payment.layout import QR_SIZE
from swiss_qr_payment.qrcode import MIN_MODULE_MM, make_symbol, matrix_of
from swiss_qr_payment.render import render_png

Image = pytest.importorskip("PIL.Image")
zxingcpp = pytest.importorskip("zxingcpp")


def _render(bill: QRBill, dpi: int, options: PrintOptions | None = None):
    options = options or PrintOptions(page="slip")
    drawing = layout_bill(bill, options)
    png = render_png(drawing, resolve_font(options.font_family), dpi=dpi)
    return Image.open(io.BytesIO(png))


def _read(bill: QRBill, dpi: int = 300, options: PrintOptions | None = None):
    return zxingcpp.read_barcodes(_render(bill, dpi, options))


@pytest.mark.parametrize("specimen", SPECIMENS, ids=lambda s: s.name)
def test_the_printed_symbol_decodes_to_the_payload(specimen):
    results = _read(specimen.bill)
    assert len(results) == 1, "exactly one symbol must be printed on the slip"
    assert results[0].format == zxingcpp.BarcodeFormat.QRCode
    assert results[0].text == specimen.bill.payload()


@pytest.mark.parametrize("dpi", [200, 300, 600])
def test_the_symbol_survives_common_print_resolutions(dpi):
    bill = SPECIMENS[1].bill
    results = _read(bill, dpi=dpi)
    assert [r.text for r in results] == [bill.payload()]


@pytest.mark.parametrize("page", ["slip", "a4"])
def test_the_symbol_is_readable_in_both_page_formats(page):
    bill = SPECIMENS[1].bill
    results = _read(bill, options=PrintOptions(page=page))
    assert [r.text for r in results] == [bill.payload()]


def test_the_decoded_payload_reconstructs_the_bill():
    bill = SPECIMENS[1].bill
    payload = _read(bill)[0].text
    restored = decode(payload)
    assert restored.account == bill.account
    assert restored.creditor == bill.creditor
    assert restored.debtor == bill.debtor
    assert restored.amount == bill.amount
    assert restored.reference == bill.reference
    assert restored.unstructured_message == bill.unstructured_message
    assert restored.billing_information == bill.billing_information
    assert restored.alternative_procedures == bill.alternative_procedures


def test_the_recognition_symbol_does_not_break_the_largest_bill():
    """Every element filled to its limit, with the cross painted on top."""
    bill = QRBill(
        account="CH5800791123000889012",
        creditor=Address("M" * 70, "S" * 70, "1234567890123456", "8000", "T" * 35, "CH"),
        debtor=Address("D" * 70, "S" * 70, "1234567890123456", "8000", "T" * 35, "CH"),
        amount="999999999.99",
        reference="RF18539007547034",
        unstructured_message="x" * 140,
        alternative_procedures=["a/" + "x" * 98, "b/" + "y" * 98],
    )
    assert [r.text for r in _read(bill, dpi=600)] == [bill.payload()]


def test_non_ascii_content_survives_the_round_trip():
    bill = QRBill(
        account="CH5800791123000889012",
        creditor=Address("Müller & Söhne Ţară", "Gerbergässlein", "1", "4001", "Basel", "CH"),
        amount="12.50",
        unstructured_message="Rechnung für Kaffee \u20ac und Tee",
    )
    assert [r.text for r in _read(bill)] == [bill.payload()]


@pytest.mark.skipif(not ZBAR_AVAILABLE, reason="libzbar is not available")
def test_zbar_cannot_read_the_recognition_symbol():
    """A recorded limitation of zbar, not of the generated bill.

    The Swiss cross sits on top of the central alignment pattern of the
    symbol.  ZXing reconstructs the geometry and corrects the covered modules
    through the error correction; zbar gives up.  The same slip without the
    cross decodes fine, which pins the cause down.  (zbar also guesses the
    character set of the content, so only ASCII data is compared here.)
    """
    from pyzbar.pyzbar import ZBarSymbol
    from pyzbar.pyzbar import decode as zbar_decode

    bill = QRBill(
        account="CH4431999123000889012",
        creditor=Address("Muster AG", "Musterstrasse", "123", "8000", "Seldwyla", "CH"),
        amount="2500.25",
        reference="210000000003139471430009017",
    )
    image = _render(bill, dpi=300)
    assert zbar_decode(image, symbols=[ZBarSymbol.QRCODE]) == []

    plain = io.BytesIO()
    make_symbol(bill.payload()).save(plain, kind="png", scale=8, border=4)
    plain.seek(0)
    decoded = zbar_decode(Image.open(plain), symbols=[ZBarSymbol.QRCODE])
    assert [symbol.data.decode("utf-8") for symbol in decoded] == [bill.payload()]


# ---------------------------------------------------------------------------
# symbol parameters, IG QR-bill chapter 6
# ---------------------------------------------------------------------------
def test_the_error_correction_level_is_m():
    assert make_symbol(SPECIMENS[0].bill.payload()).error == "M"


def test_the_payload_is_encoded_as_bytes():
    assert make_symbol(SPECIMENS[1].bill.payload()).mode == "byte"


@pytest.mark.parametrize("specimen", SPECIMENS, ids=lambda s: s.name)
def test_the_smallest_version_is_used(specimen):
    """IG 6.4: generate in the smallest version, then scale.  Proven by
    showing the next smaller version cannot hold the same payload."""
    import segno

    payload = specimen.bill.payload().encode("utf-8")
    symbol = make_symbol(specimen.bill.payload())
    assert symbol.version >= 1
    if symbol.version > 1:
        with pytest.raises(segno.DataOverflowError):
            segno.make_qr(payload, error="m", version=symbol.version - 1,
                          boost_error=False)


def test_the_module_count_follows_the_version():
    for specimen in SPECIMENS:
        symbol = make_symbol(specimen.bill.payload())
        assert len(matrix_of(symbol)) == 17 + 4 * symbol.version


def test_the_module_size_stays_printable():
    """46 mm divided by the module count must not fall below 0.4 mm."""
    for specimen in SPECIMENS:
        modules = len(matrix_of(make_symbol(specimen.bill.payload())))
        assert QR_SIZE / modules >= MIN_MODULE_MM, (
            f"{specimen.name}: {modules} modules give "
            f"{QR_SIZE / modules:.4f} mm per module"
        )


def _maximal_bill(message: str) -> QRBill:
    """Every element filled to the limit the standard allows."""
    return QRBill(
        account="CH5800791123000889012",
        creditor=Address("M" * 70, "S" * 70, "1234567890123456", "8000", "T" * 35, "CH"),
        debtor=Address("D" * 70, "V" * 70, "1234567890123456", "8000", "U" * 35, "CH"),
        amount="999999999.99",
        reference="RF18539007547034",
        unstructured_message=message,
        alternative_procedures=["a/" + "x" * 98, "b/" + "y" * 98],
    )


def test_the_guidelines_contradict_themselves_at_the_maximum_payload():
    """IG 6.2 allows 997 bytes, which needs version 25 with 117 modules; at
    the 46 mm mandated by IG 6.4 that is 0.393 mm per module, below the
    0.4 mm minimum of IG 6.3."""
    symbol = make_symbol("x" * 997)
    assert symbol.version == 25
    assert len(matrix_of(symbol)) == 117
    assert QR_SIZE / 117 == pytest.approx(0.3932, abs=0.0001)
    assert QR_SIZE / 117 < MIN_MODULE_MM


def test_accented_content_pushes_a_maximal_bill_past_the_limits():
    """Character counts are not byte counts.  The same maximal bill is
    comfortable in ASCII, becomes hard to print with half its message
    accented, and no longer fits at all when all of it is."""
    from swiss_qr_payment.validation import Severity, validate

    sizes = {}
    for name, message in (
        ("ascii", "x" * 140),
        ("half", "\u00e4" * 70 + "x" * 70),
        ("accented", "\u00e4" * 140),
    ):
        bill = _maximal_bill(message)
        sizes[name] = len(bill.payload().encode("utf-8"))
        messages = validate(bill)
        codes = {m.code for m in messages}
        if name == "ascii":
            assert not messages or codes <= {"print_overflow"}
        elif name == "half":
            assert "module_size" in codes
            assert "too_large" not in codes
            warning = next(m for m in messages if m.code == "module_size")
            assert warning.level is Severity.WARNING
        else:
            assert "too_large" in codes

    assert sizes["ascii"] == 869
    assert sizes["half"] == 939
    assert sizes["accented"] == 1009


def test_an_oversized_payload_is_refused():
    with pytest.raises(ValueError):
        make_symbol("x" * 998)
