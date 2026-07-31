"""Rendering backends: PDF, SVG and PNG.

All three consume the same display list, so the three outputs are guaranteed
to describe the same geometry.  The PDF backend embeds the typeface, which
makes it the reference output: it looks identical no matter which fonts the
reader happens to have installed.
"""

from __future__ import annotations

import io
import os
from xml.sax.saxutils import escape

from reportlab.pdfgen import canvas as pdfcanvas

from .drawing import Drawing, Line, Rect, Scissors, Text, scissors_path
from .fonts import MM_TO_PT, PT_TO_MM, FontFamily, resolve_font

__all__ = ["render_pdf", "render_svg", "render_png", "render"]

#: Dash pattern of a stroked line, as multiples of its own width.
_DASH_PATTERNS = {
    "solid": None,
    "dashed": (4.0, 4.0),
    "dotted": (0.0, 3.0),
}


def _dash(style: str, width: float) -> list[float] | None:
    pattern = _DASH_PATTERNS[style]
    if pattern is None:
        return None
    return [factor * width for factor in pattern]


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
def render_pdf(drawing: Drawing, font: FontFamily, title: str = "Swiss QR-bill") -> bytes:
    """Render ``drawing`` into a single page PDF."""
    buffer = io.BytesIO()
    page_width = drawing.width * MM_TO_PT
    page_height = drawing.height * MM_TO_PT
    pdf = pdfcanvas.Canvas(
        buffer,
        pagesize=(page_width, page_height),
        # Without this the unused default typeface would end up in the page
        # resources, and a QR-bill may only carry the permitted fonts.
        initialFontName=font.regular,
        initialFontSize=10,
    )
    pdf.setTitle(title)
    pdf.setCreator("swiss_qr_payment")

    def to_pt(value: float) -> float:
        return value * MM_TO_PT

    def flip(value: float) -> float:
        return (drawing.height - value) * MM_TO_PT

    for item in drawing.items:
        if isinstance(item, Rect):
            pdf.setFillColorRGB(1, 1, 1) if item.white else pdf.setFillColorRGB(0, 0, 0)
            pdf.rect(
                to_pt(item.x),
                flip(item.y + item.height),
                to_pt(item.width),
                to_pt(item.height),
                stroke=0,
                fill=1,
            )
        elif isinstance(item, Text):
            pdf.setFillColorRGB(0, 0, 0)
            pdf.setFont(font.ps_name(item.bold), item.size_pt)
            if item.anchor == "end":
                pdf.drawRightString(to_pt(item.x), flip(item.y), item.text)
            else:
                pdf.drawString(to_pt(item.x), flip(item.y), item.text)
        elif isinstance(item, Line):
            pdf.setStrokeColorRGB(0, 0, 0)
            pdf.setLineWidth(to_pt(item.width))
            pattern = _dash(item.style, item.width)
            if pattern is None:
                pdf.setDash()
            else:
                pdf.setLineCap(1 if item.style == "dotted" else 0)
                pdf.setDash([to_pt(value) for value in pattern])
            pdf.line(to_pt(item.x1), flip(item.y1), to_pt(item.x2), flip(item.y2))
            pdf.setDash()
            pdf.setLineCap(0)
        elif isinstance(item, Scissors):
            pdf.setFillColorRGB(0, 0, 0)
            path = pdf.beginPath()
            for command in scissors_path(item):
                head = command[0]
                if head == "M":
                    path.moveTo(to_pt(command[1]), flip(command[2]))
                elif head == "L":
                    path.lineTo(to_pt(command[1]), flip(command[2]))
                elif head == "C":
                    path.curveTo(
                        to_pt(command[1]),
                        flip(command[2]),
                        to_pt(command[3]),
                        flip(command[4]),
                        to_pt(command[5]),
                        flip(command[6]),
                    )
                else:
                    path.close()
            pdf.drawPath(path, stroke=0, fill=1)
        else:  # pragma: no cover - defensive
            raise TypeError(f"cannot render {item!r}")

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# SVG
# ---------------------------------------------------------------------------
def render_svg(drawing: Drawing, font: FontFamily) -> str:
    """Render ``drawing`` into a standalone SVG document with mm units."""
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" '
        f'width="{drawing.width}mm" height="{drawing.height}mm" '
        f'viewBox="0 0 {drawing.width} {drawing.height}">',
        f'<rect width="{drawing.width}" height="{drawing.height}" fill="#ffffff"/>',
    ]
    family = escape(font.name)

    for item in drawing.items:
        if isinstance(item, Rect):
            colour = "#ffffff" if item.white else "#000000"
            parts.append(
                f'<rect x="{item.x:.4f}" y="{item.y:.4f}" '
                f'width="{item.width:.4f}" height="{item.height:.4f}" '
                f'fill="{colour}"/>'
            )
        elif isinstance(item, Text):
            anchor = "end" if item.anchor == "end" else "start"
            weight = ' font-weight="bold"' if item.bold else ""
            parts.append(
                f'<text x="{item.x:.4f}" y="{item.y:.4f}" '
                f'font-family="{family}" font-size="{item.size_pt * PT_TO_MM:.4f}"'
                f'{weight} text-anchor="{anchor}" fill="#000000" '
                f'xml:space="preserve">{escape(item.text)}</text>'
            )
        elif isinstance(item, Line):
            pattern = _dash(item.style, item.width)
            dash = ""
            if pattern is not None:
                dash = (
                    f' stroke-dasharray="{pattern[0]:.4f} {pattern[1]:.4f}"'
                    f' stroke-linecap="{"round" if item.style == "dotted" else "butt"}"'
                )
            parts.append(
                f'<line x1="{item.x1:.4f}" y1="{item.y1:.4f}" '
                f'x2="{item.x2:.4f}" y2="{item.y2:.4f}" '
                f'stroke="#000000" stroke-width="{item.width:.4f}"{dash}/>'
            )
        elif isinstance(item, Scissors):
            data = []
            for command in scissors_path(item):
                head = command[0]
                if head == "Z":
                    data.append("Z")
                else:
                    numbers = " ".join(f"{value:.4f}" for value in command[1:])
                    data.append(f"{head} {numbers}")
            parts.append(f'<path d="{" ".join(data)}" fill="#000000"/>')
        else:  # pragma: no cover - defensive
            raise TypeError(f"cannot render {item!r}")

    parts.append("</svg>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# PNG
# ---------------------------------------------------------------------------
def render_png(drawing: Drawing, font: FontFamily, dpi: int = 300) -> bytes:
    """Rasterise the PDF rendering at ``dpi`` dots per inch."""
    try:
        import fitz
    except ImportError as error:  # pragma: no cover - depends on the install
        raise ImportError(
            "PNG output needs PyMuPDF; install it with "
            "'pip install swiss-qr-payment[png]'"
        ) from error

    document = fitz.open(stream=render_pdf(drawing, font), filetype="pdf")
    pixmap = document[0].get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    return pixmap.tobytes("png")


# ---------------------------------------------------------------------------
# dispatch
# ---------------------------------------------------------------------------
def render(
    drawing: Drawing,
    path: str,
    font_family: str | FontFamily = "Liberation Sans",
    dpi: int = 300,
) -> str:
    """Write ``drawing`` to ``path``; the format follows the file extension."""
    font = font_family if isinstance(font_family, FontFamily) else resolve_font(font_family)
    extension = os.path.splitext(path)[1].lower()
    if extension == ".pdf":
        data: bytes | str = render_pdf(drawing, font)
    elif extension == ".svg":
        data = render_svg(drawing, font)
    elif extension == ".png":
        data = render_png(drawing, font, dpi=dpi)
    else:
        raise ValueError(f"unsupported output format {extension!r}; use .pdf, .svg or .png")

    mode = "w" if isinstance(data, str) else "wb"
    encoding = "utf-8" if isinstance(data, str) else None
    with open(path, mode, encoding=encoding) as handle:
        handle.write(data)
    return path
