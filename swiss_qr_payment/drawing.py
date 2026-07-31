"""Device independent drawing primitives.

The layout engine emits a :class:`Drawing`: a flat, ordered list of
primitives in millimetres with the origin in the top left corner and y
pointing downwards.  Backends translate that list into PDF, SVG or PNG.

Keeping the layout free of any output format has a practical benefit: the
verification harness can assert positions on the display list directly,
without having to parse a rendered file first.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Sequence

__all__ = [
    "Text",
    "Rect",
    "Line",
    "Scissors",
    "Drawing",
    "SCISSORS_BLADE_PATH",
    "scissors_path",
]

Anchor = Literal["start", "end"]
LineStyle = Literal["solid", "dashed", "dotted"]


@dataclass(frozen=True)
class Text:
    """A single run of text; ``y`` is the baseline."""

    x: float
    y: float
    text: str
    size_pt: float
    bold: bool = False
    anchor: Anchor = "start"


@dataclass(frozen=True)
class Rect:
    """A filled rectangle."""

    x: float
    y: float
    width: float
    height: float
    white: bool = False


@dataclass(frozen=True)
class Line:
    """A stroked straight line."""

    x1: float
    y1: float
    x2: float
    y2: float
    width: float
    style: LineStyle = "solid"


@dataclass(frozen=True)
class Scissors:
    """The scissors symbol, centred on ``(x, y)`` and rotated by ``angle``."""

    x: float
    y: float
    angle: float = 0.0  # degrees, clockwise
    size: float = 3.0


@dataclass
class Drawing:
    """An ordered display list plus the size of the medium."""

    width: float
    height: float
    items: list[object] = field(default_factory=list)

    def extend(self, items: Sequence[object]) -> None:
        self.items.extend(items)


# ---------------------------------------------------------------------------
# Scissors outline.
#
# One blade of the symbol as a path in a 476-unit square, drawn twice (the
# second copy mirrored).  The outline is taken verbatim from the MIT licensed
# reference implementation "SwissQRBill" by Manuel Bleichenbacher
# (net.codecrete.qrbill.generator.BillLayout#drawScissorsBlade) so that the
# printed symbol matches the one used on real QR-bills.
#
# Entries are ("M", x, y), ("L", x, y), ("C", x1, y1, x2, y2, x, y) or ("Z",).
# ---------------------------------------------------------------------------
SCISSORS_BLADE_PATH: tuple[tuple, ...] = (
    ("M", 46.48, 126.784),
    ("C", 34.824, 107.544, 28.0, 87.924, 28.0, 59.0),
    ("C", 28.0, 36.88, 33.387, 16.436, 42.507, -0.124),
    ("L", 242.743, 326.63),
    ("C", 246.359, 332.53, 254.836, 334.776, 265.31, 328.678),
    ("C", 276.973, 321.89, 290.532, 318.0, 305.0, 318.0),
    ("C", 348.63, 318.0, 384.0, 353.37, 384.0, 397.0),
    ("C", 384.0, 440.63, 348.63, 476.0, 305.0, 476.0),
    ("C", 278.066, 476.0, 254.28, 462.521, 240.02, 441.94),
    ("L", 46.48, 126.785),
    ("Z",),
    ("M", 303.5, 446.0),
    ("C", 330.286, 446.0, 352.0, 424.286, 352.0, 397.5),
    ("C", 352.0, 370.714, 330.286, 349.0, 303.5, 349.0),
    ("C", 276.714, 349.0, 255.0, 370.714, 255.0, 397.5),
    ("C", 255.0, 424.286, 276.714, 446.0, 303.5, 446.0),
    ("Z",),
)

#: Placement of one blade relative to the anchor point, as a fraction of the
#: symbol size (also from the reference implementation).
_BLADE_X_OFFSET = 0.36
_BLADE_Y_OFFSET = -1.05
_BLADE_UNITS = 476.0


def scissors_path(mark: Scissors) -> list[tuple]:
    """Expand a :class:`Scissors` into path commands in millimetres.

    The result uses the same y-downwards coordinate system as the rest of the
    display list, so every backend can draw it without further conversion.
    """
    import math

    angle = math.radians(mark.angle)
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    scale = mark.size / _BLADE_UNITS

    commands: list[tuple] = []
    for mirrored in (False, True):
        offset_x = _BLADE_X_OFFSET * mark.size * (1.0 if mirrored else -1.0)
        offset_y = _BLADE_Y_OFFSET * mark.size
        scale_x = -scale if mirrored else scale

        def place(px: float, py: float) -> tuple[float, float]:
            # scale, then translate inside the rotated frame
            local_x = px * scale_x + offset_x
            local_y = py * scale + offset_y
            # rotate counter-clockwise in a y-upwards frame, then flip to the
            # y-downwards coordinates of the display list
            rotated_x = local_x * cos_a - local_y * sin_a
            rotated_y = local_x * sin_a + local_y * cos_a
            return mark.x + rotated_x, mark.y - rotated_y

        for command in SCISSORS_BLADE_PATH:
            head = command[0]
            if head == "Z":
                commands.append(("Z",))
                continue
            points = [place(command[i], command[i + 1]) for i in range(1, len(command), 2)]
            flat: list[float] = [value for point in points for value in point]
            commands.append((head, *flat))
    return commands
