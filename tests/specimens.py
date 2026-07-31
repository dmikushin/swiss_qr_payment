"""The six reference bills printed in the official Style Guide QR-bill.

Each entry pairs a :class:`~swiss_qr_payment.model.QRBill` with the 0-based
index of the Style Guide page that shows it as 1:1 artwork.  The layout tests
render the bill and compare the result with that artwork.

Pages 17, 19 and 22 embed Arial, so their text extents can be compared as
well; pages 18, 20 and 21 fall back to a substituted font in the PDF, which
leaves only the baselines and the left edges meaningful.
"""

from __future__ import annotations

from dataclasses import dataclass

from swiss_qr_payment import Address, QRBill

CREDITOR = Address("Max Muster & Söhne", "Musterstrasse", "123", "8000", "Seldwyla", "CH")
DEBTOR = Address("Simon Muster", "Musterstrasse", "1", "8000", "Seldwyla", "CH")
ALTERNATIVES = ["Name AV1: UV;UltraPay005;12345", "Name AV2: XY;XYService;54321"]

QR_IBAN = "CH4431999123000889012"
IBAN = "CH5800791123000889012"
QR_REFERENCE = "210000000003139471430009017"
CREDITOR_REFERENCE = "RF18539007547034"


@dataclass(frozen=True)
class Specimen:
    """A Style Guide example and where to find it."""

    name: str
    page: int
    bill: QRBill
    #: True when the page embeds Arial and horizontal extents are comparable.
    metrics_comparable: bool


SPECIMENS: tuple[Specimen, ...] = (
    Specimen(
        "1a QR-IBAN with QR reference",
        17,
        QRBill(
            account=QR_IBAN,
            creditor=CREDITOR,
            amount="2500.25",
            debtor=DEBTOR,
            reference=QR_REFERENCE,
            alternative_procedures=ALTERNATIVES,
        ),
        metrics_comparable=True,
    ),
    Specimen(
        "1b QR-IBAN with QR reference and additional information",
        18,
        QRBill(
            account=QR_IBAN,
            creditor=CREDITOR,
            amount="1949.75",
            debtor=DEBTOR,
            reference=QR_REFERENCE,
            unstructured_message="Auftrag vom 15.06.2020",
            billing_information="//S1/10/10201409/11/170309/20/14000000/30/106017086",
            alternative_procedures=ALTERNATIVES,
        ),
        metrics_comparable=False,
    ),
    Specimen(
        "2a IBAN with Creditor Reference",
        19,
        QRBill(
            account=IBAN,
            creditor=CREDITOR,
            amount="2500.25",
            debtor=DEBTOR,
            reference=CREDITOR_REFERENCE,
            alternative_procedures=ALTERNATIVES,
        ),
        metrics_comparable=True,
    ),
    Specimen(
        "2b IBAN with Creditor Reference and billing information",
        20,
        QRBill(
            account=IBAN,
            creditor=CREDITOR,
            amount="1949.75",
            debtor=DEBTOR,
            reference=CREDITOR_REFERENCE,
            billing_information=(
                "//S1/10/10201409/11/170309/20/14000000/30/106017086/31/210122"
            ),
            alternative_procedures=ALTERNATIVES,
        ),
        metrics_comparable=False,
    ),
    Specimen(
        "3a IBAN without reference",
        21,
        QRBill(
            account=IBAN,
            creditor=CREDITOR,
            amount="1949.75",
            debtor=DEBTOR,
            unstructured_message="Auftrag vom 15.06.2020",
            billing_information=(
                "//S1/10/10201409/11/170309/20/14000000/30/106017086/31/210122"
            ),
            alternative_procedures=ALTERNATIVES,
        ),
        metrics_comparable=False,
    ),
    Specimen(
        "3b IBAN without reference, blank amount and debtor",
        22,
        QRBill(
            account="CH5204835012345671000",
            creditor=Address("Better World Trust", "P.O. Box", "", "3001", "Bern", "CH"),
        ),
        metrics_comparable=True,
    ),
)

SPECIMENS_BY_PAGE = {specimen.page: specimen for specimen in SPECIMENS}
