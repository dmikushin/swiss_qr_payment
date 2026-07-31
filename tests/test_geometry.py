"""Geometry rules of the printed slip, checked on the display list."""

from __future__ import annotations

import pytest

from specimens import CREDITOR, DEBTOR, IBAN, SPECIMENS
from swiss_qr_payment import Address, PrintOptions, QRBill, layout_bill
from swiss_qr_payment.drawing import Line, Rect, Scissors, Text
from swiss_qr_payment.fonts import resolve_font
from swiss_qr_payment.format import format_display_amount
from swiss_qr_payment.i18n import LABELS
from swiss_qr_payment.layout import (
    A4_HEIGHT,
    A4_WIDTH,
    MARGIN,
    PP_INFO_BOTTOM,
    PP_INFO_LEFT,
    PP_INFO_RIGHT,
    PP_LEFT_COLUMN_LEFT,
    PP_LEFT_COLUMN_RIGHT,
    PP_QR_TOP,
    QR_QUIET_ZONE,
    QR_SIZE,
    RECEIPT_AMOUNT_TOP,
    RECEIPT_LEFT,
    RECEIPT_RIGHT,
    SLIP_HEIGHT,
    SLIP_WIDTH,
    SWISS_CROSS_BLACK_SIZE,
    SWISS_CROSS_SIZE,
)

FONT = resolve_font("Liberation Sans")
BILL = SPECIMENS[1].bill

def _receipt_information(drawing, bill, language: str = "en"):
    """The runs of the receipt information section, selected by content.

    Filtering by position would make the "does it stay inside the section"
    assertions circular, so the elements that belong to the other three
    sections are named explicitly instead.
    """
    elsewhere = {
        LABELS["receipt"][language],
        LABELS["currency"][language],
        LABELS["amount"][language],
        LABELS["acceptance_point"][language],
        bill.currency,
        format_display_amount(bill.amount),
    }
    return [
        item
        for item in _texts(drawing)
        if item.x < RECEIPT_RIGHT and item.text not in elsewhere
    ]


def _drawing(bill=None, **options):
    return layout_bill(bill or BILL, PrintOptions(page="slip", **options))


def _texts(drawing):
    return [item for item in drawing.items if isinstance(item, Text)]


def _rects(drawing):
    return [item for item in drawing.items if isinstance(item, Rect)]


# ---------------------------------------------------------------------------
# medium
# ---------------------------------------------------------------------------
def test_the_slip_is_a6_landscape():
    drawing = _drawing()
    assert (drawing.width, drawing.height) == (SLIP_WIDTH, SLIP_HEIGHT)


def test_the_slip_sits_at_the_bottom_of_an_a4_page():
    drawing = layout_bill(BILL, PrintOptions(page="a4"))
    assert (drawing.width, drawing.height) == (A4_WIDTH, A4_HEIGHT)
    title = next(t for t in _texts(drawing) if t.text == "Receipt")
    assert title.y == pytest.approx(A4_HEIGHT - SLIP_HEIGHT + 8.0)
    assert title.x == pytest.approx(RECEIPT_LEFT)


def test_an_unknown_page_format_is_refused():
    with pytest.raises(ValueError):
        layout_bill(BILL, PrintOptions(page="letter"))


# ---------------------------------------------------------------------------
# margins and columns
# ---------------------------------------------------------------------------
def test_nothing_is_printed_inside_the_margins():
    drawing = _drawing(separator="none")
    for item in _texts(drawing):
        width = FONT.string_width_mm(item.text, item.size_pt, item.bold)
        left = item.x - width if item.anchor == "end" else item.x
        assert left >= MARGIN - 0.01, item
        assert left + width <= SLIP_WIDTH - MARGIN + 0.01, item
        assert MARGIN - 0.01 <= item.y <= SLIP_HEIGHT - MARGIN + 0.01, item
    for item in _rects(drawing):
        assert item.x >= MARGIN - 0.01, item
        assert item.y >= MARGIN - 0.01, item
        assert item.x + item.width <= SLIP_WIDTH - MARGIN + 0.01, item
        assert item.y + item.height <= SLIP_HEIGHT - MARGIN + 0.01, item


