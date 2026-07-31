#!/usr/bin/env python3
"""Regenerate ``swiss_qr_payment/iso3166.py`` from the iso-codes database.

Usage::

    python3 tools/gen_iso3166.py [path-to-iso_3166-1.json]

The default source is the file shipped by the ``iso-codes`` package.
"""

from __future__ import annotations

import datetime
import json
import pathlib
import sys
import textwrap

DEFAULT_SOURCE = "/usr/share/iso-codes/json/iso_3166-1.json"
TARGET = pathlib.Path(__file__).resolve().parent.parent / "swiss_qr_payment" / "iso3166.py"

TEMPLATE = '''"""ISO 3166-1 alpha-2 country codes.

Generated from the ``iso-codes`` database (``{source}``),
release consulted on {date}.  Regenerate with
``tools/gen_iso3166.py``.

The Swiss QR-bill requires the country of an address to be given as an
ISO 3166-1 alpha-2 code (IG QR-bill 4.2.2, lines 11 and 27).
"""

from __future__ import annotations

__all__ = ["ISO_3166_1_ALPHA_2", "is_valid_country"]

#: All currently assigned ISO 3166-1 alpha-2 codes ({count} entries).
ISO_3166_1_ALPHA_2: frozenset[str] = frozenset(
    """
{codes}
    """.split()
)


def is_valid_country(code: str) -> bool:
    """Return True if ``code`` is an assigned ISO 3166-1 alpha-2 code."""
    return code.upper() in ISO_3166_1_ALPHA_2
'''


def main(argv: list[str]) -> int:
    source = argv[1] if len(argv) > 1 else DEFAULT_SOURCE
    entries = json.loads(pathlib.Path(source).read_text(encoding="utf-8"))["3166-1"]
    codes = sorted(entry["alpha_2"] for entry in entries)
    wrapped = textwrap.fill(" ".join(codes), width=72)
    indented = "\n".join("    " + line for line in wrapped.splitlines())
    TARGET.write_text(
        TEMPLATE.format(
            source=source,
            date=datetime.date.today().isoformat(),
            count=len(codes),
            codes=indented,
        ),
        encoding="utf-8",
    )
    print(f"wrote {TARGET} with {len(codes)} codes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
