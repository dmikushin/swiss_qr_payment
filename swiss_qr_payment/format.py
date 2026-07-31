"""Formatting of QR-bill values for the printed slip.

The guidelines prescribe a different presentation on paper than in the QR
code payload: the IBAN and the references are grouped, the amount uses a
blank as thousands separator, and addresses are laid out on up to three
lines (IG QR-bill 3.5.4 and 2.12).
"""

from __future__ import annotations

from decimal import Decimal

from .checksum import format_creditor_reference, format_iban, format_qr_reference
from .model import Address, QRBill, ReferenceType

__all__ = [
    "format_display_amount",
    "format_display_reference",
    "address_lines",
    "ELLIPSIS",
]

#: IG QR-bill 3.5.4: shortened content must be marked with an ellipsis at the
#: end.  The guidelines spell it as three full stops; U+2026 is not part of
#: the permitted character set.
ELLIPSIS = "..."

#: Countries whose code is not printed in front of the postal code.
_DOMESTIC = ("CH", "LI")


def format_display_amount(amount: Decimal | None) -> str:
    """Format an amount for printing, e.g. ``1 949.75``.

    Thousands are separated by a blank, the decimal separator is a full stop
    and two decimal places are always shown.
    """
    if amount is None:
        return ""
    integral, _, fraction = f"{amount:.2f}".partition(".")
    sign = ""
    if integral.startswith("-"):
        sign, integral = "-", integral[1:]
    groups = []
    while len(integral) > 3:
        groups.insert(0, integral[-3:])
        integral = integral[:-3]
    groups.insert(0, integral)
    return f"{sign}{' '.join(groups)}.{fraction}"


def format_display_reference(bill: QRBill) -> str:
    """Format the reference for printing, or an empty string when there is none.

    A QR reference is printed in blocks of five, starting with the two
    remaining characters; a Creditor Reference in blocks of four.
    """
    reference_type = bill.effective_reference_type
    if reference_type is ReferenceType.NON or not bill.reference:
        return ""
    if reference_type is ReferenceType.QRR:
        return format_qr_reference(bill.reference)
    return format_creditor_reference(bill.reference)


def address_lines(address: Address, force_country: bool = False) -> list[str]:
    """Return the printable lines of ``address``.

    ``[name, street + building number, [country-]postal code + town]``.
    Empty components are dropped.  The country code is prefixed for addresses
    outside Switzerland and Liechtenstein, following the convention used by
    SIX itself (``CH-8021 Zurich``).
    """
    if address.is_empty:
        return []
    lines = [address.name]
    street = " ".join(part for part in (address.street, address.building_number) if part)
    if street:
        lines.append(street)
    locality = " ".join(part for part in (address.postal_code, address.town) if part)
    if locality:
        if address.country and (force_country or address.country not in _DOMESTIC):
            locality = f"{address.country}-{locality}"
        lines.append(locality)
    return [line for line in lines if line]