@pytest.mark.parametrize("specimen", SPECIMENS, ids=lambda s: s.name)
def test_text_stays_inside_its_column(specimen):
    drawing = layout_bill(specimen.bill, PrintOptions(page="slip", separator="none"))
    columns = (
        (RECEIPT_LEFT, RECEIPT_RIGHT),
        (PP_LEFT_COLUMN_LEFT, PP_INFO_RIGHT),  # amount and further information
        (PP_INFO_LEFT, PP_INFO_RIGHT),
    )
    for item in _texts(drawing):
        width = FONT.string_width_mm(item.text, item.size_pt, item.bold)
        left = item.x - width if item.anchor == "end" else item.x
        right = left + width
        assert any(
            low - 0.01 <= left and right <= high + 0.01 for low, high in columns
        ), f"{item.text!r} spans {left:.3f}..{right:.3f} mm"


def test_the_receipt_information_section_does_not_reach_the_amount_section():
    """Everything the receipt prints above its amount section must stay in
    the information section, headings included."""
    for specimen in SPECIMENS:
        drawing = layout_bill(specimen.bill, PrintOptions(page="slip"))
        information = _receipt_information(drawing, specimen.bill)
        assert information
        assert max(item.y for item in information) < RECEIPT_AMOUNT_TOP
        boxes = [
            item.y + item.height
            for item in _rects(drawing)
            if item.x < RECEIPT_RIGHT and item.y < RECEIPT_AMOUNT_TOP
        ]
        assert all(bottom <= RECEIPT_AMOUNT_TOP for bottom in boxes)


def test_the_payment_part_information_section_fits():
    for specimen in SPECIMENS:
        drawing = layout_bill(specimen.bill, PrintOptions(page="slip"))
        info = [item for item in _texts(drawing) if item.x >= PP_INFO_LEFT]
        assert max(item.y for item in info) <= PP_INFO_BOTTOM


# ---------------------------------------------------------------------------
# Swiss QR Code
# ---------------------------------------------------------------------------
def _qr_bounds(drawing):
    modules = [
        item
        for item in _rects(drawing)
        if PP_LEFT_COLUMN_LEFT - 0.01 <= item.x <= PP_LEFT_COLUMN_RIGHT
        and PP_QR_TOP - 0.01 <= item.y <= PP_QR_TOP + QR_SIZE
    ]
    assert modules
    return (
        min(m.x for m in modules),
        min(m.y for m in modules),
        max(m.x + m.width for m in modules),
        max(m.y + m.height for m in modules),
    )


def test_the_symbol_occupies_exactly_46_by_46_millimetres():
    x0, y0, x1, y1 = _qr_bounds(_drawing())
    assert x0 == pytest.approx(PP_LEFT_COLUMN_LEFT, abs=0.001)
    assert y0 == pytest.approx(PP_QR_TOP, abs=0.001)
    assert x1 == pytest.approx(PP_LEFT_COLUMN_LEFT + QR_SIZE, abs=0.001)
    assert y1 == pytest.approx(PP_QR_TOP + QR_SIZE, abs=0.001)


def test_the_quiet_zone_is_free_of_content():
    """Five millimetres around the symbol, per the design recommendation."""
    drawing = _drawing(separator="none")
    zone = (
        PP_LEFT_COLUMN_LEFT - QR_QUIET_ZONE,
        PP_QR_TOP - QR_QUIET_ZONE,
        PP_LEFT_COLUMN_RIGHT + QR_QUIET_ZONE,
        PP_QR_TOP + QR_SIZE + QR_QUIET_ZONE,
    )
    code = (PP_LEFT_COLUMN_LEFT, PP_QR_TOP, PP_LEFT_COLUMN_RIGHT, PP_QR_TOP + QR_SIZE)
    for item in _rects(drawing):
        inside_zone = (
            item.x < zone[2]
            and item.x + item.width > zone[0]
            and item.y < zone[3]
            and item.y + item.height > zone[1]
        )
        inside_code = (
            item.x >= code[0] - 0.001
            and item.y >= code[1] - 0.001
            and item.x + item.width <= code[2] + 0.001
            and item.y + item.height <= code[3] + 0.001
        )
        assert not inside_zone or inside_code, item
    for item in _texts(drawing):
        assert not (zone[1] < item.y < zone[3] and zone[0] < item.x < zone[2]), item


