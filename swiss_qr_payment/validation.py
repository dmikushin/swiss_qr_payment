"""Rule checking for the Swiss QR-bill.

Every check carries the chapter of the Swiss Implementation Guidelines
QR-bill (v2.3 / v2.4) it enforces, so that the implementation can be audited
against the standard.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from decimal import Decimal
from typing import Iterable

from . import checksum
from .charset import illegal_chars
from .i18n import NOTIFICATION_TEXTS
from .iso3166 import is_valid_country
from .model import (
    AMOUNT_MAX,
    AMOUNT_MIN,
    IBAN_COUNTRIES,
    MAX_ADDITIONAL_INFO,
    MAX_QR_PAYLOAD_BYTES,
    SUPPORTED_CURRENCIES,
    Address,
    QRBill,
    ReferenceType,
)

__all__ = [
    "Severity",
    "ValidationMessage",
    "ValidationError",
    "validate",
    "ensure_valid",
]


class Severity(str, Enum):
    """Severity of a validation message."""

    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class ValidationMessage:
    """A single validation finding."""

    level: str
    field: str
    code: str
    message: str
    reference: str = ""

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        where = f" [{self.reference}]" if self.reference else ""
        return f"{self.level.upper()} {self.field}: {self.message}{where}"


class ValidationError(ValueError):
    """Raised when a bill violates a mandatory rule."""

    def __init__(self, messages: list[ValidationMessage]):
        self.messages = messages
        super().__init__(
            "invalid QR-bill:\n" + "\n".join(f"  - {m}" for m in messages)
        )


# Maximum lengths of the text elements, IG QR-bill 4.2.2.
_ADDRESS_LIMITS = {
    "name": 70,
    "street": 70,
    "building_number": 16,
    "postal_code": 16,
    "town": 35,
}


class _Collector:
    def __init__(self) -> None:
        self.messages: list[ValidationMessage] = []

    def error(self, field: str, code: str, message: str, reference: str = "") -> None:
        self.messages.append(
            ValidationMessage(Severity.ERROR, field, code, message, reference)
        )

    def warn(self, field: str, code: str, message: str, reference: str = "") -> None:
        self.messages.append(
            ValidationMessage(Severity.WARNING, field, code, message, reference)
        )


def _check_charset(out: _Collector, field: str, value: str) -> None:
    bad = illegal_chars(value)
    if bad:
        out.error(
            field,
            "charset",
            "contains characters outside the permitted set: "
            + " ".join(f"U+{ord(c):04X}" for c in bad),
            "IG 4.1.1",
        )


def _check_address(
    out: _Collector, prefix: str, address: Address, mandatory: bool
) -> None:
    """Validate one address data group.

    ``mandatory`` marks the creditor, which must always be complete.  An
    optional data group (the debtor) may be empty, but once any sub-element is
    used, all dependent sub-elements become mandatory (IG QR-bill 4.1.5).
    """
    if address.is_empty:
        if mandatory:
            out.error(prefix, "missing", "data group must be filled in", "IG 4.2.2")
        return

    for attr, limit in _ADDRESS_LIMITS.items():
        value = getattr(address, attr)
        _check_charset(out, f"{prefix}.{attr}", value)
        if len(value) > limit:
            out.error(
                f"{prefix}.{attr}",
                "too_long",
                f"exceeds the maximum of {limit} characters ({len(value)})",
                "IG 4.2.2",
            )

    for attr in ("name", "postal_code", "town", "country"):
        if not getattr(address, attr):
            out.error(
                f"{prefix}.{attr}",
                "missing",
                "mandatory sub-element of a used address data group",
                "IG 4.1.5 / 4.2.2",
            )

    if address.country and not is_valid_country(address.country):
        out.error(
            f"{prefix}.country",
            "country",
            f"{address.country!r} is not an ISO 3166-1 alpha-2 code",
            "IG 4.2.2",
        )
    if address.postal_code and address.country:
        prefix_re = rf"^{re.escape(address.country)}[- ]"
        if re.match(prefix_re, address.postal_code.upper()):
            out.error(
                f"{prefix}.postal_code",
                "country_prefix",
                "the postal code must be given without a country prefix",
                "IG 4.2.2",
            )


def _check_account(out: _Collector, bill: QRBill) -> None:
    account = bill.account
    if not account:
        out.error("account", "missing", "the IBAN is mandatory", "IG 4.2.2 line 4")
        return
    if len(account) != 21:
        out.error(
            "account",
            "length",
            f"a Swiss or Liechtenstein IBAN has 21 characters, got {len(account)}",
            "IG 4.2.2 line 4",
        )
    if account[:2] not in IBAN_COUNTRIES:
        out.error(
            "account",
            "country",
            f"the account country must be one of {IBAN_COUNTRIES}, got {account[:2]!r}",
            "IG 4.2.2 line 4",
        )
    if not checksum.is_valid_iban(account):
        out.error(
            "account",
            "checksum",
            "the IBAN fails the ISO 7064 mod-97-10 check",
            "ISO 13616",
        )


def _check_amount_currency(out: _Collector, bill: QRBill) -> None:
    if bill.currency not in SUPPORTED_CURRENCIES:
        out.error(
            "currency",
            "unsupported",
            f"only {' and '.join(SUPPORTED_CURRENCIES)} are permitted, "
            f"got {bill.currency!r}",
            "IG 4.2.2 line 20",
        )

    amount = bill.amount
    is_notification = amount is not None and amount == Decimal("0.00")
    notice = bill.unstructured_message in NOTIFICATION_TEXTS
    if notice and not is_notification:
        out.error(
            "amount",
            "notification",
            "a bill that carries the notice 'DO NOT USE FOR PAYMENT' must "
            "show the amount 0.00",
            "IG 4.4",
        )
    if amount is None:
        return
    if is_notification:
        if not notice:
            out.error(
                "amount",
                "range",
                "the amount 0.00 is reserved for bills issued for information "
                "only, which must carry the notice 'DO NOT USE FOR PAYMENT' "
                "in the unstructured message",
                "IG 4.4",
            )
        return
    if not AMOUNT_MIN <= amount <= AMOUNT_MAX:
        out.error(
            "amount",
            "range",
            f"the amount must be between {AMOUNT_MIN} and {AMOUNT_MAX}, got {amount}",
            "IG 4.2.2 line 19",
        )
    if len(f"{amount:.2f}") > 12:
        out.error(
            "amount",
            "too_long",
            "the amount element is limited to 12 characters",
            "IG 4.2.2 line 19",
        )


def _check_reference(out: _Collector, bill: QRBill) -> None:
    ref_type = bill.effective_reference_type
    reference = bill.reference
    qr_iban = checksum.is_qr_iban(bill.account)

    if qr_iban and ref_type is not ReferenceType.QRR:
        out.error(
            "reference_type",
            "combination",
            "a QR-IBAN requires the reference type QRR",
            "IG 7.1",
        )
    if not qr_iban and ref_type is ReferenceType.QRR:
        out.error(
            "reference_type",
            "combination",
            "the reference type QRR requires a QR-IBAN (IID 30000-31999)",
            "IG 7.1",
        )

    if ref_type is ReferenceType.QRR:
        if not checksum.is_valid_qr_reference(reference):
            out.error(
                "reference",
                "invalid",
                "not a valid QR reference: 27 digits, not all zero, with a "
                "modulo 10 recursive check digit",
                "IG 2.12.1",
            )
        if bill.currency == "EUR":
            out.error(
                "currency",
                "combination",
                "a QR-IBAN with a QR reference can only be used with CHF",
                "IG 2.10 / 2.12.1",
            )
    elif ref_type is ReferenceType.SCOR:
        if not checksum.is_valid_creditor_reference(reference):
            out.error(
                "reference",
                "invalid",
                "not a valid ISO 11649 Creditor Reference "
                "('RF' + two check digits + 1-21 alphanumeric characters)",
                "IG 2.12.2",
            )
    else:  # NON
        if reference:
            out.error(
                "reference",
                "not_empty",
                "the reference must be empty when the reference type is NON",
                "IG 4.2.2 line 29",
            )


def _check_additional_information(out: _Collector, bill: QRBill) -> None:
    ustrd = bill.unstructured_message
    strd = bill.billing_information

    _check_charset(out, "unstructured_message", ustrd)
    _check_charset(out, "billing_information", strd)

    if len(ustrd) > MAX_ADDITIONAL_INFO:
        out.error(
            "unstructured_message",
            "too_long",
            f"exceeds the maximum of {MAX_ADDITIONAL_INFO} characters ({len(ustrd)})",
            "IG 4.2.2 line 30",
        )
    if len(strd) > MAX_ADDITIONAL_INFO:
        out.error(
            "billing_information",
            "too_long",
            f"exceeds the maximum of {MAX_ADDITIONAL_INFO} characters ({len(strd)})",
            "IG 4.2.2 line 32",
        )
    if len(ustrd) + len(strd) > MAX_ADDITIONAL_INFO:
        out.error(
            "unstructured_message",
            "too_long",
            "the unstructured message and the billing information together "
            f"must not exceed {MAX_ADDITIONAL_INFO} characters "
            f"({len(ustrd)} + {len(strd)})",
            "IG 4.3.3",
        )
    if strd and not re.match(r"^//[A-Za-z0-9]{2}", strd):
        # Line 32 has status "Additional": IG 4.1 states that a QR-bill with
        # errors in such a line may not be rejected, so this is a warning.
        out.warn(
            "billing_information",
            "syntax",
            "structured billing information should start with '//' followed "
            "by a two-character syntax code, e.g. '//S1/'",
            "IG 4.2.2 line 32",
        )


def _check_alternative_procedures(out: _Collector, bill: QRBill) -> None:
    procedures = bill.alternative_procedures
    if len(procedures) > 2:
        out.error(
            "alternative_procedures",
            "too_many",
            f"at most two alternative procedures are permitted, got {len(procedures)}",
            "IG 4.2.2 lines 33-34",
        )
    for index, value in enumerate(procedures, start=1):
        field = f"alternative_procedures[{index}]"
        _check_charset(out, field, value)
        if len(value) > 100:
            out.error(
                field,
                "too_long",
                f"exceeds the maximum of 100 characters ({len(value)})",
                "IG 4.2.2 lines 33-34",
            )
        if len(value) > 90:
            out.warn(
                field,
                "print_overflow",
                "only about 90 characters fit on one line of the payment part; "
                "the printed value will have to be shortened",
                "IG 3.5.5",
            )


def _check_module_size(out: _Collector, payload: str) -> None:
    """Warn when the symbol cannot meet the minimum printed module size.

    The guidelines contradict themselves here: chapter 6.4 fixes the printed
    symbol at 46 x 46 mm, chapter 6.3 demands modules of at least 0.4 mm, and
    chapter 6.2 explicitly allows version 25 with 117 x 117 modules, which
    yields 0.393 mm.  A payload that pushes the symbol past 115 modules is
    therefore legal but harder to scan, which is worth saying out loud.
    """
    from .layout import QR_SIZE
    from .qrcode import MIN_MODULE_MM, make_symbol, matrix_of

    try:
        modules = len(matrix_of(make_symbol(payload)))
    except ValueError:  # pragma: no cover - size already reported above
        return
    module_size = QR_SIZE / modules
    if module_size < MIN_MODULE_MM:
        out.warn(
            "payload",
            "module_size",
            f"the payload needs {modules} x {modules} modules, which at the "
            f"mandatory {QR_SIZE:g} mm gives {module_size:.3f} mm per module, "
            f"below the {MIN_MODULE_MM} mm minimum for printing; shorten the "
            f"content to keep the symbol scannable",
            "IG 6.3 versus 6.2/6.4",
        )


def validate(
    bill: QRBill, include_warnings: bool = True
) -> list[ValidationMessage]:
    """Return everything that is wrong with ``bill``.

    Warnings mark content that is legal but will not survive the printout
    unchanged; set ``include_warnings=False`` to get only the violations that
    make the bill invalid.
    """
    out = _Collector()

    _check_account(out, bill)
    _check_address(out, "creditor", bill.creditor, mandatory=True)
    _check_amount_currency(out, bill)
    _check_address(out, "debtor", bill.debtor, mandatory=False)
    _check_reference(out, bill)
    _check_additional_information(out, bill)
    _check_alternative_procedures(out, bill)

    try:
        from .payload import encode

        payload = encode(bill)
        size = len(payload.encode("utf-8"))
    except Exception:  # pragma: no cover - encoding cannot fail once validated
        payload, size = "", 0
    if size > MAX_QR_PAYLOAD_BYTES:
        out.error(
            "payload",
            "too_large",
            f"the payload is {size} bytes, the Swiss QR Code holds at most "
            f"{MAX_QR_PAYLOAD_BYTES}",
            "IG 6.2",
        )
    elif payload:
        _check_module_size(out, payload)

    if include_warnings:
        return out.messages
    return [m for m in out.messages if m.level is Severity.ERROR]


def errors(messages: Iterable[ValidationMessage]) -> list[ValidationMessage]:
    """Filter ``messages`` down to the ones with error severity."""
    return [m for m in messages if m.level is Severity.ERROR]


def ensure_valid(bill: QRBill) -> None:
    """Raise :class:`ValidationError` if ``bill`` violates a mandatory rule."""
    problems = errors(validate(bill))
    if problems:
        raise ValidationError(problems)
