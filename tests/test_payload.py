"""The payload must reproduce the examples of Annex A of the guidelines.

``annex_a_examples.json`` is generated from the official PDF by
``tools/extract_annex_examples.py``; it holds the 34 element values of each
of the six example bills exactly as the standard prints them.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from swiss_qr_payment import Address, QRBill, decode, encode
from swiss_qr_payment.payload import MAX_LINES, MIN_LINES, split_lines
from swiss_qr_payment.validation import Severity, validate

EXAMPLES = json.loads(
    (pathlib.Path(__file__).parent / "annex_a_examples.json").read_text("utf-8")
)

#: Annex A example 4 carries the Creditor Reference "RF72019...", whose check
#: digits are wrong: ISO 7064 mod-97-10 yields 49 instead of 1, so the correct
#: value would be "RF24...".  The same mistake is present in versions 2.2, 2.3
#: and 2.4 of the guidelines.  The example is therefore expected to fail
#: validation, and doing so proves the check is actually implemented.
ERRATUM_EXAMPLES = {4}


def _bill_from_lines(lines: list[str]) -> QRBill:
    return QRBill(
        account=lines[3],
        creditor=Address(*lines[5:11]),
        amount=lines[18] or None,
        currency=lines[19],
        debtor=Address(*lines[21:27]),
        reference_type=lines[27] or None,
        reference=lines[28],
        unstructured_message=lines[29],
        billing_information=lines[31],
        alternative_procedures=[value for value in lines[32:34] if value],
    )


def _expected(lines: list[str]) -> list[str]:
    """Trailing "Additional" elements are omitted when unused."""
    trimmed = list(lines)
    while len(trimmed) > MIN_LINES and not trimmed[-1]:
        trimmed.pop()
    return trimmed


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda e: f"annex-a-{e['example']}")
def test_encoding_matches_annex_a(example):
    bill = _bill_from_lines(example["lines"])
    assert split_lines(encode(bill)) == _expected(example["lines"])


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda e: f"annex-a-{e['example']}")
def test_decoding_is_the_inverse_of_encoding(example):
    bill = _bill_from_lines(example["lines"])
    payload = encode(bill)
    assert encode(decode(payload)) == payload


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda e: f"annex-a-{e['example']}")
def test_annex_a_examples_are_valid(example):
    bill = _bill_from_lines(example["lines"])
    errors = [m for m in validate(bill) if m.level == Severity.ERROR]
    if example["example"] in ERRATUM_EXAMPLES:
        assert [m.field for m in errors] == ["reference"], (
            "the known erratum of Annex A example 4 is no longer detected: "
            f"{errors}"
        )
    else:
        assert not errors, errors


def test_line_count_is_within_the_permitted_range():
    for example in EXAMPLES:
        bill = _bill_from_lines(example["lines"])
        count = len(split_lines(encode(bill)))
        assert MIN_LINES <= count <= MAX_LINES


def test_payload_has_no_trailing_separator():
    bill = _bill_from_lines(EXAMPLES[0]["lines"])
    payload = encode(bill)
    assert not payload.endswith("\r\n")
    assert not payload.endswith("\n")


def test_line_separator_may_be_lf_only():
    bill = _bill_from_lines(EXAMPLES[0]["lines"])
    assert "\r" not in encode(bill, line_separator="\n")
    with pytest.raises(ValueError):
        encode(bill, line_separator="\r")


def test_ultimate_creditor_is_always_empty():
    bill = _bill_from_lines(EXAMPLES[0]["lines"])
    assert split_lines(encode(bill))[11:18] == [""] * 7


def test_reference_type_non_clears_the_reference():
    bill = QRBill(
        account="CH5800791123000889012",
        creditor=Address("A", "B", "1", "8000", "Zurich", "CH"),
        reference_type="NON",
        reference="ignored",
    )
    assert split_lines(encode(bill))[28] == ""


def test_billing_information_is_kept_as_a_placeholder_for_alternatives():
    """Line 32 must be present, even empty, when line 33 is used."""
    bill = QRBill(
        account="CH5800791123000889012",
        creditor=Address("A", "B", "1", "8000", "Zurich", "CH"),
        alternative_procedures=["eBill/B/user@example.com"],
    )
    lines = split_lines(encode(bill))
    assert len(lines) == 33
    assert lines[31] == ""
    assert lines[32] == "eBill/B/user@example.com"


def test_decoding_rejects_a_broken_payload():
    with pytest.raises(ValueError):
        decode("SPC\r\n0200\r\n1")
    with pytest.raises(ValueError):
        decode("XXX\r\n" + "\r\n".join([""] * 30))


def test_decoding_tolerates_a_trailing_separator():
    bill = _bill_from_lines(EXAMPLES[0]["lines"])
    payload = encode(bill)
    assert encode(decode(payload + "\r\n")) == payload


# ---------------------------------------------------------------------------
# input the standard no longer allows
# ---------------------------------------------------------------------------
def test_decoding_refuses_a_combined_address():
    """Address type "K" was withdrawn with version 2.3 and its sub-elements
    mean something else; parsing it as a structured address would silently
    move the town into the building number."""
    lines = list(EXAMPLES[0]["lines"])
    lines[4] = "K"
    lines[6] = "Musterstrasse 123"
    lines[7] = "8000 Seldwyla"
    lines[8] = lines[9] = ""
    with pytest.raises(ValueError, match="address type"):
        decode("\r\n".join(lines))


@pytest.mark.parametrize(
    "amount", ["NaN", "nan", "Infinity", "-Inf", "sNaN", "abc", "1,5", True, False]
)
def test_unusable_amounts_are_rejected_as_value_errors(amount):
    with pytest.raises(ValueError):
        QRBill(account="CH5800791123000889012", amount=amount)


@pytest.mark.parametrize(
    "amount, expected", [("1'949.75", "1949.75"), ("1 949.75", "1949.75"),
                         ("1\u2019949.75", "1949.75"), (1949.75, "1949.75"),
                         (1949, "1949.00")]
)
def test_the_notations_a_user_may_type_are_accepted(amount, expected):
    bill = QRBill(account="CH5800791123000889012", amount=amount)
    assert str(bill.amount) == expected


def test_an_enormous_amount_is_a_value_error_not_a_decimal_error():
    with pytest.raises(ValueError):
        QRBill(account="CH5800791123000889012", amount="1E+40")
