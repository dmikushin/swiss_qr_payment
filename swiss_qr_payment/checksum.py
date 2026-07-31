"""Check-digit algorithms used by the Swiss QR-bill.

* IBAN            -- ISO 13616, mod-97-10 (ISO 7064)
* QR reference    -- 27 digits, "Modulo 10 recursive" (IG QR-bill, Annex B)
* Creditor Ref.   -- ISO 11649, "RF" + mod-97-10 check digits
"""

from __future__ import annotations

import re

__all__ = [
    "MOD10R_TABLE",
    "mod10r_check_digit",
    "mod10r_is_valid",
    "mod97",
    "is_valid_iban",
    "is_qr_iban",
    "iban_iid",
    "format_iban",
    "make_qr_reference",
    "is_valid_qr_reference",
    "format_qr_reference",
    "make_creditor_reference",
    "is_valid_creditor_reference",
    "format_creditor_reference",
]

# ---------------------------------------------------------------------------
# Modulo 10 recursive (IG QR-bill Annex B, figure "Table for modulo 10
# recursive").  Row = carry-over from the previous step, column = next digit,
# cell = new carry-over.
# ---------------------------------------------------------------------------
MOD10R_TABLE: tuple[tuple[int, ...], ...] = (
    (0, 9, 4, 6, 8, 2, 7, 1, 3, 5),
    (9, 4, 6, 8, 2, 7, 1, 3, 5, 0),
    (4, 6, 8, 2, 7, 1, 3, 5, 0, 9),
    (6, 8, 2, 7, 1, 3, 5, 0, 9, 4),
    (8, 2, 7, 1, 3, 5, 0, 9, 4, 6),
    (2, 7, 1, 3, 5, 0, 9, 4, 6, 8),
    (7, 1, 3, 5, 0, 9, 4, 6, 8, 2),
    (1, 3, 5, 0, 9, 4, 6, 8, 2, 7),
    (3, 5, 0, 9, 4, 6, 8, 2, 7, 1),
    (5, 0, 9, 4, 6, 8, 2, 7, 1, 3),
)


def mod10r_check_digit(digits: str) -> int:
    """Return the modulo-10-recursive check digit for a string of digits."""
    if not digits.isdigit():
        raise ValueError(f"non-numeric input for modulo 10 recursive: {digits!r}")
    carry = 0
    for char in digits:
        carry = MOD10R_TABLE[carry][int(char)]
    return (10 - carry) % 10


def mod10r_is_valid(digits: str) -> bool:
    """Return True if the last digit of ``digits`` is its own check digit."""
    if len(digits) < 2 or not digits.isdigit():
        return False
    return mod10r_check_digit(digits[:-1]) == int(digits[-1])


# ---------------------------------------------------------------------------
# Modulo 97-10 (ISO 7064) -- shared by IBAN and ISO 11649
# ---------------------------------------------------------------------------
def mod97(value: str) -> int:
    """Compute the ISO 7064 mod-97-10 residue of an IBAN-like string.

    The first four characters are moved to the end, letters are replaced by
    their position in the alphabet plus 9 (A=10 ... Z=35) and the resulting
    decimal number is reduced modulo 97.
    """
    rotated = value[4:] + value[:4]
    total = 0
    for char in rotated:
        if char.isdigit():
            total = total * 10 + int(char)
        elif "A" <= char.upper() <= "Z":
            total = total * 100 + (ord(char.upper()) - 55)
        else:
            raise ValueError(f"invalid character {char!r} in {value!r}")
        total %= 97
    return total


_IBAN_RE = re.compile(r"^[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}$")


def is_valid_iban(iban: str) -> bool:
    """Return True if ``iban`` is structurally valid and passes mod-97-10."""
    compact = iban.replace(" ", "").upper()
    if not _IBAN_RE.match(compact):
        return False
    if compact[2:4] in ("00", "01", "99"):
        return False
    try:
        return mod97(compact) == 1
    except ValueError:
        return False


def iban_iid(iban: str) -> int | None:
    """Return the institution identification (IID) of a CH/LI IBAN.

    The IID occupies positions 5-9 (1-based) of a Swiss or Liechtenstein IBAN.
    Returns ``None`` for other countries or malformed input.
    """
    compact = iban.replace(" ", "").upper()
    if len(compact) < 9 or compact[:2] not in ("CH", "LI"):
        return None
    part = compact[4:9]
    if not part.isdigit():
        return None
    return int(part)


def is_qr_iban(iban: str) -> bool:
    """Return True if ``iban`` is a QR-IBAN (IID in the range 30000-31999)."""
    iid = iban_iid(iban)
    return iid is not None and 30000 <= iid <= 31999


def format_iban(iban: str) -> str:
    """Format an IBAN for printing: blocks of four, separated by spaces."""
    compact = iban.replace(" ", "").upper()
    return " ".join(compact[i : i + 4] for i in range(0, len(compact), 4))


# ---------------------------------------------------------------------------
# QR reference (27 digits)
# ---------------------------------------------------------------------------
def make_qr_reference(raw: str) -> str:
    """Build a full 27-digit QR reference from up to 26 significant digits."""
    digits = re.sub(r"\s", "", raw)
    if not digits.isdigit():
        raise ValueError(f"QR reference must be numeric: {raw!r}")
    if len(digits) > 26:
        raise ValueError(
            f"QR reference base must not exceed 26 digits, got {len(digits)}"
        )
    base = digits.rjust(26, "0")
    return base + str(mod10r_check_digit(base))


def is_valid_qr_reference(reference: str) -> bool:
    """Validate a 27-digit QR reference (length, digits, check digit, non-zero)."""
    digits = re.sub(r"\s", "", reference)
    if len(digits) != 27 or not digits.isdigit():
        return False
    if set(digits) == {"0"}:
        return False
    return mod10r_is_valid(digits)


def format_qr_reference(reference: str) -> str:
    """Format a QR reference for printing: blocks of five, right justified."""
    digits = re.sub(r"\s", "", reference)
    head = len(digits) % 5
    groups = [digits[:head]] if head else []
    groups += [digits[i : i + 5] for i in range(head, len(digits), 5)]
    return " ".join(groups)


# ---------------------------------------------------------------------------
# Creditor Reference (ISO 11649)
# ---------------------------------------------------------------------------
_SCOR_RE = re.compile(r"^RF[0-9]{2}[A-Za-z0-9]{1,21}$")


def make_creditor_reference(raw: str) -> str:
    """Build an ISO 11649 Creditor Reference from its significant part."""
    body = re.sub(r"\s", "", raw).upper()
    if not body.isalnum():
        raise ValueError(f"creditor reference must be alphanumeric: {raw!r}")
    if not 1 <= len(body) <= 21:
        raise ValueError(
            f"creditor reference body must be 1-21 characters, got {len(body)}"
        )
    # mod97() rearranges the first four characters to the end, so the prefix
    # is passed in its "RF00" position and lands behind the body, which is
    # what ISO 7064 requires.
    check = 98 - mod97("RF00" + body)
    return f"RF{check:02d}{body}"


def is_valid_creditor_reference(reference: str) -> bool:
    """Validate an ISO 11649 Creditor Reference."""
    compact = re.sub(r"\s", "", reference).upper()
    if not _SCOR_RE.match(compact):
        return False
    try:
        return mod97(compact) == 1
    except ValueError:
        return False


def format_creditor_reference(reference: str) -> str:
    """Format a Creditor Reference for printing: blocks of four."""
    compact = re.sub(r"\s", "", reference).upper()
    return " ".join(compact[i : i + 4] for i in range(0, len(compact), 4))
