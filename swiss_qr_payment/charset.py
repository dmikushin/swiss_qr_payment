"""Character set of the Swiss QR-bill.

Normative source: Swiss Implementation Guidelines QR-bill (SIX Interbank
Clearing), v2.3 / v2.4, chapter 4.1.1 "Character set".

The payload is UTF-8 encoded and restricted to the following code points::

    0x0020-0x007E   Basic Latin (printable ASCII)
    0x00A0-0x00FF   Latin-1 Supplement
    0x0100-0x017F   Latin Extended-A
    0x0218-0x021B   S/T with comma below (Romanian)
    0x20AC          Euro sign

CR and LF are line separators of the payload and are never field content.
"""

from __future__ import annotations

import unicodedata

__all__ = [
    "ALLOWED_RANGES",
    "is_allowed_char",
    "is_allowed_text",
    "illegal_chars",
    "transliterate",
]

#: Inclusive code point ranges permitted by IG QR-bill 4.1.1.
ALLOWED_RANGES: tuple[tuple[int, int], ...] = (
    (0x0020, 0x007E),
    (0x00A0, 0x00FF),
    (0x0100, 0x017F),
    (0x0218, 0x021B),
    (0x20AC, 0x20AC),
)


def is_allowed_char(char: str) -> bool:
    """Return True if ``char`` is inside the permitted character set."""
    cp = ord(char)
    for low, high in ALLOWED_RANGES:
        if low <= cp <= high:
            return True
    return False


def is_allowed_text(text: str) -> bool:
    """Return True if every character of ``text`` is permitted."""
    return all(is_allowed_char(c) for c in text)


def illegal_chars(text: str) -> list[str]:
    """Return the distinct characters of ``text`` outside the permitted set."""
    seen: dict[str, None] = {}
    for char in text:
        if not is_allowed_char(char):
            seen.setdefault(char, None)
    return list(seen)


# Characters outside the permitted set that have a sensible replacement.
# Anything inside the ranges above is kept verbatim and never reaches this
# table -- note that Latin Extended-A is permitted in full, so Œ, Ĳ, Đ and
# friends need no mapping.  The table is *not* normative: the guidelines only
# forbid illegal characters, they do not prescribe a substitution.
_EXPLICIT_MAP = {
    "\u1E9E": "SS",  # capital sharp s
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\u2015": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201A": "'",
    "\u201B": "'",
    "\u201C": '"',
    "\u201D": '"',
    "\u201E": '"',
    "\u201F": '"',
    "\u2026": "...",
    "\u2039": "<",
    "\u203A": ">",
    "\u2122": "TM",
    "\u2212": "-",
}

# Whitespace-ish code points collapsed to a plain space.
_SPACES = "\t\n\r\v\f\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200A\u202F\u205F\u3000"


def transliterate(text: str, replacement: str = ".") -> str:
    """Map ``text`` into the permitted character set.

    Characters already inside the set are kept verbatim.  Everything else is
    decomposed (NFD) and stripped of combining marks; if the result is still
    not representable, an explicit mapping is applied, and finally
    ``replacement`` is used.
    """
    out: list[str] = []
    for char in text:
        if is_allowed_char(char):
            out.append(char)
            continue
        if char in _SPACES:
            out.append(" ")
            continue
        if char in _EXPLICIT_MAP:
            mapped = _EXPLICIT_MAP[char]
            out.append(mapped if is_allowed_text(mapped) else replacement)
            continue
        decomposed = unicodedata.normalize("NFD", char)
        stripped = "".join(
            c for c in decomposed if unicodedata.category(c) != "Mn"
        )
        # Re-compose so that e.g. "A" + combining diaeresis becomes "Ä" when
        # the precomposed form is itself permitted.
        recomposed = unicodedata.normalize("NFC", decomposed)
        if recomposed != char and is_allowed_text(recomposed):
            out.append(recomposed)
        elif stripped and stripped != char and is_allowed_text(stripped):
            out.append(stripped)
        else:
            out.append(replacement)
    return "".join(out)
