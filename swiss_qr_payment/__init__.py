"""Generator for the Swiss QR-bill (QR-Rechnung / QR-facture / QR-fattura).

The package implements the *Swiss Implementation Guidelines QR-bill* v2.3 /
v2.4 and the *Style Guide QR-bill* v1.1 published by SIX Interbank Clearing:
it builds the Swiss QR Code payload, validates every rule of the standard and
prints the payment part and receipt to PDF, SVG or PNG.

Typical use::

    from swiss_qr_payment import Address, QRBill, PrintOptions, generate

    bill = QRBill(
        account="CH4431999123000889012",
        creditor=Address("Max Muster & Söhne", "Musterstrasse", "123",
                         "8000", "Seldwyla", "CH"),
        amount="1949.75",
        currency="CHF",
        debtor=Address("Simon Muster", "Musterstrasse", "1",
                       "8000", "Seldwyla", "CH"),
        reference="210000000003139471430009017",
        unstructured_message="Order from 15.06.2020",
    )
    generate(bill, "bill.pdf", PrintOptions(language="de"))
"""

from __future__ import annotations

from .draw import PrintOptions, layout_bill
from .drawing import Drawing
from .model import Address, Language, QRBill, ReferenceType
from .payload import decode, encode
from .render import render, render_pdf, render_png, render_svg
from .validation import ValidationError, ValidationMessage, ensure_valid, validate

__all__ = [
    "Address",
    "QRBill",
    "PrintOptions",
    "Language",
    "ReferenceType",
    "Drawing",
    "generate",
    "layout_bill",
    "encode",
    "decode",
    "validate",
    "ensure_valid",
    "ValidationError",
    "ValidationMessage",
    "render",
    "render_pdf",
    "render_svg",
    "render_png",
]

__version__ = "1.0.0"


def generate(
    bill: QRBill,
    path: str,
    options: PrintOptions | None = None,
    check: bool = True,
    dpi: int = 300,
) -> str:
    """Validate ``bill``, lay it out and write it to ``path``.

    The output format follows the file extension: ``.pdf``, ``.svg`` or
    ``.png``.  Set ``check=False`` to skip validation, for instance to render
    a deliberately invalid bill for testing.
    """
    if check:
        ensure_valid(bill)
    options = options or PrintOptions()
    drawing = layout_bill(bill, options)
    return render(drawing, path, options.font_family, dpi=dpi)
