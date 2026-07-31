"""Data model of a Swiss QR-bill.

Every field that the Swiss Implementation Guidelines allow a biller to set is
represented here.  The model itself performs only normalisation (whitespace,
case, decimal quantisation); all rule checking lives in
:mod:`swiss_qr_payment.validation`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from enum import Enum
from typing import Sequence

__all__ = [
    "AddressType",
    "ReferenceType",
    "Language",
    "Address",
    "QRBill",
    "SPC_QR_TYPE",
    "SPC_VERSION",
    "SPC_CODING_TYPE",
    "SPC_TRAILER",
    "AMOUNT_MIN",
    "AMOUNT_MAX",
    "SUPPORTED_CURRENCIES",
    "IBAN_COUNTRIES",
    "MAX_QR_PAYLOAD_BYTES",
]

#: Fixed header/trailer values, IG QR-bill 4.2.2 lines 1-3 and 31.
SPC_QR_TYPE = "SPC"
SPC_VERSION = "0200"
SPC_CODING_TYPE = "1"
SPC_TRAILER = "EPD"

#: Amount range, IG QR-bill 4.2.2 line 19.
AMOUNT_MIN = Decimal("0.01")
AMOUNT_MAX = Decimal("999999999.99")

#: IG QR-bill 4.2.2 line 20.
SUPPORTED_CURRENCIES = ("CHF", "EUR")

#: IG QR-bill 4.2.2 line 4 -- the account must be held in CH or LI.
IBAN_COUNTRIES = ("CH", "LI")

#: IG QR-bill 6.2 -- maximum data content of the Swiss QR Code.
MAX_QR_PAYLOAD_BYTES = 997

#: IG QR-bill 4.3.3 -- combined limit of unstructured message and billing info.
MAX_ADDITIONAL_INFO = 140


class AddressType(str, Enum):
    """Address type, IG QR-bill 4.2.2 lines 5 and 21.

    Only the structured type remains valid since version 2.3; the combined
    type ``K`` was withdrawn and is rejected by this implementation.
    """

    STRUCTURED = "S"


class ReferenceType(str, Enum):
    """Reference type, IG QR-bill 4.2.2 line 28."""

    QRR = "QRR"
    SCOR = "SCOR"
    NON = "NON"


class Language(str, Enum):
    """Correspondence language of the printed bill, IG QR-bill 3.2."""

    DE = "de"
    FR = "fr"
    IT = "it"
    EN = "en"
    RM = "rm"


def _clean(value: str | None) -> str:
    """Collapse internal whitespace and strip the ends."""
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


@dataclass(frozen=True)
class Address:
    """A structured postal address (IG QR-bill 4.2.2, lines 5-11 / 21-27)."""

    name: str = ""
    street: str = ""
    building_number: str = ""
    postal_code: str = ""
    town: str = ""
    country: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _clean(self.name))
        object.__setattr__(self, "street", _clean(self.street))
        object.__setattr__(self, "building_number", _clean(self.building_number))
        object.__setattr__(self, "postal_code", _clean(self.postal_code))
        object.__setattr__(self, "town", _clean(self.town))
        object.__setattr__(self, "country", _clean(self.country).upper())

    @property
    def is_empty(self) -> bool:
        """True if no sub-element carries content."""
        return not any(
            (
                self.name,
                self.street,
                self.building_number,
                self.postal_code,
                self.town,
                self.country,
            )
        )

    def to_lines(self) -> list[str]:
        """Return the seven payload lines of this address data group."""
        if self.is_empty:
            return [""] * 7
        return [
            AddressType.STRUCTURED.value,
            self.name,
            self.street,
            self.building_number,
            self.postal_code,
            self.town,
            self.country,
        ]

    @classmethod
    def from_lines(cls, lines: Sequence[str]) -> "Address":
        """Build an address from its seven payload lines.

        The address type is checked: the combined type ``K`` was withdrawn
        with version 2.3 and its sub-elements mean something else, so parsing
        it as a structured address would silently corrupt the data.
        """
        if len(lines) != 7:
            raise ValueError(f"address data group needs 7 lines, got {len(lines)}")
        address_type = lines[0].strip().upper()
        if address_type and address_type != AddressType.STRUCTURED.value:
            raise ValueError(
                f"unsupported address type {lines[0]!r}; only the structured "
                f"type 'S' remains valid since version 2.3 of the guidelines"
            )
        return cls(
            name=lines[1],
            street=lines[2],
            building_number=lines[3],
            postal_code=lines[4],
            town=lines[5],
            country=lines[6],
        )


def _coerce_amount(value: object) -> Decimal | None:
    """Convert user input to a two-decimal :class:`~decimal.Decimal`."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError(f"invalid amount: {value!r}")
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, int):
        dec = Decimal(value)
    elif isinstance(value, float):
        dec = Decimal(repr(value))
    else:
        # Accept the Swiss thousands separators a user is likely to type.
        text = re.sub(r"[\s'\u2019]", "", str(value))
        try:
            dec = Decimal(text)
        except InvalidOperation as exc:
            raise ValueError(f"invalid amount: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"invalid amount: {value!r}")
    try:
        return dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError(f"amount out of range: {value!r}") from exc


@dataclass
class QRBill:
    """The complete, settable content of a Swiss QR-bill.

    Attributes correspond one-to-one to the payload elements of IG QR-bill
    chapter 4.2.2.  The ultimate creditor data group (lines 12-18) is reserved
    for future use by the standard and therefore not exposed.
    """

    #: Line 4 -- IBAN or QR-IBAN of the creditor (CH or LI).
    account: str = ""
    #: Lines 5-11 -- creditor, must match the account holder.
    creditor: Address = field(default_factory=Address)
    #: Line 19 -- amount; ``None`` prints an empty amount field.
    amount: Decimal | None = None
    #: Line 20 -- ``CHF`` or ``EUR``.
    currency: str = "CHF"
    #: Lines 21-27 -- ultimate debtor; empty prints an empty debtor field.
    debtor: Address = field(default_factory=Address)
    #: Line 28 -- ``QRR``/``SCOR``/``NON``; inferred when left as ``None``.
    reference_type: ReferenceType | None = None
    #: Line 29 -- the reference itself, without separators.
    reference: str = ""
    #: Line 30 -- unstructured message.
    unstructured_message: str = ""
    #: Line 32 -- structured billing information (Swico ``//S1/...``).
    billing_information: str = ""
    #: Lines 33-34 -- at most two alternative procedure parameters.
    alternative_procedures: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.account = re.sub(r"\s", "", self.account).upper()
        self.currency = _clean(self.currency).upper()
        self.amount = _coerce_amount(self.amount)
        self.reference = re.sub(r"\s", "", self.reference)
        self.unstructured_message = str(self.unstructured_message or "").strip()
        self.billing_information = str(self.billing_information or "").strip()
        self.alternative_procedures = [
            str(p).strip() for p in self.alternative_procedures if str(p).strip()
        ]
        if isinstance(self.reference_type, str):
            self.reference_type = ReferenceType(self.reference_type.upper())
        if self.creditor is None:
            self.creditor = Address()
        if self.debtor is None:
            self.debtor = Address()

    # -- derived -----------------------------------------------------------
    @property
    def effective_reference_type(self) -> ReferenceType:
        """Return the explicit reference type, or infer it from the data."""
        if self.reference_type is not None:
            return self.reference_type
        if not self.reference:
            return ReferenceType.NON
        if self.reference[:2].upper() == "RF":
            return ReferenceType.SCOR
        return ReferenceType.QRR

    def replace(self, **changes: object) -> "QRBill":
        """Return a copy of this bill with the given fields replaced."""
        return replace(self, **changes)

    def validate(self, include_warnings: bool = True) -> list["object"]:
        """Validate the bill; see :func:`swiss_qr_payment.validation.validate`."""
        from .validation import validate

        return validate(self, include_warnings=include_warnings)

    def payload(self, line_separator: str = "\r\n") -> str:
        """Return the Swiss QR Code payload; see :mod:`~swiss_qr_payment.payload`."""
        from .payload import encode

        return encode(self, line_separator=line_separator)
