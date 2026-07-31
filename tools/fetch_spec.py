#!/usr/bin/env python3
"""Download the specifications the verification harness compares against.

The layout tests measure the official 1:1 artwork of the Style Guide, and the
payload tests use the example tables of the Implementation Guidelines.  Both
documents are published free of charge by SIX Interbank Clearing but are not
redistributed with this package.

Usage::

    python3 tools/fetch_spec.py [target-directory]
"""

from __future__ import annotations

import pathlib
import sys
import urllib.request

BASE = "https://www.six-group.com/dam/download/banking-services/standardization/qr-bill/"

DOCUMENTS = {
    "style-guide-qr-bill-en.pdf": "Style Guide QR-bill (English)",
    "ig-qr-bill-v2.4-en.pdf": "Implementation Guidelines QR-bill v2.4 (English)",
    "ig-qr-bill-v2.3-en.pdf": "Implementation Guidelines QR-bill v2.3 (English)",
    "ig-qr-bill-delta-guide-v2.3-en.pdf": "Changes between v2.2 and v2.3",
}


def main(argv: list[str]) -> int:
    target = pathlib.Path(argv[1] if len(argv) > 1 else "spec")
    target.mkdir(parents=True, exist_ok=True)
    for name, title in DOCUMENTS.items():
        destination = target / name
        if destination.exists():
            print(f"have  {destination}")
            continue
        print(f"fetch {title}\n      {BASE + name}")
        with urllib.request.urlopen(BASE + name) as response:
            destination.write_bytes(response.read())
        print(f"      -> {destination} ({destination.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