def test_the_swiss_cross_is_centred_on_the_symbol():
    drawing = _drawing()
    centre = (
        PP_LEFT_COLUMN_LEFT + QR_SIZE / 2.0,
        PP_QR_TOP + QR_SIZE / 2.0,
    )
    white_square = next(
        item
        for item in _rects(drawing)
        if item.white and item.width == pytest.approx(SWISS_CROSS_SIZE)
    )
    assert white_square.x + white_square.width / 2 == pytest.approx(centre[0])
    assert white_square.y + white_square.height / 2 == pytest.approx(centre[1])
    assert white_square.height == pytest.approx(SWISS_CROSS_SIZE)

    black_square = next(
        item
        for item in _rects(drawing)
        if not item.white and item.width == pytest.approx(SWISS_CROSS_BLACK_SIZE)
    )
    assert black_square.x + black_square.width / 2 == pytest.approx(centre[0])
    assert black_square.y + black_square.height / 2 == pytest.approx(centre[1])

    bars = [
        item
        for item in _rects(drawing)
        if item.white and item.width == pytest.approx(1.171, abs=0.001)
        or item.white and item.height == pytest.approx(1.171, abs=0.001)
    ]
    assert len(bars) == 2
    for bar in bars:
        assert bar.x + bar.width / 2 == pytest.approx(centre[0])
        assert bar.y + bar.height / 2 == pytest.approx(centre[1])


def test_the_cross_is_painted_after_the_modules():
    """Order matters: the white square must cover the modules underneath."""
    items = _rects(_drawing())
    white_square = next(
        index
        for index, item in enumerate(items)
        if item.white and item.width == pytest.approx(SWISS_CROSS_SIZE)
    )
    modules = [
        index
        for index, item in enumerate(items)
        if not item.white and item.y < PP_QR_TOP + QR_SIZE and item.x >= PP_LEFT_COLUMN_LEFT
    ]
    assert white_square > min(modules)


# ---------------------------------------------------------------------------
# typography
# ---------------------------------------------------------------------------
def test_only_permitted_font_sizes_are_used():
    for specimen in SPECIMENS:
        drawing = layout_bill(specimen.bill, PrintOptions(page="slip"))
        for item in _texts(drawing):
            assert 6.0 <= item.size_pt <= 11.0, item


def test_headings_are_two_points_smaller_than_their_values():
    drawing = _drawing()
    headings = {item.size_pt for item in _texts(drawing) if item.bold and item.size_pt < 11}
    values = {item.size_pt for item in _texts(drawing) if not item.bold}
    for size in headings:
        assert size + 2.0 in values or size == 7.0  # 7 pt: further information


def test_only_the_four_permitted_typefaces_are_accepted():
    for family in ("Helvetica", "Liberation Sans"):
        assert resolve_font(family)
    with pytest.raises(ValueError):
        resolve_font("Comic Sans MS")


# ---------------------------------------------------------------------------
# separation lines
# ---------------------------------------------------------------------------
def test_the_separation_line_between_receipt_and_payment_part():
    drawing = _drawing(separator="solid", scissors=False)
    lines = [item for item in drawing.items if isinstance(item, Line)]
    assert any(
        line.x1 == line.x2 == pytest.approx(62.0)
        and abs(line.y2 - line.y1) == pytest.approx(SLIP_HEIGHT)
        for line in lines
    )


