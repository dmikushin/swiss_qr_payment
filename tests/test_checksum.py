"""Check digits and identifiers."""

from __future__ import annotations

import pytest

from swiss_qr_payment.checksum import (
    MOD10R_TABLE,
    format_creditor_reference,
    format_iban,
    format_qr_reference,
    iban_iid,
    is_qr_iban,
    is_valid_creditor_reference,
    is_valid_iban,
    is_valid_qr_reference,
    make_creditor_reference,
    make_qr_reference,
    mod10r_check_digit,
    mod10r_is_valid,
    mod97,
)


# ---------------------------------------------------------------------------
# Modulo 10 recursive, IG QR-bill Annex B
# ---------------------------------------------------------------------------
def test_mod10r_table_is_the_documented_permutation():
    """Every row is the first one rotated left by the row number."""
    first = MOD10R_TABLE[0]
    assert first == (0, 9, 4, 6, 8, 2, 7, 1, 3, 5)
    for carry, row in enumerate(MOD10R_TABLE):
        assert row == tuple(first[(carry + digit) % 10] for digit in range(10))


def test_mod10r_worked_example_from_the_guidelines():
    """Annex B: "21 00000 00003 13947 14300 0901" has the check digit 7."""
    assert mod10r_check_digit("21000000000313947143000901") == 7
    assert mod10r_is_valid("210000000003139471430009017")


def test_qr_reference_is_padded_to_twenty_seven_digits():
    reference = make_qr_reference("313947143000901")
    assert len(reference) == 27
    assert reference.startswith("00000000000")
    assert is_valid_qr_reference(reference)


def test_qr_reference_rejects_bad_input():
    assert not is_valid_qr_reference("21000000000313947143000901")  # 26 digits
    assert not is_valid_qr_reference("210000000003139471430009016")  # wrong digit
    assert not is_valid_qr_reference("0" * 27)  # all zeros
    assert not is_valid_qr_reference("21000000000313947143000901X")
    with pytest.raises(ValueError):
        make_qr_reference("not numeric")
    with pytest.raises(ValueError):
        make_qr_reference("1" * 27)


def test_qr_reference_is_printed_in_groups_of_five():
    assert (
        format_qr_reference("210000000003139471430009017")
        == "21 00000 00003 13947 14300 09017"
    )
    assert is_valid_qr_reference("21 00000 00003 13947 14300 09017")


# ---------------------------------------------------------------------------
# IBAN
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "iban",
    [
        "CH4431999123000889012",
        "CH5800791123000889012",
        "CH5204835012345671000",
        "CH6431961000004421557",
        "CH44 3199 9123 0008 8901 2",
    ],
)
def test_valid_ibans_from_the_guidelines(iban):
    assert is_valid_iban(iban)


@pytest.mark.parametrize(
    "iban",
    [
        "",
        "CH4431999123000889013",  # broken check digits
        "CH0031999123000889012",  # forbidden check digits
        "XX4431999123000889012",  # unknown country pattern still fails mod 97
        "CH44319991230008890",  # too short for CH
    ],
)
def test_invalid_ibans(iban):
    assert not is_valid_iban(iban)


def test_qr_iban_is_recognised_by_its_institution_id():
    assert iban_iid("CH4431999123000889012") == 31999
    assert is_qr_iban("CH4431999123000889012")
    assert not is_qr_iban("CH5800791123000889012")
    assert iban_iid("DE89370400440532013000") is None


def test_qr_iban_boundaries():
    """The QR-IID range is 30000 to 31999 inclusive."""
    for iid, expected in ((29999, False), (30000, True), (31999, True), (32000, False)):
        body = f"{iid:05d}" + "1230008890120"[: 17 - 5]
        candidate = "CH00" + body
        check = 98 - mod97(candidate)
        iban = f"CH{check:02d}{body}"
        assert is_valid_iban(iban)
        assert is_qr_iban(iban) is expected


def test_iban_is_printed_in_groups_of_four():
    assert format_iban("CH4431999123000889012") == "CH44 3199 9123 0008 8901 2"


# ---------------------------------------------------------------------------
# Creditor Reference, ISO 11649
# ---------------------------------------------------------------------------
def test_creditor_reference_check_digits():
    assert make_creditor_reference("539007547034") == "RF18539007547034"
    assert is_valid_creditor_reference("RF18539007547034")
    assert is_valid_creditor_reference("rf18 5390 0754 7034")


def test_annex_a_example_four_carries_a_wrong_check_digit():
    """A documented erratum of the guidelines, present since version 2.2."""
    assert not is_valid_creditor_reference("RF720191230100405JSH0438")
    assert make_creditor_reference("0191230100405JSH0438") == "RF240191230100405JSH0438"


@pytest.mark.parametrize(
    "reference",
    ["", "RF18", "XX18539007547034", "RF1853900754703400000000000", "RF18-5390"],
)
def test_invalid_creditor_references(reference):
    assert not is_valid_creditor_reference(reference)


def test_creditor_reference_body_length_is_checked():
    with pytest.raises(ValueError):
        make_creditor_reference("")
    with pytest.raises(ValueError):
        make_creditor_reference("A" * 22)


def test_creditor_reference_is_printed_in_groups_of_four():
    assert format_creditor_reference("RF18539007547034") == "RF18 5390 0754 7034"


def test_mod97_rejects_stray_characters():
    with pytest.raises(ValueError):
        mod97("CH44-3199")
