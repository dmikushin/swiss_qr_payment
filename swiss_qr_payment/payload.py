"""Encoding and decoding of the Swiss QR Code payload ("Swiss Payments Code").

The payload is a plain-text, line-oriented structure of 31 to 34 lines as
defined in IG QR-bill chapter 4.2.2.  Line numbering below is 1-based and
matches the "Line" column of the guidelines.

===== ==========================================================
Line  Element
===== ==========================================================
1     QRType (``SPC``)
2     Version (``0200``)
3     Coding type (``1`` = UTF-8 restricted to the Latin char set)
4     IBAN / QR-IBAN
5-11  Creditor: AdrTp, Name, Street, BldgNb, PstCd, TwnNm, Ctry
12-18 Ultimate creditor -- reserved, must be empty
19    Amount
20    Currency
21-27 Ultimate debtor: AdrTp, Name, Street, BldgNb, PstCd, TwnNm, Ctry
28    Reference type (``QRR`` / ``SCOR`` / ``NON``)
29    Reference
30    Unstructured message
31    Trailer (``EPD``)
32    Billing information
33    Alternative procedure 1
34    Alternative procedure 2
===== ==========================================================

Lines 32-34 have status "Additional": they are omitted from the tail when
unused.  Line 32 must still be present (possibly empty) when 33 or 34 are
used.
"""

from __future__ import annotations

import re
from decimal import Decimal

from .model import (
    SPC_CODING_TYPE,
    SPC_QR_TYPE,
    SPC_TRAILER,
    SPC_VERSION,
    Address,
    QRBill,
    ReferenceType,
)

__all__ = [
    "encode",
    "decode",
    "format_amount",
    "split_lines",
    "MIN_LINES",
    "MAX_LINES",
    "LINE_NAMES",
]

MIN_LINES = 31
MAX_LINES = 34

LINE_NAMES: tuple[str, ...] = (
    "QRType",
    "Version",
    "Coding",
    "IBAN",
    "Cdtr.AdrTp",
    "Cdtr.Name",
    "Cdtr.StrtNmOrAdrLine1",
    "Cdtr.BldgNbOrAdrLine2",
    "Cdtr.PstCd",
    "Cdtr.TwnNm",
    "Cdtr.Ctry",
    "UltmtCdtr.AdrTp",
    "UltmtCdtr.Name",
    "UltmtCdtr.StrtNmOrAdrLine1",
    "UltmtCdtr.BldgNbOrAdrLine2",
    "UltmtCdtr.PstCd",
    "UltmtCdtr.TwnNm",
    "UltmtCdtr.Ctry",
    "CcyAmt.Amt",
    "CcyAmt.Ccy",
    "UltmtDbtr.AdrTp",
    "UltmtDbtr.Name",
    "UltmtDbtr.StrtNmOrAdrLine1",
    "UltmtDbtr.BldgNbOrAdrLine2",
    "UltmtDbtr.PstCd",
    "UltmtDbtr.TwnNm",
    "UltmtDbtr.Ctry",
    "RmtInf.Tp",
    "RmtInf.Ref",
    "RmtInf.AddInf.Ustrd",
    "RmtInf.AddInf.Trailer",
    "RmtInf.AddInf.StrdBkgInf",
    "AltPmtInf.AltPmt1",
    "AltPmtInf.AltPmt2",
)


def format_amount(amount: Decimal | None) -> str:
    """Format an amount for the payload: plain decimal, dot, two decimals."""
    if amount is None:
        return ""
    return f"{amount:.2f}"


def encode(bill: QRBill, line_separator: str = "\r\n") -> str:
    """Serialise ``bill`` into the Swiss QR Code payload.

    ``line_separator`` must be ``"\\r\\n"`` or ``"\\n"`` (IG QR-bill 4.1.4);
    a lone carriage return is not permitted.  No separator is appended after
    the last line.
    """
    if line_separator not in ("\r\n", "\n"):
        raise ValueError("line separator must be CRLF or LF")

    lines: list[str] = [
        SPC_QR_TYPE,
        SPC_VERSION,
        SPC_CODING_TYPE,
        bill.account,
    ]
    lines += bill.creditor.to_lines()
    lines += [""] * 7  # ultimate creditor -- reserved for future use
    lines += [format_amount(bill.amount), bill.currency]
    lines += bill.debtor.to_lines()

    ref_type = bill.effective_reference_type
    lines += [
        ref_type.value,
        "" if ref_type is ReferenceType.NON else bill.reference,
        bill.unstructured_message,
        SPC_TRAILER,
    ]
    assert len(lines) == MIN_LINES

    alternatives = list(bill.alternative_procedures[:2])
    if bill.billing_information or alternatives:
        lines.append(bill.billing_information)
        lines += alternatives

    return line_separator.join(lines)


def _where(number: int) -> str:
    """Prefix an error message with the line number and its element name."""
    return f"line {number} ({LINE_NAMES[number - 1]}): "


def split_lines(text: str) -> list[str]:
    """Split a payload into lines, accepting CRLF, LF and (leniently) CR."""
    return re.split(r"\r\n|\n|\r", text)


def decode(text: str) -> QRBill:
    """Parse a Swiss QR Code payload back into a :class:`~.model.QRBill`.

    Structural errors raise :class:`ValueError`.  Semantic rules are not
    checked here -- run :func:`swiss_qr_payment.validation.validate` on the
    result for that.
    """
    lines = split_lines(text)
    # Unused "Additional" lines must be omitted from the tail, so any trailing
    # empty line is either such an omission or a trailing separator (illegal
    # per IG 4.2.3 but seen in the wild).  Dropping them is loss-free.
    while len(lines) > MIN_LINES and lines[-1] == "":
        lines.pop()
    if not MIN_LINES <= len(lines) <= MAX_LINES:
        raise ValueError(
            f"payload must have {MIN_LINES}..{MAX_LINES} lines, got {len(lines)}"
        )
    if lines[0] != SPC_QR_TYPE:
        raise ValueError(_where(1) + f"expected {SPC_QR_TYPE!r}, got {lines[0]!r}")
    # Only "0200" may be written, but any minor version of master version 02
    # is readable: SIX confirmed in 2020 that readers should check the major
    # number only.
    if not re.match(r"^02\d\d$", lines[1]):
        raise ValueError(_where(2) + f"unsupported version {lines[1]!r}")
    if lines[2] != SPC_CODING_TYPE:
        raise ValueError(_where(3) + f"unsupported coding type {lines[2]!r}")
    if lines[30] != SPC_TRAILER:
        raise ValueError(_where(31) + f"expected {SPC_TRAILER!r}, got {lines[30]!r}")

    padded = lines + [""] * (MAX_LINES - len(lines))
    reference_type = ReferenceType(padded[27]) if padded[27] else ReferenceType.NON

    return QRBill(
        account=padded[3],
        creditor=Address.from_lines(padded[4:11]),
        amount=padded[18] or None,
        currency=padded[19],
        debtor=Address.from_lines(padded[20:27]),
        reference_type=reference_type,
        reference=padded[28],
        unstructured_message=padded[29],
        billing_information=padded[31],
        alternative_procedures=[p for p in padded[32:34] if p],
    )