def test_the_horizontal_line_exists_only_on_a4():
    on_a4 = layout_bill(BILL, PrintOptions(page="a4", scissors=False))
    horizontal = [
        item
        for item in on_a4.items
        if isinstance(item, Line) and item.y1 == item.y2
    ]
    assert horizontal
    assert horizontal[0].y1 == pytest.approx(A4_HEIGHT - SLIP_HEIGHT)

    on_slip = _drawing(scissors=False)
    assert not [
        item for item in on_slip.items if isinstance(item, Line) and item.y1 == item.y2
    ]


def test_scissors_interrupt_the_lines():
    drawing = layout_bill(BILL, PrintOptions(page="a4", scissors=True))
    marks = [item for item in drawing.items if isinstance(item, Scissors)]
    assert len(marks) == 2
    assert {round(mark.angle) for mark in marks} == {0, 90}


def test_the_notice_replaces_only_the_horizontal_scissors():
    """IG 3.7 offers the notice as an alternative *above the horizontal line*;
    the vertical line has no room for it and keeps its scissors."""
    drawing = layout_bill(BILL, PrintOptions(page="a4", separator_text=True))
    marks = [item for item in drawing.items if isinstance(item, Scissors)]
    assert [round(mark.angle) for mark in marks] == [0]
    assert any(
        item.text == LABELS["separate_before_paying_in"]["en"]
        for item in _texts(drawing)
    )


def test_no_separator_at_all():
    drawing = _drawing(separator="none")
    assert not [item for item in drawing.items if isinstance(item, (Line, Scissors))]


def test_an_unknown_separator_style_is_refused():
    with pytest.raises(ValueError):
        _drawing(separator="wavy")


# ---------------------------------------------------------------------------
# headings and languages
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("language", ["de", "fr", "it", "en", "rm"])
def test_every_language_prints_its_own_headings(language):
    drawing = _drawing(language=language)
    printed = {item.text for item in _texts(drawing)}
    for key in ("receipt", "payment_part", "account_payable_to", "reference",
                "additional_information", "payable_by", "currency", "amount",
                "acceptance_point"):
        assert LABELS[key][language] in printed, key


def test_a_heading_is_omitted_when_its_value_is_absent():
    bill = QRBill(account=IBAN, creditor=CREDITOR, amount="10.00")
    printed = {item.text for item in _texts(_drawing(bill))}
    assert LABELS["reference"]["en"] not in printed
    assert LABELS["additional_information"]["en"] not in printed
    assert LABELS["payable_by_name_address"]["en"] in printed
    assert LABELS["payable_by"]["en"] not in printed


def test_the_debtor_heading_switches_when_the_debtor_is_known():
    bill = QRBill(account=IBAN, creditor=CREDITOR, amount="10.00", debtor=DEBTOR)
    printed = {item.text for item in _texts(_drawing(bill))}
    assert LABELS["payable_by"]["en"] in printed
    assert LABELS["payable_by_name_address"]["en"] not in printed


# ---------------------------------------------------------------------------
# fitting long content
# ---------------------------------------------------------------------------
def test_overlong_values_are_shortened_with_an_ellipsis():
    bill = QRBill(
        account=IBAN,
        creditor=Address("Q" * 70, "S" * 70, "1234567890123456", "8000", "T" * 35, "CH"),
        amount="10.00",
        debtor=Address("W" * 70, "V" * 70, "1234567890123456", "8000", "U" * 35, "CH"),
        unstructured_message="m" * 140,
    )
    drawing = _drawing(bill)
    assert any(item.text.endswith("...") for item in _texts(drawing))


def test_a_crowded_payment_part_reduces_the_font_size():
    crowded = QRBill(
        account=IBAN,
        creditor=Address("Muster AG", "Musterstrasse", "1", "8000", "Seldwyla", "CH"),
        amount="10.00",
        debtor=Address("Simon Muster", "Musterstrasse", "1", "8000", "Seldwyla", "CH"),
        reference="RF18539007547034",
        unstructured_message="word " * 27,
    )
    sizes = {item.size_pt for item in _texts(_drawing(crowded)) if item.x >= PP_INFO_LEFT}
    assert min(sizes) >= 6.0
    info = [item for item in _texts(_drawing(crowded)) if item.x >= PP_INFO_LEFT]
    assert max(item.y for item in info) <= PP_INFO_BOTTOM


