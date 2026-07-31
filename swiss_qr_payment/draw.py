"""Layout engine: turns a :class:`~.model.QRBill` into a display list.

The engine follows the section grid of IG QR-bill chapter 3 and the baseline
grid measured from the official Style Guide artwork (see
:mod:`swiss_qr_payment.layout`).  Where the content does not fit, it applies
the reduction steps the guidelines allow, in the order they prescribe:
shorten the additional information first, then reduce the font size of the
payment part (never below 6 pt for headings), then omit street and building
number from the printed addresses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Iterable, Sequence

from . import layout as L
from .drawing import Drawing, Line, Rect, Scissors, Text
from .checksum import format_iban
from .format import (
    ELLIPSIS,
    address_lines,
    format_display_amount,
    format_display_reference,
)
from .fonts import FontFamily, resolve_font
from .i18n import label as translate
from .model import Address, Language, QRBill, ReferenceType
from .qrcode import qr_items

__all__ = ["PrintOptions", "LayoutOverflow", "layout_bill"]


class LayoutOverflow(RuntimeError):
    """The content does not fit even after every permitted reduction step.

    Field lengths are bounded by the standard and checked by
    :mod:`swiss_qr_payment.validation`, so this signals a defect in the layout
    engine rather than bad input.  Failing loudly is better than printing a
    slip that overflows its section.
    """



@dataclass
class PrintOptions:
    """Every option that influences the printed appearance of the bill."""

    #: Correspondence language of the headings (IG QR-bill 3.2).
    language: Language | str = Language.EN
    #: One of the four typefaces allowed by IG QR-bill 3.4.
    font_family: str = "Liberation Sans"
    #: ``"a4"`` places the slip at the bottom of an A4 portrait page,
    #: ``"slip"`` emits the 210 x 105 mm slip alone.
    page: str = "a4"
    #: Style of the separation lines: ``none``, ``solid``, ``dashed`` or
    #: ``dotted`` (IG QR-bill 3.7).
    separator: str = "solid"
    #: Draw the scissors symbol on the separation lines.
    scissors: bool = True
    #: Print "Separate before paying in" above the horizontal separation line
    #: instead of relying on the scissors symbol alone.
    separator_text: bool = False
    #: Print the country code even for Swiss and Liechtenstein addresses.
    force_country_prefix: bool = False

    def resolved_language(self) -> str:
        value = self.language
        return value.value if isinstance(value, Language) else str(value).lower()


@dataclass
class _Block:
    """One heading with its value lines, optionally followed by a blank box."""

    label: str
    lines: list[str] = field(default_factory=list)
    box: tuple[float, float, float, float] | None = None  # x, width, height, offset


# ---------------------------------------------------------------------------
# text fitting
# ---------------------------------------------------------------------------
def _fit(text: str, width: float, font: FontFamily, size_pt: float, bold: bool = False) -> str:
    """Shorten ``text`` with an ellipsis until it fits into ``width``."""
    if not text or font.string_width_mm(text, size_pt, bold) <= width:
        return text
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        candidate = text[:middle].rstrip() + ELLIPSIS
        if font.string_width_mm(candidate, size_pt, bold) <= width:
            low = middle
        else:
            high = middle - 1
    return text[:low].rstrip() + ELLIPSIS


#: Structured billing information carries no blanks; the Style Guide breaks
#: it between Swico tag groups, keeping the slash that separates them at the
#: end of the line (page index 18 and 21: "//S1/10/10201409/11/170309/20/
#: 14000000/" followed by "30/106017086").
_SWICO_TOKEN = re.compile(r"//[A-Za-z0-9]{2}/|[^/]+/[^/]*/?|[^/]+/?|/")
_WORD_TOKEN = re.compile(r"\S+\s*|\s+")


def _tokens(text: str) -> list[str]:
    """Split ``text`` into the chunks a line break may fall between."""
    if text.startswith("//"):
        tokens = _SWICO_TOKEN.findall(text)
        if "".join(tokens) == text:
            return tokens
    return _WORD_TOKEN.findall(text)


def _longest_prefix(
    text: str, width: float, font: FontFamily, size_pt: float, bold: bool
) -> int:
    """Length of the longest prefix of ``text`` that fits into ``width``."""
    low, high = 1, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if font.string_width_mm(text[:middle].rstrip(), size_pt, bold) <= width:
            low = middle
        else:
            high = middle - 1
    return low


def _wrap(
    text: str,
    width: float,
    font: FontFamily,
    size_pt: float,
    max_lines: int,
    bold: bool = False,
) -> list[str]:
    """Break ``text`` into at most ``max_lines`` lines of at most ``width``.

    Whatever does not fit is appended to the last line and shortened there, so
    that no content silently disappears without an ellipsis.
    """
    if not text:
        return []
    tokens = _tokens(text)
    lines: list[str] = []
    current = ""
    index = 0
    while index < len(tokens) and len(lines) < max_lines:
        token = tokens[index]
        if not current:
            if font.string_width_mm(token.rstrip(), size_pt, bold) > width:
                cut = _longest_prefix(token, width, font, size_pt, bold)
                lines.append(token[:cut])
                tokens[index] = token[cut:]
                continue
            current = token
            index += 1
            continue
        candidate = current + token
        if font.string_width_mm(candidate.rstrip(), size_pt, bold) <= width:
            current = candidate
            index += 1
            continue
        lines.append(current)
        current = ""
    if current and len(lines) < max_lines:
        lines.append(current)
        current = ""
    leftover = current + "".join(tokens[index:])
    if leftover.strip() and lines:
        lines[-1] += leftover
    return [_fit(line.rstrip(), width, font, size_pt, bold) for line in lines]


def _address_block_lines(
    address: Address,
    width: float,
    font: FontFamily,
    size_pt: float,
    drop_street: bool,
    force_country: bool,
) -> list[str]:
    """Render an address into printable, width-fitted lines."""
    raw = address_lines(address, force_country=force_country)
    if not raw:
        return []
    name, rest = raw[0], raw[1:]
    if drop_street and len(rest) > 1:
        rest = rest[-1:]
    lines = _wrap(name, width, font, size_pt, max_lines=2)
    lines += [_fit(line, width, font, size_pt) for line in rest]
    return lines


# ---------------------------------------------------------------------------
# block flow
# ---------------------------------------------------------------------------
def _corner_marks(x: float, y: float, width: float, height: float) -> list[Rect]:
    """Return the eight bars that mark the corners of a blank field."""
    length = L.CORNER_MARK_LENGTH
    thickness = L.CORNER_MARK_WIDTH
    right = x + width
    bottom = y + height
    return [
        Rect(x, y, length, thickness),
        Rect(x, y, thickness, length),
        Rect(right - length, y, length, thickness),
        Rect(right - thickness, y, thickness, length),
        Rect(x, bottom - thickness, length, thickness),
        Rect(x, bottom - length, thickness, length),
        Rect(right - length, bottom - thickness, length, thickness),
        Rect(right - thickness, bottom - length, thickness, length),
    ]


def _flow(
    blocks: Sequence[_Block],
    x: float,
    first_baseline: float,
    leading: float,
    label_pt: float,
    value_pt: float,
) -> tuple[list[object], float]:
    """Lay out ``blocks`` downwards; return the items and the content bottom."""
    items: list[object] = []
    y = first_baseline
    bottom = first_baseline
    for index, block in enumerate(blocks):
        if index:
            y += leading  # one blank line between blocks
        items.append(Text(x, y, block.label, label_pt, bold=True))
        label_baseline = y
        y += leading
        for line in block.lines:
            items.append(Text(x, y, line, value_pt))
            y += leading
        if block.box is not None:
            box_x, box_width, box_height, offset = block.box
            top = label_baseline + offset
            items.extend(_corner_marks(box_x, top, box_width, box_height))
            y = max(y, top + box_height)
        bottom = max(bottom, y)
    return items, bottom


# ---------------------------------------------------------------------------
# receipt
# ---------------------------------------------------------------------------
def _receipt_blocks(
    bill: QRBill,
    lang: str,
    font: FontFamily,
    drop_creditor_street: bool,
    drop_debtor_street: bool,
    force_country: bool,
) -> list[_Block]:
    width = L.RECEIPT_RIGHT - L.RECEIPT_LEFT
    size = L.RECEIPT_VALUE_PT
    blocks = [
        _Block(
            translate("account_payable_to", lang),
            [_fit(format_iban(bill.account), width, font, size)]
            + _address_block_lines(
                bill.creditor, width, font, size, drop_creditor_street, force_country
            ),
        )
    ]
    reference = format_display_reference(bill)
    if reference:
        blocks.append(
            _Block(translate("reference", lang), [_fit(reference, width, font, size)])
        )
    if bill.debtor.is_empty:
        blocks.append(
            _Block(
                translate("payable_by_name_address", lang),
                box=(
                    L.RECEIPT_DEBTOR_BOX[0],
                    L.RECEIPT_DEBTOR_BOX[1],
                    L.RECEIPT_DEBTOR_BOX[2],
                    L.DEBTOR_BOX_TOP_OFFSET_RECEIPT,
                ),
            )
        )
    else:
        blocks.append(
            _Block(
                translate("payable_by", lang),
                _address_block_lines(
                    bill.debtor, width, font, size, drop_debtor_street, force_country
                ),
            )
        )
    return blocks


def _receipt_items(
    bill: QRBill, options: PrintOptions, font: FontFamily, lang: str
) -> list[object]:
    items: list[object] = [
        Text(
            L.RECEIPT_LEFT,
            L.RECEIPT_TITLE_TOP + L.FIRST_BASELINE_OFFSET,
            translate("receipt", lang),
            L.RECEIPT_TITLE_PT,
            bold=True,
        )
    ]

    # IG 3.6.2: if the information section overflows, the street and building
    # number may be omitted, first from the debtor, then from the creditor.
    for drop_debtor, drop_creditor in ((False, False), (True, False), (True, True)):
        blocks = _receipt_blocks(
            bill, lang, font, drop_creditor, drop_debtor, options.force_country_prefix
        )
        block_items, bottom = _flow(
            blocks,
            L.RECEIPT_LEFT,
            L.RECEIPT_INFO_TOP + L.FIRST_BASELINE_OFFSET,
            L.RECEIPT_LEADING,
            L.RECEIPT_LABEL_PT,
            L.RECEIPT_VALUE_PT,
        )
        if bottom <= L.RECEIPT_AMOUNT_TOP:
            break
    else:
        raise LayoutOverflow(
            f"the receipt information section needs {bottom:.1f} mm but ends "
            f"at {L.RECEIPT_AMOUNT_TOP} mm, even after dropping the street "
            f"lines"
        )
    items.extend(block_items)

    items.extend(
        _amount_section(
            bill,
            lang,
            left=L.RECEIPT_LEFT,
            section_top=L.RECEIPT_AMOUNT_TOP,
            label_pt=L.RECEIPT_LABEL_PT,
            value_pt=L.RECEIPT_VALUE_PT,
            label_offset=L.AMOUNT_LABEL_OFFSET,
            blank_label_offset=L.AMOUNT_LABEL_OFFSET_BLANK_RECEIPT,
            box=L.RECEIPT_AMOUNT_BOX,
        )
    )

    items.append(
        Text(
            L.RECEIPT_RIGHT,
            L.RECEIPT_ACCEPTANCE_TOP + L.FIRST_BASELINE_OFFSET,
            translate("acceptance_point", lang),
            L.RECEIPT_LABEL_PT,
            bold=True,
            anchor="end",
        )
    )
    return items


# ---------------------------------------------------------------------------
# payment part
# ---------------------------------------------------------------------------
def _payment_part_blocks(
    bill: QRBill,
    lang: str,
    font: FontFamily,
    value_pt: float,
    message_lines: int,
    drop_street: bool,
    force_country: bool,
) -> list[_Block]:
    width = L.PP_INFO_RIGHT - L.PP_INFO_LEFT
    blocks = [
        _Block(
            translate("account_payable_to", lang),
            [_fit(format_iban(bill.account), width, font, value_pt)]
            + _address_block_lines(
                bill.creditor, width, font, value_pt, drop_street, force_country
            ),
        )
    ]
    reference = format_display_reference(bill)
    if reference:
        blocks.append(
            _Block(
                translate("reference", lang),
                [_fit(reference, width, font, value_pt)],
            )
        )

    additional: list[str] = []
    if bill.unstructured_message:
        additional += _wrap(
            bill.unstructured_message, width, font, value_pt, message_lines
        )
    remaining = message_lines - len(additional)
    if bill.billing_information:
        if remaining > 0:
            additional += _wrap(
                bill.billing_information, width, font, value_pt, remaining
            )
        elif additional:
            # No room left: mark the omission instead of dropping the billing
            # information without a trace (IG 3.5.4).
            additional[-1] = _fit(
                additional[-1] + " " + bill.billing_information,
                width,
                font,
                value_pt,
            )
    if additional:
        blocks.append(_Block(translate("additional_information", lang), additional))

    if bill.debtor.is_empty:
        blocks.append(
            _Block(
                translate("payable_by_name_address", lang),
                box=(
                    L.PP_DEBTOR_BOX[0],
                    L.PP_DEBTOR_BOX[1],
                    L.PP_DEBTOR_BOX[2],
                    L.DEBTOR_BOX_TOP_OFFSET_PP,
                ),
            )
        )
    else:
        blocks.append(
            _Block(
                translate("payable_by", lang),
                _address_block_lines(
                    bill.debtor, width, font, value_pt, drop_street, force_country
                ),
            )
        )
    return blocks


def _payment_part_items(
    bill: QRBill, options: PrintOptions, font: FontFamily, lang: str
) -> list[object]:
    items: list[object] = [
        Text(
            L.PP_LEFT_COLUMN_LEFT,
            L.PP_TITLE_TOP + L.FIRST_BASELINE_OFFSET,
            translate("payment_part", lang),
            L.PP_TITLE_PT,
            bold=True,
        )
    ]
    items.extend(
        qr_items(bill.payload(), L.PP_LEFT_COLUMN_LEFT, L.PP_QR_TOP, L.QR_SIZE)
    )

    # Reduction order: shorten the additional information as far as one line
    # before touching the font size, and only give up the street lines last.
    # IG 3.5.4 requires marking shortened content, and 3.6.2 permits a smaller
    # font and dropping the street; it does not order the two, so keeping the
    # recommended 10 pt for as long as possible is this package's choice.
    attempts = [
        (value_pt, message_lines, drop_street)
        for drop_street in (False, True)
        for value_pt in (10.0, 9.0, 8.0)
        for message_lines in (99, 4, 3, 2, 1)
    ]
    block_items: list[object] = []
    for value_pt, message_lines, drop_street in attempts:
        blocks = _payment_part_blocks(
            bill,
            lang,
            font,
            value_pt,
            message_lines,
            drop_street,
            options.force_country_prefix,
        )
        block_items, bottom = _flow(
            blocks,
            L.PP_INFO_LEFT,
            L.PP_TITLE_TOP + L.FIRST_BASELINE_OFFSET,
            L.pt_to_mm(value_pt + 1.0),
            value_pt - 2.0,
            value_pt,
        )
        if bottom <= L.PP_INFO_BOTTOM:
            break
    else:
        raise LayoutOverflow(
            f"the payment part information section needs {bottom:.1f} mm but "
            f"ends at {L.PP_INFO_BOTTOM} mm, even at the smallest permitted "
            f"font size"
        )
    items.extend(block_items)

    items.extend(
        _amount_section(
            bill,
            lang,
            left=L.PP_LEFT_COLUMN_LEFT,
            section_top=L.PP_AMOUNT_TOP,
            label_pt=L.PP_LABEL_PT,
            value_pt=L.PP_VALUE_PT,
            label_offset=L.AMOUNT_LABEL_OFFSET,
            blank_label_offset=L.AMOUNT_LABEL_OFFSET_BLANK_PP,
            box=L.PP_AMOUNT_BOX,
        )
    )
    items.extend(_further_information(bill, font))
    return items


def _amount_section(
    bill: QRBill,
    lang: str,
    left: float,
    section_top: float,
    label_pt: float,
    value_pt: float,
    label_offset: float,
    blank_label_offset: float,
    box: tuple[float, float, float, float],
) -> list[object]:
    """Currency and amount, or currency and a blank amount field."""
    label_baseline = section_top + L.FIRST_BASELINE_OFFSET
    value_baseline = label_baseline + L.AMOUNT_VALUE_OFFSET
    blank = bill.amount is None
    offset = blank_label_offset if blank else label_offset

    items: list[object] = [
        Text(left, label_baseline, translate("currency", lang), label_pt, bold=True),
        Text(
            left + offset, label_baseline, translate("amount", lang), label_pt, bold=True
        ),
        Text(left, value_baseline, bill.currency, value_pt),
    ]
    if blank:
        items.extend(_corner_marks(*box))
    else:
        items.append(
            Text(
                left + label_offset,
                value_baseline,
                format_display_amount(bill.amount),
                value_pt,
            )
        )
    return items


def _further_information(bill: QRBill, font: FontFamily) -> list[object]:
    """The alternative procedures, printed below the amount section."""
    items: list[object] = []
    width = L.PP_INFO_RIGHT - L.PP_LEFT_COLUMN_LEFT
    size = L.FURTHER_INFO_PT
    for index, procedure in enumerate(bill.alternative_procedures[:2]):
        baseline = (
            L.PP_FURTHER_INFO_TOP
            + L.FIRST_BASELINE_OFFSET
            + index * L.FURTHER_INFO_LEADING
        )
        name, rest = _split_procedure(procedure)
        name_width = font.string_width_mm(name, size, bold=True)
        items.append(Text(L.PP_LEFT_COLUMN_LEFT, baseline, name, size, bold=True))
        if rest:
            items.append(
                Text(
                    L.PP_LEFT_COLUMN_LEFT + name_width,
                    baseline,
                    _fit(rest, width - name_width, font, size),
                    size,
                )
            )
    return items


def _split_procedure(procedure: str) -> tuple[str, str]:
    """Split an alternative procedure into its bold name and the rest.

    The guidelines define the element as "procedure name + separator +
    procedure specific data"; the Style Guide prints the name in bold.
    """
    for index, char in enumerate(procedure):
        if char in " /:":
            return procedure[:index], procedure[index:]
    return procedure, ""


# ---------------------------------------------------------------------------
# separation lines
# ---------------------------------------------------------------------------
#: Line width of the separation lines, in millimetres.  The guidelines do not
#: prescribe one; these are the values of the reference implementation, given
#: there in typographic points.
_SEPARATOR_WIDTH = {
    "solid": L.pt_to_mm(0.5),
    "dashed": L.pt_to_mm(0.6),
    "dotted": L.pt_to_mm(0.75),
}


def _separator_items(options: PrintOptions, lang: str, on_a4: bool) -> list[object]:
    style = options.separator
    if style == "none":
        return []
    if style not in _SEPARATOR_WIDTH:
        raise ValueError(
            f"unknown separator style {style!r}; use none, solid, dashed or dotted"
        )
    width = _SEPARATOR_WIDTH[style]
    items: list[object] = []
    gap = 3.0
    # IG 3.7 allows the notice "Separate before paying in" *above the
    # horizontal line* as an alternative to the scissors symbol there.  The
    # vertical line has no room for a notice, so it keeps its scissors.
    scissors = options.scissors
    horizontal_scissors = scissors and not options.separator_text

    if scissors:
        items.append(
            Line(L.RECEIPT_WIDTH, 0, L.RECEIPT_WIDTH, L.SLIP_HEIGHT - 8.0, width, style)
        )
        items.append(
            Line(
                L.RECEIPT_WIDTH,
                L.SLIP_HEIGHT - 8.0 + gap,
                L.RECEIPT_WIDTH,
                L.SLIP_HEIGHT,
                width,
                style,
            )
        )
        items.append(Scissors(L.RECEIPT_WIDTH, L.SLIP_HEIGHT - 5.0, angle=0.0))
    else:
        items.append(Line(L.RECEIPT_WIDTH, 0, L.RECEIPT_WIDTH, L.SLIP_HEIGHT, width, style))

    if on_a4:
        if horizontal_scissors:
            items.append(Line(0, 0, L.MARGIN, 0, width, style))
            items.append(Line(L.MARGIN + gap, 0, L.SLIP_WIDTH, 0, width, style))
            items.append(Scissors(L.MARGIN, 0, angle=90.0))
        else:
            items.append(Line(0, 0, L.SLIP_WIDTH, 0, width, style))
        if options.separator_text:
            items.append(
                Text(
                    0.0,
                    -1.0,
                    translate("separate_before_paying_in", lang),
                    L.FURTHER_INFO_PT,
                )
            )
    return items


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------
def _translate_items(items: Iterable[object], dx: float, dy: float) -> list[object]:
    """Move a display list; every primitive is a frozen dataclass."""
    moved: list[object] = []
    for item in items:
        if isinstance(item, Line):
            moved.append(
                replace(
                    item,
                    x1=item.x1 + dx,
                    y1=item.y1 + dy,
                    x2=item.x2 + dx,
                    y2=item.y2 + dy,
                )
            )
        else:
            moved.append(replace(item, x=item.x + dx, y=item.y + dy))
    return moved


def layout_bill(bill: QRBill, options: PrintOptions | None = None) -> Drawing:
    """Lay out ``bill`` and return the resulting display list."""
    options = options or PrintOptions()
    font = resolve_font(options.font_family)
    lang = options.resolved_language()

    slip_items: list[object] = []
    slip_items.extend(_receipt_items(bill, options, font, lang))
    slip_items.extend(_payment_part_items(bill, options, font, lang))

    on_a4 = options.page == "a4"
    if on_a4:
        drawing = Drawing(L.A4_WIDTH, L.A4_HEIGHT)
        offset_y = L.A4_HEIGHT - L.SLIP_HEIGHT
    elif options.page == "slip":
        drawing = Drawing(L.SLIP_WIDTH, L.SLIP_HEIGHT)
        offset_y = 0.0
    else:
        raise ValueError(f"unknown page format {options.page!r}; use 'a4' or 'slip'")

    slip_items.extend(_separator_items(options, lang, on_a4))
    drawing.extend(_translate_items(slip_items, 0.0, offset_y))
    return drawing
