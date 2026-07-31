#!/usr/bin/env python3
"""Extract the Annex A examples of the Implementation Guidelines.

The annex lists, for each of its six example bills, the content of every
element of the Swiss QR Code in a two column table.  This tool parses those
tables and writes them out as Python test vectors, so that the payload
encoder can be checked against the standard's own data rather than against
hand-typed values.

Usage::

    python3 tools/extract_annex_examples.py [spec/ig-qr-bill-v2.4-en.pdf]
"""

from __future__ import annotations

import json
import pathlib
import re
import sys

import fitz

#: The element labels of Annex A, in payload order.
LABELS = [
    "QR type",
    "Version",
    "Coding type",
    "Account",
    "CR – Adress type",
    "CR – Name",
    "CR − Street",
    "CR − Building number",
    "CR – Postal code",
    "CR – City",
    "CR – Country",
    "UCR – Adress type",
    "UCR – Name",
    "UCR − Street",
    "UCR − Building number",
    "UCR – Postal code",
    "UCR – City",
    "UCR – Country",
    "Amount",
    "Currency",
    "UD – Adress type",
    "UD – Name",
    "UD − Street",
    "UD − Building number",
    "UD – Postal code",
    "UD – City",
    "UD – Country",
    "Reference type",
    "Reference",
    "Unstructured message",
    "Trailer",
    "Billing information",
    "AV1 – Parameters",
    "AV2 – Parameters",
]

_NORMALISE = str.maketrans({"\u2212": "-", "\u2013": "-", "\u2014": "-"})


def _key(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(_NORMALISE)).strip().lower()


KEYS = [_key(label) for label in LABELS]


def parse(lines: list[str], start: int) -> tuple[list[str], int] | None:
    """Read the 34 element values of one example table, starting at ``start``."""
    stripped = [_key(line) for line in lines]
    values: list[str] = []
    index = start
    for key in KEYS:
        while index < len(stripped) and stripped[index] != key:
            index += 1
        if index >= len(stripped):
            return None
        index += 1
        while index < len(lines) and _RUNNING_HEAD.match(_key(lines[index])):
            index += 1
        value = lines[index].strip() if index < len(lines) else ""
        index += 1
        if _CAPTION.match(_key(value)):
            value = ""
        # The pilcrow marks the element separator and is not part of the value.
        values.append(value.rstrip("\u00b6").strip())
    return values, index


#: Page furniture that may appear between an element label and its value.
_RUNNING_HEAD = re.compile(
    r"^(page \d+ of \d+|version \d+\.\d+ .*|swiss implementation guidelines.*"
    r"|annex a: examples)$"
)

#: Table captions, which follow the last (empty) element of a table.
_CAPTION = re.compile(r"^(table \d+:.*|data for qr payment part.*)$")


def main(argv: list[str]) -> int:
    source = pathlib.Path(argv[1] if len(argv) > 1 else "spec/ig-qr-bill-v2.4-en.pdf")
    document = fitz.open(source)

    lines: list[str] = []
    page_of_line: list[int] = []
    for page in document:
        for line in page.get_text().splitlines():
            lines.append(line.rstrip())
            page_of_line.append(page.number + 1)

    stripped = [_key(line) for line in lines]
    examples = []
    index = 0
    while index < len(stripped):
        if stripped[index] != KEYS[0]:
            index += 1
            continue
        parsed = parse(lines, index)
        if parsed is None:
            break
        values, next_index = parsed
        if values[0] != "SPC" or values[30] != "EPD":
            index += 1
            continue
        index = next_index
        examples.append(
            {
                "example": len(examples) + 1,
                "page": page_of_line[min(index, len(page_of_line) - 1)],
                "lines": values,
            }
        )
    json.dump(examples, sys.stdout, ensure_ascii=False, indent=2)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
