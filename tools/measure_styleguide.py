#!/usr/bin/env python3
"""Measure the official Style Guide artwork and dump it in millimetres.

The Style Guide contains the QR-bill layout as 1:1 vector artwork.  This tool
locates the 210 x 105 mm slip on a page and prints every vector path and every
text run in slip-local millimetre coordinates (origin: top left of the slip,
y growing downwards), so that the layout constants of this package can be
checked against the source of truth instead of against prose.

It works just as well on the output of this package, which is what makes a
direct comparison possible.

Usage::

    python3 tools/measure_styleguide.py <pdf> <page-index> [--kind drawings|text|all]
"""

from __future__ import annotations

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import fitz  # noqa: E402

from swiss_qr_payment.layout import SLIP_HEIGHT, SLIP_WIDTH  # noqa: E402
from swiss_qr_payment.probe import MM, find_slip, text_runs, vector_paths  # noqa: E402


def dump_drawings(page, origin) -> None:
    print("=== vector paths (mm, slip-local) ===")
    print(f"{'x':>9} {'y':>9} {'w':>9} {'h':>9}  typ  {'lw_mm':>7}  fill / stroke")
    paths = vector_paths(page, origin)
    for path in paths:
        print(
            f"{path.x:9.3f} {path.y:9.3f} {path.width:9.3f} {path.height:9.3f}  "
            f"{path.kind:>3}  {path.line_width:7.4f}  {path.fill} / {path.stroke}"
        )
    print(f"({len(paths)} paths)")


def dump_text(page, origin) -> None:
    print("=== text runs (mm, slip-local; y = baseline) ===")
    print(f"{'x':>9} {'baseline':>9} {'right':>9} {'pt':>6}  font / text")
    runs = text_runs(page, origin)
    for run in runs:
        print(
            f"{run.x:9.3f} {run.baseline:9.3f} {run.right:9.3f} {run.size_pt:6.2f}  "
            f"{run.font:<28} {run.text!r}"
        )
    print(f"({len(runs)} runs)")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf")
    parser.add_argument("page", type=int, help="0-based page index")
    parser.add_argument("--kind", default="all", choices=("drawings", "text", "all"))
    parser.add_argument(
        "--origin",
        nargs=2,
        type=float,
        default=None,
        metavar=("X_PT", "Y_PT"),
        help="override the slip origin in PDF points",
    )
    args = parser.parse_args(argv[1:])

    document = fitz.open(args.pdf)
    page = document[args.page]
    try:
        origin = tuple(args.origin) if args.origin else find_slip(page)
    except LookupError as error:
        print(error, file=sys.stderr)
        return 1
    print(
        f"slip origin: ({origin[0]:.3f}, {origin[1]:.3f}) pt, "
        f"page {page.rect.width / MM:.2f} x {page.rect.height / MM:.2f} mm, "
        f"slip {SLIP_WIDTH} x {SLIP_HEIGHT} mm"
    )
    if args.kind in ("drawings", "all"):
        dump_drawings(page, origin)
    if args.kind in ("text", "all"):
        dump_text(page, origin)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
