#!/usr/bin/env python3
"""Generate the six reference bills of the Style Guide, plus a few variants.

The output lands in ``examples/out/`` and is meant for comparing a printout
against the standard, and for scanning with a banking application.

Usage::

    python3 examples/generate.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from swiss_qr_payment import Address, PrintOptions, QRBill, generate  # noqa: E402

OUT = pathlib.Path(__file__).resolve().parent / "out"

CREDITOR = Address("Max Muster & Söhne", "Musterstrasse", "123", "8000", "Seldwyla", "CH")
DEBTOR = Address("Simon Muster", "Musterstrasse", "1", "8000", "Seldwyla", "CH")
ALTERNATIVES = ["Name AV1: UV;UltraPay005;12345", "Name AV2: XY;XYService;54321"]

BILLS = {
    "1a-qr-reference": QRBill(
        account="CH4431999123000889012",
        creditor=CREDITOR,
        amount="2500.25",
        debtor=DEBTOR,
        reference="210000000003139471430009017",
        alternative_procedures=ALTERNATIVES,
    ),
    "1b-qr-reference-with-additional-information": QRBill(
        account="CH4431999123000889012",
        creditor=CREDITOR,
        amount="1949.75",
        debtor=DEBTOR,
        reference="210000000003139471430009017",
        unstructured_message="Auftrag vom 15.06.2020",
        billing_information="//S1/10/10201409/11/170309/20/14000000/30/106017086",
        alternative_procedures=ALTERNATIVES,
    ),
    "2a-creditor-reference": QRBill(
        account="CH5800791123000889012",
        creditor=CREDITOR,
        amount="2500.25",
        debtor=DEBTOR,
        reference="RF18539007547034",
        alternative_procedures=ALTERNATIVES,
    ),
    "3a-without-reference": QRBill(
        account="CH5800791123000889012",
        creditor=CREDITOR,
        amount="1949.75",
        debtor=DEBTOR,
        unstructured_message="Auftrag vom 15.06.2020",
        billing_information="//S1/10/10201409/11/170309/20/14000000/30/106017086/31/210122",
        alternative_procedures=ALTERNATIVES,
    ),
    "3b-blank-amount-and-debtor": QRBill(
        account="CH5204835012345671000",
        creditor=Address("Better World Trust", "P.O. Box", "", "3001", "Bern", "CH"),
    ),
    "4-euro-with-foreign-debtor": QRBill(
        account="CH5800791123000889012",
        creditor=CREDITOR,
        amount="199.95",
        currency="EUR",
        debtor=Address("Sarah Beispiel", "Hauptstrasse", "10", "80331", "München", "DE"),
        reference="RF18539007547034",
    ),
    "5-notification-only": QRBill(
        account="CH5204835012345671000",
        creditor=CREDITOR,
        amount="0.00",
        unstructured_message="DO NOT USE FOR PAYMENT",
    ),
}


def main() -> int:
    OUT.mkdir(exist_ok=True)
    for name, bill in BILLS.items():
        for language in ("de", "en"):
            options = PrintOptions(language=language, page="a4")
            path = OUT / f"{name}.{language}.pdf"
            generate(bill, str(path), options)
            print(path.relative_to(OUT.parent.parent))
    # One slip on its own, and one raster image for a quick scan test.
    scan = BILLS["1b-qr-reference-with-additional-information"]
    generate(scan, str(OUT / "scan-test.slip.pdf"), PrintOptions(page="slip", language="de"))
    generate(scan, str(OUT / "scan-test.png"), PrintOptions(page="slip", language="de"), dpi=300)
    generate(scan, str(OUT / "scan-test.svg"), PrintOptions(page="slip", language="de"))
    print(OUT.relative_to(OUT.parent.parent) / "scan-test.*")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
