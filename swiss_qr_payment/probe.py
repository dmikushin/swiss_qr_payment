"""Measuring a rendered QR-bill.

The package can read its own output back: :func:`text_runs` and
:func:`vector_paths` return the geometry of a PDF page in slip-local
millimetres.  That is what makes the verification harness meaningful -- the
layout is checked against the official artwork by comparing measurements, not
by trusting the code that produced it.

Requires PyMuPDF.
"""

from __future__ import annotations

from dataclasses import dataclass

from .layout import SLIP_HEIGHT, SLIP_WIDTH

__all__ = [
    "MM",
    "TextRun",
    "VectorPath",
    "find_slip",
    "text_runs",
    "vector_paths",
]

MM = 72.0 / 25.4
_TOLERANCE = 1.5  # pt


@dataclass(frozen=True)
class TextRun:
    """A run of text with its baseline, in slip-local millimetres."""

    x: float
    baseline: float
    right: float
    size_pt: float
    font: str
    text: str

    @property
    def bold(self) -> bool:
        return "bold" in self.font.lower()


@dataclass(frozen=True)
class VectorPath:
    """The bounding box of a vector path, in slip-local millimetres."""

    x: float
    y: float
    width: float
    height: float
    kind: str
    line_width: float
    fill: tuple | None
    stroke: tuple | None


def find_slip(page) -> tuple[float, float]:
    """Return the PDF-point coordinates of the slip's top left corner.

    The slip is located by its 210 x 105 mm outline.  Some pages of the Style
    Guide draw that outline so that the path is the stroke centre line (the
    path box then falls half a line width short of the real edge), others
    draw it on the edge itself.  Whichever reading is closer to 210 x 105 mm
    wins.
    """
    want_width, want_height = SLIP_WIDTH * MM, SLIP_HEIGHT * MM
    best: tuple[float, float] | None = None
    best_error = _TOLERANCE
    for drawing in page.get_drawings():
        rect = drawing["rect"]
        stroke = (drawing.get("width") or 0.0) if drawing.get("type") != "f" else 0.0
        candidates = (
            (0.0, abs(rect.width - want_width) + abs(rect.height - want_height)),
            (
                stroke / 2.0,
                abs(rect.width + stroke - want_width)
                + abs(rect.height + stroke - want_height),
            ),
        )
        for inflate, error in candidates:
            if error < best_error:
                best_error = error
                best = (rect.x0 - inflate, rect.y0 - inflate)
    if best is None:
        # Output of this package: the slip has no outline, but the page size
        # identifies it unambiguously.
        page_width = page.rect.width / MM
        page_height = page.rect.height / MM
        if abs(page_width - SLIP_WIDTH) < 0.5 and abs(page_height - SLIP_HEIGHT) < 0.5:
            return 0.0, 0.0
        if abs(page_width - SLIP_WIDTH) < 0.5 and page_height > SLIP_HEIGHT:
            return 0.0, (page_height - SLIP_HEIGHT) * MM
        raise LookupError("no 210 x 105 mm slip outline found on this page")
    return best


def _to_mm(origin: tuple[float, float], x: float, y: float) -> tuple[float, float]:
    return (x - origin[0]) / MM, (y - origin[1]) / MM


def text_runs(page, origin: tuple[float, float], margin: float = 8.0) -> list[TextRun]:
    """Return every text run whose baseline lies on or near the slip."""
    runs: list[TextRun] = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                x, _ = _to_mm(origin, span["bbox"][0], span["bbox"][1])
                right, _ = _to_mm(origin, span["bbox"][2], span["bbox"][1])
                _, baseline = _to_mm(origin, span["bbox"][0], span["origin"][1])
                if right < -margin or x > SLIP_WIDTH + margin:
                    continue
                if baseline < -margin or baseline > SLIP_HEIGHT + margin:
                    continue
                runs.append(
                    TextRun(x, baseline, right, span["size"], span["font"], span["text"])
                )
    runs.sort(key=lambda run: (round(run.baseline, 2), run.x))
    return runs


def vector_paths(
    page, origin: tuple[float, float], margin: float = 8.0
) -> list[VectorPath]:
    """Return the bounding box of every vector path on or near the slip."""
    paths: list[VectorPath] = []
    for drawing in page.get_drawings():
        rect = drawing["rect"]
        x0, y0 = _to_mm(origin, rect.x0, rect.y0)
        x1, y1 = _to_mm(origin, rect.x1, rect.y1)
        if x1 < -margin or x0 > SLIP_WIDTH + margin:
            continue
        if y1 < -margin or y0 > SLIP_HEIGHT + margin:
            continue
        paths.append(
            VectorPath(
                x0,
                y0,
                x1 - x0,
                y1 - y0,
                drawing.get("type", ""),
                (drawing.get("width") or 0.0) / MM,
                drawing.get("fill"),
                drawing.get("color"),
            )
        )
    paths.sort(key=lambda path: (round(path.x, 3), round(path.y, 3)))
    return paths
