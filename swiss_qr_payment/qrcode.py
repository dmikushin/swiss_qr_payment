"""Generation of the Swiss QR Code, including the Swiss cross overlay.

Technical parameters (IG QR-bill chapter 6):

* error correction level **M**
* binary (byte) coding of the UTF-8 payload, without an ECI designator
* the smallest possible symbol version, scaled to exactly 46 x 46 mm
* a quiet space of at least four modules, 5 mm by design recommendation
* a 7 x 7 mm black and white cross in the centre
"""

from __future__ import annotations

import segno

from .drawing import Rect
from .layout import (
    QR_SIZE,
    SWISS_CROSS_BAR_LENGTH,
    SWISS_CROSS_BAR_THICKNESS,
    SWISS_CROSS_BLACK_SIZE,
    SWISS_CROSS_SIZE,
)
from .model import MAX_QR_PAYLOAD_BYTES

__all__ = ["make_symbol", "matrix_of", "qr_items", "swiss_cross_items", "MIN_MODULE_MM"]

#: IG QR-bill 6.3 -- minimum module size when printed.
MIN_MODULE_MM = 0.4


def make_symbol(payload: str) -> segno.QRCode:
    """Encode ``payload`` into the smallest QR symbol allowed for a QR-bill."""
    data = payload.encode("utf-8")
    if len(data) > MAX_QR_PAYLOAD_BYTES:
        raise ValueError(
            f"the payload is {len(data)} bytes, the Swiss QR Code holds at "
            f"most {MAX_QR_PAYLOAD_BYTES} (IG QR-bill 6.2)"
        )
    # Passing bytes keeps segno in byte mode and prevents it from emitting an
    # ECI designator, which would eat into the 997 byte budget.
    return segno.make_qr(data, error="m", boost_error=False)


def matrix_of(symbol: segno.QRCode) -> list[list[int]]:
    """Return the module matrix of ``symbol`` without any quiet zone."""
    return [list(row) for row in symbol.matrix]


def qr_items(payload: str, x: float, y: float, size: float = QR_SIZE) -> list[Rect]:
    """Return the display list of the Swiss QR Code placed at ``(x, y)``.

    Modules are merged horizontally into runs so that the resulting vector
    graphic has no hairline seams between adjacent modules.
    """
    symbol = make_symbol(payload)
    matrix = matrix_of(symbol)
    modules = len(matrix)
    step = size / modules

    items: list[Rect] = []
    for row_index, row in enumerate(matrix):
        run_start: int | None = None
        for column_index in range(modules + 1):
            dark = column_index < modules and row[column_index]
            if dark and run_start is None:
                run_start = column_index
            elif not dark and run_start is not None:
                items.append(
                    Rect(
                        x + run_start * step,
                        y + row_index * step,
                        (column_index - run_start) * step,
                        step,
                    )
                )
                run_start = None
    items.extend(swiss_cross_items(x + size / 2.0, y + size / 2.0))
    return items


def swiss_cross_items(centre_x: float, centre_y: float) -> list[Rect]:
    """Return the display list of the Swiss cross centred on the given point."""
    half_white = SWISS_CROSS_SIZE / 2.0
    half_black = SWISS_CROSS_BLACK_SIZE / 2.0
    half_long = SWISS_CROSS_BAR_LENGTH / 2.0
    half_short = SWISS_CROSS_BAR_THICKNESS / 2.0
    return [
        Rect(
            centre_x - half_white,
            centre_y - half_white,
            SWISS_CROSS_SIZE,
            SWISS_CROSS_SIZE,
            white=True,
        ),
        Rect(
            centre_x - half_black,
            centre_y - half_black,
            SWISS_CROSS_BLACK_SIZE,
            SWISS_CROSS_BLACK_SIZE,
        ),
        Rect(
            centre_x - half_long,
            centre_y - half_short,
            SWISS_CROSS_BAR_LENGTH,
            SWISS_CROSS_BAR_THICKNESS,
            white=True,
        ),
        Rect(
            centre_x - half_short,
            centre_y - half_long,
            SWISS_CROSS_BAR_THICKNESS,
            SWISS_CROSS_BAR_LENGTH,
            white=True,
        ),
    ]
