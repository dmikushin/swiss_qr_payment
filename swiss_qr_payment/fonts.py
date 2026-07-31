"""Font handling for the printed QR-bill.

IG QR-bill 3.4 permits exactly four typefaces::

    Arial, Frutiger, Helvetica, Liberation Sans

They must be black, never italic and never underlined.  Liberation Sans is
metrically compatible with Arial and freely redistributable, which makes it
the default of this package: the resulting PDF embeds the very glyphs the
guidelines ask for instead of relying on a viewer substitution.

The module also provides the text measurement used by the layout engine.
Measuring with the real font is what makes right-aligned text, line wrapping
and ellipsis truncation exact rather than approximate.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

__all__ = [
    "PERMITTED_FONTS",
    "FontFamily",
    "resolve_font",
    "PT_TO_MM",
    "MM_TO_PT",
]

PT_TO_MM = 25.4 / 72.0
MM_TO_PT = 72.0 / 25.4

#: The four typefaces allowed by IG QR-bill 3.4, lower-cased for lookup.
PERMITTED_FONTS = ("liberation sans", "arial", "helvetica", "frutiger")

_SEARCH_DIRS = (
    "/usr/share/fonts",
    "/usr/local/share/fonts",
    os.path.expanduser("~/.fonts"),
    os.path.expanduser("~/.local/share/fonts"),
    "/Library/Fonts",
    "/System/Library/Fonts",
    "C:\\Windows\\Fonts",
)

# Candidate file names per family, in order of preference.
_FILE_CANDIDATES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "liberation sans": (
        ("LiberationSans-Regular.ttf", "LiberationSans-Regular.otf"),
        ("LiberationSans-Bold.ttf", "LiberationSans-Bold.otf"),
    ),
    "arial": (
        ("Arial.ttf", "arial.ttf", "Arial.TTF", "ArialMT.ttf"),
        ("Arial_Bold.ttf", "arialbd.ttf", "Arial-Bold.ttf", "Arial Bold.ttf"),
    ),
    "frutiger": (
        ("Frutiger-Roman.ttf", "Frutiger.ttf", "FrutigerLTStd-Roman.otf"),
        ("Frutiger-Bold.ttf", "FrutigerLTStd-Bold.otf"),
    ),
}


@dataclass(frozen=True)
class FontFamily:
    """A resolved pair of regular and bold font names known to reportlab."""

    name: str
    regular: str
    bold: str
    embedded: bool

    def ps_name(self, bold: bool) -> str:
        """Return the reportlab font name for the requested weight."""
        return self.bold if bold else self.regular

    def string_width_mm(self, text: str, size_pt: float, bold: bool = False) -> float:
        """Width of ``text`` in millimetres when set at ``size_pt``."""
        if not text:
            return 0.0
        return pdfmetrics.stringWidth(text, self.ps_name(bold), size_pt) * PT_TO_MM


def _find_file(names: tuple[str, ...]) -> str | None:
    for directory in _SEARCH_DIRS:
        if not os.path.isdir(directory):
            continue
        for root, _dirs, files in os.walk(directory):
            lookup = {f.lower(): f for f in files}
            for name in names:
                hit = lookup.get(name.lower())
                if hit:
                    return os.path.join(root, hit)
    return None


@lru_cache(maxsize=None)
def resolve_font(family: str = "Liberation Sans") -> FontFamily:
    """Resolve one of the four permitted typefaces to usable font resources.

    Raises :class:`ValueError` for a typeface the guidelines do not allow, and
    :class:`FileNotFoundError` when a permitted typeface is not installed.
    ``Helvetica`` is always available because it is one of the fourteen
    standard PDF fonts and therefore needs no embedding.
    """
    key = family.strip().lower()
    if key not in PERMITTED_FONTS:
        raise ValueError(
            f"{family!r} is not permitted for a QR-bill; "
            f"IG QR-bill 3.4 allows only Arial, Frutiger, Helvetica and "
            f"Liberation Sans"
        )
    if key == "helvetica":
        return FontFamily("Helvetica", "Helvetica", "Helvetica-Bold", embedded=False)

    regular_names, bold_names = _FILE_CANDIDATES[key]
    regular_path = _find_file(regular_names)
    bold_path = _find_file(bold_names)
    if not regular_path or not bold_path:
        raise FileNotFoundError(
            f"the font {family!r} is not installed "
            f"(looked for {regular_names[0]} and {bold_names[0]}); "
            f"install it or choose another permitted typeface"
        )

    base = key.replace(" ", "")
    regular_name = f"qrbill-{base}"
    bold_name = f"qrbill-{base}-bold"
    registered = set(pdfmetrics.getRegisteredFontNames())
    if regular_name not in registered:
        pdfmetrics.registerFont(TTFont(regular_name, regular_path))
    if bold_name not in registered:
        pdfmetrics.registerFont(TTFont(bold_name, bold_path))
    pdfmetrics.registerFontFamily(
        regular_name, normal=regular_name, bold=bold_name
    )
    return FontFamily(family, regular_name, bold_name, embedded=True)
