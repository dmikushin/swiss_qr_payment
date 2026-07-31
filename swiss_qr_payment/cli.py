"""Command line interface of the QR-bill generator.

Every element of the Swiss QR Code and every print option is reachable from
the command line.  A bill can be described entirely by options, entirely by a
JSON document, or by a JSON document that the options then override::

    swiss-qr-bill --account CH4431999123000889012 \\
        --creditor-name "Max Muster & Söhne" \\
        --creditor-street Musterstrasse --creditor-building-number 123 \\
        --creditor-postal-code 8000 --creditor-town Seldwyla \\
        --creditor-country CH \\
        --amount 1949.75 --reference 210000000003139471430009017 \\
        --language de --output bill.pdf

    swiss-qr-bill --from-json bill.json --output bill.svg
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from . import __version__
from .checksum import make_creditor_reference, make_qr_reference
from .draw import PrintOptions, layout_bill
from .fonts import PERMITTED_FONTS
from .model import Address, Language, QRBill, ReferenceType
from .payload import encode
from .render import render
from .validation import errors as validation_errors, validate

__all__ = ["main", "build_parser"]

_ADDRESS_FIELDS = (
    ("name", "name of the account holder or of the payer"),
    ("street", "street or P.O. box"),
    ("building-number", "building number"),
    ("postal-code", "postal code, without a country prefix"),
    ("town", "town"),
    ("country", "ISO 3166-1 alpha-2 country code"),
)


def _add_address_options(parser: argparse.ArgumentParser, role: str, label: str) -> None:
    group = parser.add_argument_group(f"{label} (data group of the QR code)")
    for field, help_text in _ADDRESS_FIELDS:
        group.add_argument(f"--{role}-{field}", metavar="TEXT", help=help_text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="swiss-qr-bill",
        description="Generate a Swiss QR-bill (payment part and receipt).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=__version__)

    source = parser.add_argument_group("input")
    source.add_argument(
        "--from-json",
        metavar="FILE",
        help="read the bill from a JSON document ('-' reads standard input); "
        "command line options take precedence over its content",
    )

    payment = parser.add_argument_group("payment data")
    payment.add_argument("--account", metavar="IBAN", help="IBAN or QR-IBAN of the creditor")
    payment.add_argument("--amount", metavar="VALUE", help="amount; omit to print a blank field")
    payment.add_argument("--currency", choices=("CHF", "EUR"), help="currency of the amount")
    payment.add_argument("--reference", metavar="TEXT", help="QR reference or Creditor Reference")
    payment.add_argument(
        "--reference-type",
        choices=[item.value for item in ReferenceType],
        help="reference type; inferred from the reference when omitted",
    )
    payment.add_argument("--message", metavar="TEXT", help="unstructured message")
    payment.add_argument(
        "--billing-information",
        metavar="TEXT",
        help="structured billing information, e.g. '//S1/10/1234/11/201021'",
    )
    payment.add_argument(
        "--alternative-procedure",
        metavar="TEXT",
        action="append",
        default=None,
        help="alternative procedure parameter; may be given at most twice",
    )

    _add_address_options(parser, "creditor", "creditor")
    _add_address_options(parser, "debtor", "ultimate debtor")

    printing = parser.add_argument_group("printing")
    printing.add_argument(
        "--language",
        choices=[item.value for item in Language],
        default="en",
        help="correspondence language of the headings",
    )
    printing.add_argument(
        "--font",
        default="Liberation Sans",
        help="typeface; one of " + ", ".join(sorted(PERMITTED_FONTS)),
    )
    printing.add_argument(
        "--page",
        choices=("a4", "slip"),
        default="a4",
        help="'a4' places the slip at the bottom of an A4 page",
    )
    printing.add_argument(
        "--separator",
        choices=("none", "solid", "dashed", "dotted"),
        default="solid",
        help="style of the separation lines",
    )
    printing.add_argument(
        "--no-scissors",
        dest="scissors",
        action="store_false",
        help="draw uninterrupted separation lines without the scissors symbol",
    )
    printing.add_argument(
        "--separator-text",
        action="store_true",
        help="print 'Separate before paying in' instead of the scissors symbol",
    )
    printing.add_argument(
        "--force-country-prefix",
        action="store_true",
        help="print the country code in front of Swiss postal codes too",
    )
    printing.add_argument("--dpi", type=int, default=300, help="resolution of PNG output")

    output = parser.add_argument_group("output")
    output.add_argument(
        "--output",
        "-o",
        metavar="FILE",
        help="write the bill to this file; the extension selects "
        "the format (.pdf, .svg, .png)",
    )
    output.add_argument(
        "--print-payload",
        action="store_true",
        help="write the Swiss QR Code payload to standard output",
    )
    output.add_argument(
        "--check-only",
        action="store_true",
        help="only validate the bill and report the findings",
    )
    output.add_argument(
        "--no-check",
        dest="check",
        action="store_false",
        help="render even when the bill violates the standard",
    )

    helpers = parser.add_argument_group("reference helpers")
    helpers.add_argument(
        "--make-qr-reference",
        metavar="DIGITS",
        help="print the 27 digit QR reference for the given digits and exit",
    )
    helpers.add_argument(
        "--make-creditor-reference",
        metavar="TEXT",
        help="print the ISO 11649 Creditor Reference for the given text and exit",
    )
    return parser


def _address(prefix: str, args: argparse.Namespace, defaults: dict[str, Any]) -> Address:
    values = dict(defaults)
    for field, _ in _ADDRESS_FIELDS:
        attribute = f"{prefix}_{field.replace('-', '_')}"
        given = getattr(args, attribute, None)
        if given is not None:
            values[field.replace("-", "_")] = given
    return Address(**{key: values.get(key, "") or "" for key in (
        "name", "street", "building_number", "postal_code", "town", "country"
    )})


def _bill_from_args(args: argparse.Namespace) -> QRBill:
    document: dict[str, Any] = {}
    if args.from_json:
        if args.from_json == "-":
            document = json.load(sys.stdin)
        else:
            with open(args.from_json, encoding="utf-8") as handle:
                document = json.load(handle)

    def pick(name: str, default: Any = None) -> Any:
        given = getattr(args, name, None)
        if given is not None:
            return given
        return document.get(name, default)

    return QRBill(
        account=pick("account", "") or "",
        creditor=_address("creditor", args, document.get("creditor", {})),
        # QRBill accepts the notations a user may type and reports the rest
        # as a ValueError, which main() turns into a message.
        amount=pick("amount"),
        currency=pick("currency", "CHF") or "CHF",
        debtor=_address("debtor", args, document.get("debtor", {})),
        reference_type=pick("reference_type"),
        reference=pick("reference", "") or "",
        unstructured_message=pick("message", "") or "",
        billing_information=pick("billing_information", "") or "",
        alternative_procedures=pick("alternative_procedure", None)
        or document.get("alternative_procedures", []),
    )


def _print_options(args: argparse.Namespace) -> PrintOptions:
    return PrintOptions(
        language=args.language,
        font_family=args.font,
        page=args.page,
        separator=args.separator,
        scissors=args.scissors,
        separator_text=args.separator_text,
        force_country_prefix=args.force_country_prefix,
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.make_qr_reference is not None:
        print(make_qr_reference(args.make_qr_reference))
        return 0
    if args.make_creditor_reference is not None:
        print(make_creditor_reference(args.make_creditor_reference))
        return 0

    try:
        bill = _bill_from_args(args)
    except (ValueError, OSError, json.JSONDecodeError) as error:
        print(error, file=sys.stderr)
        return 2
    messages = validate(bill)
    problems = validation_errors(messages)
    for message in messages:
        print(message, file=sys.stderr)

    if args.check_only:
        if not messages:
            print("the bill complies with the Implementation Guidelines")
        return 1 if problems else 0

    if problems and args.check:
        print(
            f"{len(problems)} error(s); use --no-check to render anyway",
            file=sys.stderr,
        )
        return 1

    if args.print_payload:
        sys.stdout.write(encode(bill))
        sys.stdout.write("\n")

    if args.output:
        drawing = layout_bill(bill, _print_options(args))
        render(drawing, args.output, args.font, dpi=args.dpi)
        print(args.output)
    elif not args.print_payload:
        parser.error("nothing to do: give --output, --print-payload or --check-only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
