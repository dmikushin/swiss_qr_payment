"""The rule checks of the Implementation Guidelines."""

from __future__ import annotations

import pytest

from swiss_qr_payment import Address, QRBill, ValidationError, ensure_valid
from swiss_qr_payment.model import MAX_QR_PAYLOAD_BYTES
from swiss_qr_payment.validation import Severity, validate

CREDITOR = Address("Muster AG", "Musterstrasse", "123", "8000", "Seldwyla", "CH")
DEBTOR = Address("Simon Muster", "Musterstrasse", "1", "8000", "Seldwyla", "CH")
QR_IBAN = "CH4431999123000889012"
IBAN = "CH5800791123000889012"
QR_REFERENCE = "210000000003139471430009017"
CREDITOR_REFERENCE = "RF18539007547034"


def codes(bill: QRBill) -> set[tuple[str, str]]:
    return {
        (message.field, message.code)
        for message in validate(bill)
        if message.level == Severity.ERROR
    }


def base(**changes) -> QRBill:
    values = dict(
        account=IBAN,
        creditor=CREDITOR,
        amount="100.00",
        currency="CHF",
        debtor=DEBTOR,
        reference=CREDITOR_REFERENCE,
    )
    values.update(changes)
    return QRBill(**values)


def test_a_complete_bill_passes():
    assert not codes(base())
    ensure_valid(base())


# ---------------------------------------------------------------------------
# account
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "account, expected",
    [
        ("", ("account", "missing")),
        ("DE89370400440532013000", ("account", "country")),
        ("CH4431999123000889013", ("account", "checksum")),
    ],
)
def test_account_errors(account, expected):
    assert expected in codes(base(account=account, reference="", reference_type="NON"))


def test_liechtenstein_accounts_are_accepted():
    bill = base(account="LI0308800000022875748", reference="", reference_type="NON")
    assert not codes(bill)


# ---------------------------------------------------------------------------
# reference type versus account
# ---------------------------------------------------------------------------
def test_qr_iban_requires_a_qr_reference():
    assert ("reference_type", "combination") in codes(
        base(account=QR_IBAN, reference=CREDITOR_REFERENCE)
    )
    assert not codes(base(account=QR_IBAN, reference=QR_REFERENCE))


def test_a_qr_reference_requires_a_qr_iban():
    assert ("reference_type", "combination") in codes(
        base(account=IBAN, reference=QR_REFERENCE)
    )


def test_a_bad_qr_reference_is_rejected():
    assert ("reference", "invalid") in codes(
        base(account=QR_IBAN, reference="210000000003139471430009016")
    )


def test_a_bad_creditor_reference_is_rejected():
    assert ("reference", "invalid") in codes(base(reference="RF19539007547034"))


def test_reference_type_non_must_have_no_reference():
    bill = base(reference_type="NON", reference="12345")
    assert ("reference", "not_empty") in codes(bill)


def test_a_qr_reference_may_not_be_used_with_euro():
    bill = base(account=QR_IBAN, reference=QR_REFERENCE, currency="EUR")
    assert ("currency", "combination") in codes(bill)


def test_euro_is_allowed_with_a_plain_iban():
    assert not codes(base(currency="EUR"))


# ---------------------------------------------------------------------------
# amount and currency
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("amount", ["0.004", "-1.00", "1000000000.00"])
def test_amount_out_of_range(amount):
    assert ("amount", "range") in codes(base(amount=amount))


def test_amounts_are_quantised_to_two_decimals():
    assert str(base(amount="0.005").amount) == "0.01"
    assert str(base(amount="1.004").amount) == "1.00"
    assert str(base(amount="1 234.5").amount) == "1234.50"


def test_amount_may_be_omitted():
    assert not codes(base(amount=None))


def test_zero_amount_needs_the_do_not_use_notice():
    assert ("amount", "range") in codes(base(amount="0.00"))
    assert not codes(
        base(amount="0.00", unstructured_message="DO NOT USE FOR PAYMENT")
    )
    assert not codes(
        base(amount="0.00", unstructured_message="NICHT ZUR ZAHLUNG VERWENDEN")
    )


def test_only_chf_and_eur_are_permitted():
    assert ("currency", "unsupported") in codes(base(currency="USD"))


# ---------------------------------------------------------------------------
# addresses
# ---------------------------------------------------------------------------
def test_the_creditor_is_mandatory():
    assert ("creditor", "missing") in codes(base(creditor=Address()))


def test_the_debtor_may_be_omitted_entirely():
    assert not codes(base(debtor=Address()))


def test_a_partial_debtor_is_rejected():
    problems = codes(base(debtor=Address(name="Simon Muster")))
    assert ("debtor.postal_code", "missing") in problems
    assert ("debtor.town", "missing") in problems
    assert ("debtor.country", "missing") in problems


