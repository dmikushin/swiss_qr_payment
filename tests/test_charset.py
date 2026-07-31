"""The character set restriction of IG QR-bill 4.1.1."""

from __future__ import annotations

import pytest

from swiss_qr_payment.charset import (
    ALLOWED_RANGES,
    illegal_chars,
    is_allowed_char,
    is_allowed_text,
    transliterate,
)


def test_the_permitted_ranges_are_the_ones_the_guidelines_list():
    assert ALLOWED_RANGES == (
        (0x0020, 0x007E),
        (0x00A0, 0x00FF),
        (0x0100, 0x017F),
        (0x0218, 0x021B),
        (0x20AC, 0x20AC),
    )


@pytest.mark.parametrize(
    "codepoint",
    [0x0020, 0x007E, 0x00A0, 0x00FF, 0x0100, 0x017F, 0x0218, 0x021B, 0x20AC],
)
def test_range_boundaries_are_inside(codepoint):
    assert is_allowed_char(chr(codepoint))


@pytest.mark.parametrize(
    "codepoint",
    [0x0000, 0x0009, 0x000A, 0x000D, 0x001F, 0x007F, 0x009F, 0x0180, 0x0217, 0x021C,
     0x0400, 0x2026, 0x20AB, 0x20AD, 0x1F600],
)
def test_range_boundaries_are_outside(codepoint):
    assert not is_allowed_char(chr(codepoint))


def test_swiss_and_romanian_text_is_accepted():
    assert is_allowed_text("Max Muster & Söhne, Zürich, Genève, Ţară Șiș")
    assert is_allowed_text("\u20ac 1 234.56")
    assert is_allowed_text("\u0152uvre \u0132ssel \u0110\u0103ng")  # Latin Extended-A


def test_typographic_dashes_are_not_permitted():
    assert not is_allowed_text("—")
    assert illegal_chars("ab—cd—ef") == ["—"]
    assert illegal_chars("plain") == []
    assert illegal_chars("Кириллица") == list(dict.fromkeys("Кириллица"))


@pytest.mark.parametrize(
    "source, expected",
    [
        ("Zürich", "Zürich"),
        ("Œuvre", "Œuvre"),  # permitted, Latin Extended-A
        ("Ĳssel", "Ĳssel"),
        ("caffè", "caffè"),
        ("em—dash", "em-dash"),
        ("quote\u2019s", "quote's"),
        ("a\u00a0b", "a\u00a0b"),  # permitted, Latin-1 Supplement
        ("\u1e9etrasse", "SStrasse"),
        ("minus\u2212sign", "minus-sign"),
        ("prijs\u20ac", "prijs\u20ac"),
        ("ellipsis\u2026", "ellipsis..."),
    ],
)
def test_transliteration(source, expected):
    result = transliterate(source)
    assert result == expected
    assert is_allowed_text(result)


def test_transliteration_always_produces_a_legal_string():
    sample = "Привет 世界 🙂 Ǆ ǅ ǆ"
    result = transliterate(sample)
    assert is_allowed_text(result)
    assert len(result) >= 1