#: Longest content the standard permits in an address.
LONGEST_CREDITOR = Address("M" * 70, "S" * 70, "1234567890123456", "8000", "T" * 35, "CH")
LONGEST_DEBTOR = Address("D" * 70, "V" * 70, "1234567890123456", "8000", "U" * 35, "CH")


def test_the_worst_case_receipt_still_fits():
    """Longest creditor, a reference and a printed debtor: 8.55 mm to spare."""
    crowded = QRBill(
        account=IBAN,
        creditor=LONGEST_CREDITOR,
        debtor=LONGEST_DEBTOR,
        amount="1.00",
        reference="RF18539007547034",
    )
    information = _receipt_information(_drawing(crowded), crowded)
    assert max(item.y for item in information) == pytest.approx(59.45, abs=0.01)


def test_the_blank_debtor_field_of_the_worst_case_receipt_just_fits():
    """The tightest case of the whole layout, and the reason the blank field
    sits 0.950 mm below its heading: the longest creditor plus a reference
    plus the 20 mm blank field ends 0.300 mm above the amount section.  The
    0.484 mm larger offset that page 22 of the Style Guide seems to show
    would push it 0.184 mm past the section boundary."""
    crowded = QRBill(
        account=IBAN, creditor=LONGEST_CREDITOR, amount="1.00",
        reference="RF18539007547034",
    )
    marks = [
        item
        for item in _rects(_drawing(crowded))
        if item.x < RECEIPT_RIGHT and not item.white and item.y < RECEIPT_AMOUNT_TOP
    ]
    assert marks
    bottom = max(item.y + item.height for item in marks)
    assert bottom == pytest.approx(67.70, abs=0.01)
    assert bottom <= RECEIPT_AMOUNT_TOP


def test_the_worst_case_payment_part_shortens_the_message():
    """No debtor means a 25 mm blank field, which leaves the longest message
    one line too little; it must be shortened and marked, not dropped."""
    crowded = QRBill(
        account=IBAN,
        creditor=LONGEST_CREDITOR,
        amount="1.00",
        reference="RF18539007547034",
        unstructured_message="x" * 140,
    )
    drawing = _drawing(crowded)
    information = [item for item in _texts(drawing) if item.x >= PP_INFO_LEFT]
    assert any(item.text.endswith("...") for item in information)
    boxes = [
        item.y + item.height
        for item in _rects(drawing)
        if item.x >= PP_INFO_LEFT and not item.white
    ]
    assert max(boxes) <= PP_INFO_BOTTOM


def test_an_impossible_layout_is_reported_rather_than_drawn(monkeypatch):
    """No bill the standard allows can overflow the receipt, so the guard is
    exercised by shrinking the section: a defect must fail loudly instead of
    printing a slip that runs into the amount field."""
    from swiss_qr_payment import draw
    from swiss_qr_payment.draw import LayoutOverflow

    monkeypatch.setattr(draw.L, "RECEIPT_AMOUNT_TOP", 30.0)
    with pytest.raises(LayoutOverflow):
        layout_bill(
            QRBill(
                account=IBAN,
                creditor=LONGEST_CREDITOR,
                debtor=LONGEST_DEBTOR,
                amount="1.00",
                reference="RF18539007547034",
            ),
            PrintOptions(page="slip"),
        )


def test_wrapping_to_no_lines_yields_nothing():
    """The line budget is a hard cap: asking for zero lines must not smuggle
    the whole text through as an over-long single line."""
    from swiss_qr_payment.draw import _wrap

    assert _wrap("hello world", 50.0, FONT, 10.0, 0) == []
    assert _wrap("", 50.0, FONT, 10.0, 3) == []
    single = _wrap("hello world " * 10, 50.0, FONT, 10.0, 1)
    assert len(single) == 1
    assert single[0].endswith("...")
    assert FONT.string_width_mm(single[0], 10.0) <= 50.0
