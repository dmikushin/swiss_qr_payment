"""Geometry of the printed QR-bill, in millimetres.

Every constant in this module was measured from the vector artwork of the
official *Style Guide QR-bill* v1.1 (SIX Interbank Clearing) with
``tools/measure_styleguide.py``, and cross-checked against the prose of the
*Swiss Implementation Guidelines QR-bill* v2.3/v2.4.  The page indices given
in the comments are 0-based and refer to ``spec/style-guide-qr-bill-en.pdf``.

Coordinate system used throughout the package: origin at the **top left of
the slip**, x to the right, y **downwards**, unit millimetre.
"""

from __future__ import annotations

__all__ = [
    "SLIP_WIDTH",
    "SLIP_HEIGHT",
    "RECEIPT_WIDTH",
    "PAYMENT_PART_WIDTH",
    "MARGIN",
    "A4_WIDTH",
    "A4_HEIGHT",
    "RECEIPT_LEFT",
    "RECEIPT_RIGHT",
    "RECEIPT_TITLE_TOP",
    "RECEIPT_INFO_TOP",
    "RECEIPT_AMOUNT_TOP",
    "RECEIPT_ACCEPTANCE_TOP",
    "RECEIPT_CONTENT_BOTTOM",
    "PP_LEFT_COLUMN_LEFT",
    "PP_LEFT_COLUMN_RIGHT",
    "PP_INFO_LEFT",
    "PP_INFO_RIGHT",
    "PP_TITLE_TOP",
    "PP_QR_TOP",
    "PP_AMOUNT_TOP",
    "PP_FURTHER_INFO_TOP",
    "PP_INFO_BOTTOM",
    "QR_SIZE",
    "QR_QUIET_ZONE",
    "SWISS_CROSS_SIZE",
    "SWISS_CROSS_BLACK_SIZE",
    "SWISS_CROSS_BAR_LENGTH",
    "SWISS_CROSS_BAR_THICKNESS",
    "FIRST_BASELINE_OFFSET",
    "AMOUNT_VALUE_OFFSET",
    "AMOUNT_LABEL_OFFSET",
    "AMOUNT_LABEL_OFFSET_BLANK_RECEIPT",
    "AMOUNT_LABEL_OFFSET_BLANK_PP",
    "RECEIPT_TITLE_PT",
    "RECEIPT_LABEL_PT",
    "RECEIPT_VALUE_PT",
    "RECEIPT_LEADING",
    "PP_TITLE_PT",
    "PP_LABEL_PT",
    "PP_VALUE_PT",
    "PP_LEADING",
    "FURTHER_INFO_PT",
    "FURTHER_INFO_LEADING",
    "RECEIPT_DEBTOR_BOX",
    "RECEIPT_AMOUNT_BOX",
    "PP_DEBTOR_BOX",
    "PP_AMOUNT_BOX",
    "DEBTOR_BOX_TOP_OFFSET_RECEIPT",
    "DEBTOR_BOX_TOP_OFFSET_PP",
    "CORNER_MARK_LENGTH",
    "CORNER_MARK_WIDTH",
    "pt_to_mm",
]


def pt_to_mm(points: float) -> float:
    """Convert typographic points to millimetres."""
    return points * 25.4 / 72.0


# ---------------------------------------------------------------------------
# Outer geometry -- IG QR-bill 3.1 / 3.3, Style Guide page index 5
# ---------------------------------------------------------------------------
SLIP_WIDTH = 210.0
SLIP_HEIGHT = 105.0
RECEIPT_WIDTH = 62.0
PAYMENT_PART_WIDTH = 148.0
MARGIN = 5.0

A4_WIDTH = 210.0
A4_HEIGHT = 297.0

# ---------------------------------------------------------------------------
# Section grid -- measured on Style Guide page index 5, exact integers
# ---------------------------------------------------------------------------
RECEIPT_LEFT = 5.0
RECEIPT_RIGHT = 57.0  # content column: 52 mm wide
RECEIPT_TITLE_TOP = 5.0
RECEIPT_INFO_TOP = 12.0
RECEIPT_AMOUNT_TOP = 68.0
RECEIPT_ACCEPTANCE_TOP = 82.0
RECEIPT_CONTENT_BOTTOM = 100.0