@pytest.mark.parametrize(
    "field, value, code",
    [
        ("name", "x" * 71, "too_long"),
        ("street", "x" * 71, "too_long"),
        ("building_number", "x" * 17, "too_long"),
        ("postal_code", "x" * 17, "too_long"),
        ("town", "x" * 36, "too_long"),
    ],
)
def test_address_length_limits(field, value, code):
    creditor = Address(**{**CREDITOR.__dict__, field: value})
    assert (f"creditor.{field}", code) in codes(base(creditor=creditor))


def test_the_country_must_be_an_iso_code():
    creditor = Address(**{**CREDITOR.__dict__, "country": "XX"})
    assert ("creditor.country", "country") in codes(base(creditor=creditor))


def test_the_postal_code_carries_no_country_prefix():
    creditor = Address(**{**CREDITOR.__dict__, "postal_code": "CH-8000"})
    assert ("creditor.postal_code", "country_prefix") in codes(base(creditor=creditor))


def test_illegal_characters_are_reported():
    creditor = Address(**{**CREDITOR.__dict__, "name": "Пример"})
    assert ("creditor.name", "charset") in codes(base(creditor=creditor))


# ---------------------------------------------------------------------------
# additional information
# ---------------------------------------------------------------------------
def test_the_unstructured_message_is_limited_to_140_characters():
    assert ("unstructured_message", "too_long") in codes(
        base(unstructured_message="x" * 141)
    )


def test_message_and_billing_information_share_the_limit():
    bill = base(
        unstructured_message="x" * 100,
        billing_information="//S1/" + "y" * 45,
    )
    assert ("unstructured_message", "too_long") in codes(bill)


def test_billing_information_without_a_syntax_code_only_warns():
    """Line 32 has status "Additional"; IG 4.1 forbids rejecting a bill over
    an error in such a line, so this may not be a hard error."""
    bill = base(billing_information="10/1234")
    assert not codes(bill)
    warnings = [m for m in validate(bill) if m.level is Severity.WARNING]
    assert [(m.field, m.code) for m in warnings] == [("billing_information", "syntax")]
    assert not codes(base(billing_information="//S1/10/1234"))
    assert not validate(base(billing_information="//S1/10/1234"))


# ---------------------------------------------------------------------------
# alternative procedures
# ---------------------------------------------------------------------------
def test_at_most_two_alternative_procedures():
    bill = base(alternative_procedures=["a/1", "b/2", "c/3"])
    assert ("alternative_procedures", "too_many") in codes(bill)


def test_an_alternative_procedure_is_limited_to_100_characters():
    bill = base(alternative_procedures=["eBill/" + "x" * 95])
    assert ("alternative_procedures[1]", "too_long") in codes(bill)


def test_a_long_alternative_procedure_warns_about_the_printout():
    bill = base(alternative_procedures=["eBill/" + "x" * 88])
    warnings = [m for m in validate(bill) if m.level == Severity.WARNING]
    assert any(m.code == "print_overflow" for m in warnings)


# ---------------------------------------------------------------------------
# payload size
# ---------------------------------------------------------------------------
def test_the_largest_valid_bill_still_fits_into_the_symbol():
    """Filling every element to its limit stays below the 997 byte budget."""
    bill = base(
        unstructured_message="x" * 140,
        creditor=Address("M" * 70, "S" * 70, "1234567890123456", "8000", "T" * 35, "CH"),
        debtor=Address("D" * 70, "S" * 70, "1234567890123456", "8000", "T" * 35, "CH"),
        alternative_procedures=["a/" + "x" * 98, "b/" + "y" * 98],
    )
    assert not codes(bill)
    assert len(bill.payload().encode("utf-8")) <= MAX_QR_PAYLOAD_BYTES


def test_an_oversized_payload_is_rejected():
    bill = base(creditor=Address("M" * 1200, "S", "1", "8000", "Town", "CH"))
    assert ("payload", "too_large") in codes(bill)


def test_ensure_valid_raises_with_every_problem():
    with pytest.raises(ValidationError) as info:
        ensure_valid(base(account="", currency="USD"))
    assert len(info.value.messages) >= 2


def test_the_do_not_use_notice_requires_a_zero_amount():
    """IG 4.4 binds the two together in both directions."""
    assert ("amount", "notification") in codes(
        base(amount="10.00", unstructured_message="DO NOT USE FOR PAYMENT")
    )
    assert ("amount", "notification") in codes(
        base(amount=None, unstructured_message="NE PAS UTILISER POUR LE PAIEMENT")
    )
    assert not codes(base(amount="0.00", unstructured_message="DO NOT USE FOR PAYMENT"))