PP_LEFT_COLUMN_LEFT = 67.0
PP_LEFT_COLUMN_RIGHT = 113.0  # 46 mm wide, same as the Swiss QR Code
PP_INFO_LEFT = 118.0
PP_INFO_RIGHT = 205.0  # information section: 87 mm wide
PP_TITLE_TOP = 5.0
PP_QR_TOP = 17.0
PP_AMOUNT_TOP = 68.0
PP_FURTHER_INFO_TOP = 90.0
PP_INFO_BOTTOM = 90.0  # the information section is 85 mm high (5..90)

# ---------------------------------------------------------------------------
# Swiss QR Code -- IG QR-bill 6.4, cross measured on page index 22
# ---------------------------------------------------------------------------
QR_SIZE = 46.0
QR_QUIET_ZONE = 5.0
SWISS_CROSS_SIZE = 7.0  # white square
SWISS_CROSS_BLACK_SIZE = 6.0  # black square inside it
SWISS_CROSS_BAR_LENGTH = 3.896  # white cross bars
SWISS_CROSS_BAR_THICKNESS = 1.171

# ---------------------------------------------------------------------------
# Typography -- IG QR-bill 3.4 / 3.5.4 / 3.6.2, verified on page indices
# 17 and 19 (both set in Arial, all baselines land on exact millimetres)
# ---------------------------------------------------------------------------
RECEIPT_TITLE_PT = 11.0
RECEIPT_LABEL_PT = 6.0
RECEIPT_VALUE_PT = 8.0
RECEIPT_LEADING = pt_to_mm(9.0)  # 3.175 mm

PP_TITLE_PT = 11.0
PP_LABEL_PT = 8.0
PP_VALUE_PT = 10.0
PP_LEADING = pt_to_mm(11.0)  # 3.8806 mm

FURTHER_INFO_PT = 7.0
FURTHER_INFO_LEADING = pt_to_mm(8.0)  # 2.8222 mm

#: Distance from the top of a section to the baseline of its first line.
#: Holds for every section of both parts (measured: title 5->8, receipt
#: information 12->15, amount 68->71, acceptance point 82->85, further
#: information 90->93).
FIRST_BASELINE_OFFSET = 3.0

#: Distance from the "Currency"/"Amount" heading baseline to the value
#: baseline in the amount section (measured 71 -> 75 in both parts).
AMOUNT_VALUE_OFFSET = 4.0

#: Horizontal distance from the "Currency" heading to the "Amount" heading.
AMOUNT_LABEL_OFFSET = 22.0
#: ... and the reduced distances used when the amount field is left blank,
#: so that the heading sits beside resp. above the blank box
#: (page index 22: receipt 17.594-5.300, payment part 82.001-67.300).
AMOUNT_LABEL_OFFSET_BLANK_RECEIPT = 12.294
AMOUNT_LABEL_OFFSET_BLANK_PP = 14.701

# ---------------------------------------------------------------------------
# Blank fields -- IG QR-bill 3.5.3/3.5.4/3.6.2/3.6.3, measured on page index 22
#
# On that page the vector artwork sits on the section grid (the receipt fields
# land on exact integers and end flush with the content column at 57.000 mm)
# while its text is off the grid by up to 0.6 mm.  The two payment part boxes
# were evidently placed against that shifted text frame, so they are brought
# back onto the grid here: every blank field is flush with its own column.
# ---------------------------------------------------------------------------
#: (x, y, width, height) of the blank amount fields; the amount section has a
#: fixed position, so these are absolute.
RECEIPT_AMOUNT_BOX = (27.0, 70.0, 30.0, 10.0)  # ends at the column edge, 57 mm
PP_AMOUNT_BOX = (78.0, 73.8, 40.0, 15.0)  # ends at the information column, 118 mm

#: (x, width, height) of the blank "Payable by (name/address)" fields; their
#: vertical position follows the content flow.
RECEIPT_DEBTOR_BOX = (5.0, 52.0, 20.0)
PP_DEBTOR_BOX = (118.0, 65.0, 25.0)

#: Distance from the heading baseline to the top of the blank debtor box.
#: Measured as the artwork's box position minus the baseline the same content
#: has on the section grid: 35.000 - 34.050 and 32.750 - 31.283.
DEBTOR_BOX_TOP_OFFSET_RECEIPT = 0.950
DEBTOR_BOX_TOP_OFFSET_PP = 1.467

#: Corner marks: 3 mm legs of 0.75 pt, drawn inside the box outline.
CORNER_MARK_LENGTH = 3.0
CORNER_MARK_WIDTH = pt_to_mm(0.75)  # 0.2646 mm
