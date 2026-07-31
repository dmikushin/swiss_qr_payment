"""MCP server: lets an agent issue Swiss QR-bills.

Start it over stdio with the console script ``swiss-qr-bill-mcp``, or with
``python -m swiss_qr_payment.mcp_server``.  Example client configuration::

    {
      "mcpServers": {
        "swiss-qr-bill": {
          "command": "swiss-qr-bill-mcp",
          "env": {"SWISS_QR_BILL_OUTPUT_DIR": "/srv/invoices"}
        }
      }
    }

``SWISS_QR_BILL_OUTPUT_DIR`` confines every file the agent writes to one
directory; without it, paths are resolved against the working directory.

Install the dependencies with ``pip install swiss-qr-payment[mcp]``.
"""

from __future__ import annotations

import os
import pathlib
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, Field

from . import __version__
from .checksum import (
    format_creditor_reference,
    format_iban,
    format_qr_reference,
    is_qr_iban,
    make_creditor_reference,
    make_qr_reference,
)
from .draw import PrintOptions, layout_bill
from .format import address_lines, format_display_amount, format_display_reference
from .model import Address, QRBill
from .payload import decode as decode_payload
from .payload import encode
from .qrcode import make_symbol, matrix_of
from .render import render
from .validation import validate

__all__ = ["server", "main"]

server = MCPServer(
    name="swiss-qr-bill",
    version=__version__,
    instructions=(
        "Issues Swiss QR-bills: the payment part and receipt that a Swiss "
        "invoice must carry. Build one with create_bill, which writes a "
        "print-ready PDF, SVG or PNG and returns the path. Check a draft "
        "first with check_bill if you are unsure about the data; both tools "
        "report every rule of the Swiss Implementation Guidelines that the "
        "content violates, quoting the chapter. Use make_reference to obtain "
        "a reference with correct check digits, read_bill to verify a file "
        "that was produced, and decode_bill to understand the content of a "
        "Swiss QR Code that was scanned elsewhere."
    ),
)


# ---------------------------------------------------------------------------
# input models
# ---------------------------------------------------------------------------
class AddressInput(BaseModel):
    """A structured postal address."""

    name: Annotated[
        str, Field(description="Company name, or first and last name; up to 70 characters")
    ]
    street: Annotated[str, Field(description="Street or P.O. box, without the number")] = ""
    building_number: Annotated[str, Field(description="Building number")] = ""
    postal_code: Annotated[
        str, Field(description="Postal code, without a country prefix such as 'CH-'")
    ]
    town: Annotated[str, Field(description="Town")]
    country: Annotated[
        str, Field(description="ISO 3166-1 alpha-2 country code, for instance CH or DE")
    ] = "CH"

    def to_address(self) -> Address:
        return Address(
            name=self.name,
            street=self.street,
            building_number=self.building_number,
            postal_code=self.postal_code,
            town=self.town,
            country=self.country,
        )


class BillInput(BaseModel):
    """Everything the Swiss QR Code of a bill can carry."""

    account: Annotated[
        str,
        Field(
            description=(
                "IBAN or QR-IBAN of the payee, held in Switzerland or "
                "Liechtenstein. A QR-IBAN (institution number 30000 to 31999) "
                "requires a QR reference; an ordinary IBAN takes a Creditor "
                "Reference or none at all."
            )
        ),
    ]
    creditor: Annotated[AddressInput, Field(description="The payee; must match the account holder")]
    amount: Annotated[
        str | None,
        Field(
            description=(
                "Amount, for instance '1949.75'. Leave it out to print an "
                "empty amount field for the payer to fill in."
            )
        ),
    ] = None
    currency: Annotated[Literal["CHF", "EUR"], Field(description="Currency")] = "CHF"
    debtor: Annotated[
        AddressInput | None,
        Field(
            description=(
                "The payer. Leave it out to print an empty field for the "
                "payer to fill in."
            )
        ),
    ] = None
    reference: Annotated[
        str,
        Field(
            description=(
                "27 digit QR reference, or an ISO 11649 Creditor Reference "
                "starting with RF. Build one with make_reference; the check "
                "digits are verified."
            )
        ),
    ] = ""
    reference_type: Annotated[
        Literal["QRR", "SCOR", "NON"] | None,
        Field(description="Normally left out: it follows from the reference"),
    ] = None
    message: Annotated[
        str,
        Field(description="Unstructured message to the payee, up to 140 characters"),
    ] = ""
    billing_information: Annotated[
        str,
        Field(
            description=(
                "Structured billing information in Swico syntax, for instance "
                "'//S1/10/1234/11/201021'. Shares the 140 character budget "
                "with the message."
            )
        ),
    ] = ""
    alternative_procedures: Annotated[
        list[str],
        Field(
            description=(
                "At most two alternative payment procedures, for instance "
                "'eBill/B/payer@example.com'"
            )
        ),
    ] = []

    def to_bill(self) -> QRBill:
        return QRBill(
            account=self.account,
            creditor=self.creditor.to_address(),
            amount=self.amount,
            currency=self.currency,
            debtor=self.debtor.to_address() if self.debtor else Address(),
            reference_type=self.reference_type,
            reference=self.reference,
            unstructured_message=self.message,
            billing_information=self.billing_information,
            alternative_procedures=list(self.alternative_procedures),
        )


class PrintInput(BaseModel):
    """How the slip is printed."""

    language: Annotated[
        Literal["de", "fr", "it", "en", "rm"],
        Field(description="Language of the headings on the slip"),
    ] = "en"
    font: Annotated[
        Literal["Liberation Sans", "Arial", "Helvetica", "Frutiger"],
        Field(description="Typeface; the guidelines permit only these four"),
    ] = "Liberation Sans"
    page: Annotated[
        Literal["a4", "slip"],
        Field(
            description=(
                "'a4' places the slip at the bottom of an A4 page, ready to "
                "append to an invoice; 'slip' emits the 210 x 105 mm slip alone"
            )
        ),
    ] = "a4"
    separator: Annotated[
        Literal["none", "solid", "dashed", "dotted"],
        Field(description="Style of the lines along which the slip is separated"),
    ] = "solid"
    scissors: Annotated[
        bool, Field(description="Draw the scissors symbol on the separation lines")
    ] = True
    separator_text: Annotated[
        bool,
        Field(description="Print 'Separate before paying in' instead of the scissors"),
    ] = False
    force_country_prefix: Annotated[
        bool, Field(description="Print the country code in front of Swiss postal codes too")
    ] = False
    dpi: Annotated[int, Field(description="Resolution of PNG output", ge=72, le=1200)] = 300

    def to_options(self) -> PrintOptions:
        return PrintOptions(
            language=self.language,
            font_family=self.font,
            page=self.page,
            separator=self.separator,
            scissors=self.scissors,
            separator_text=self.separator_text,
            force_country_prefix=self.force_country_prefix,
        )


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _findings(bill: QRBill) -> list[dict[str, str]]:
    return [
        {
            "level": message.level.value,
            "field": message.field,
            "code": message.code,
            "message": message.message,
            "guideline": message.reference,
        }
        for message in validate(bill)
    ]


def _resolve_output(path: str) -> pathlib.Path:
    """Resolve an output path, honouring the configured output directory."""
    base = os.environ.get("SWISS_QR_BILL_OUTPUT_DIR")
    if not base:
        return pathlib.Path(path).expanduser().resolve()
    root = pathlib.Path(base).expanduser().resolve()
    candidate = (root / path).resolve() if not os.path.isabs(path) else pathlib.Path(path).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError(
            f"{path!r} lies outside the configured output directory {root}"
        )
    return candidate


def _summary(bill: QRBill) -> dict[str, object]:
    """What the slip will show, so the agent can check it without reading it."""
    return {
        "account": format_iban(bill.account),
        "account_is_qr_iban": is_qr_iban(bill.account),
        "creditor": address_lines(bill.creditor),
        "debtor": address_lines(bill.debtor) or None,
        "currency": bill.currency,
        "amount": format_display_amount(bill.amount) or None,
        "reference_type": bill.effective_reference_type.value,
        "reference": format_display_reference(bill) or None,
        "message": bill.unstructured_message or None,
        "billing_information": bill.billing_information or None,
        "alternative_procedures": bill.alternative_procedures or None,
    }


def _symbol_facts(payload: str) -> dict[str, object]:
    symbol = make_symbol(payload)
    modules = len(matrix_of(symbol))
    return {
        "version": symbol.version,
        "modules": modules,
        "module_size_mm": round(46.0 / modules, 4),
        "payload_bytes": len(payload.encode("utf-8")),
    }


# ---------------------------------------------------------------------------
# tools
# ---------------------------------------------------------------------------
@server.tool()
def create_bill(
    bill: BillInput,
    output: Annotated[
        str,
        Field(
            description=(
                "Where to write the slip. The extension chooses the format: "
                "'.pdf' for printing and e-mail, '.svg' for embedding in a "
                "document, '.png' for a preview."
            )
        ),
    ] = "qr-bill.pdf",
    printing: PrintInput = PrintInput(),
    allow_invalid: Annotated[
        bool,
        Field(
            description=(
                "Render even when the content violates the standard. A bill "
                "produced this way may be rejected by the bank; only use it "
                "for drafts."
            )
        ),
    ] = False,
) -> dict[str, object]:
    """Write a print-ready Swiss QR-bill and return where it landed.

    The content is checked against the Swiss Implementation Guidelines
    first.  If anything is wrong the file is not written and the offending
    rules are returned instead, each quoting the chapter it comes from, so
    that the data can be corrected rather than guessed at.
    """
    qr_bill = bill.to_bill()
    findings = _findings(qr_bill)
    errors = [item for item in findings if item["level"] == "error"]
    if errors and not allow_invalid:
        return {
            "written": False,
            "reason": "the content violates the Swiss Implementation Guidelines",
            "findings": findings,
        }

    destination = _resolve_output(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    render(
        layout_bill(qr_bill, printing.to_options()),
        str(destination),
        printing.font,
        dpi=printing.dpi,
    )
    payload = encode(qr_bill)
    return {
        "written": True,
        "path": str(destination),
        "shows": _summary(qr_bill),
        "symbol": _symbol_facts(payload),
        "payload": payload,
        "findings": findings,
    }


@server.tool()
def check_bill(bill: BillInput) -> dict[str, object]:
    """Check bill content against the standard without writing anything.

    Returns what the slip would show and every rule the content breaks.
    Errors make the bill invalid; warnings mean it is legal but something
    will not survive the printout unchanged.
    """
    qr_bill = bill.to_bill()
    findings = _findings(qr_bill)
    result: dict[str, object] = {
        "valid": not any(item["level"] == "error" for item in findings),
        "shows": _summary(qr_bill),
        "findings": findings,
    }
    if result["valid"]:
        payload = encode(qr_bill)
        result["symbol"] = _symbol_facts(payload)
        result["payload"] = payload
    return result


@server.tool()
def make_reference(
    kind: Annotated[
        Literal["qr", "creditor"],
        Field(
            description=(
                "'qr' builds the 27 digit QR reference a QR-IBAN requires; "
                "'creditor' builds an ISO 11649 Creditor Reference for an "
                "ordinary IBAN."
            )
        ),
    ],
    value: Annotated[
        str,
        Field(
            description=(
                "The identifier to turn into a reference, typically an "
                "invoice or customer number. Digits only for 'qr'; up to 21 "
                "letters and digits for 'creditor'."
            )
        ),
    ],
) -> dict[str, str]:
    """Turn an invoice number into a payment reference with correct check digits.

    A reference lets the payee match an incoming payment to its invoice
    automatically, so use one whenever the invoice has a number.
    """
    if kind == "qr":
        reference = make_qr_reference(value)
        return {
            "reference": reference,
            "printed": format_qr_reference(reference),
            "reference_type": "QRR",
            "note": "requires a QR-IBAN and CHF",
        }
    reference = make_creditor_reference(value)
    return {
        "reference": reference,
        "printed": format_creditor_reference(reference),
        "reference_type": "SCOR",
        "note": "requires an ordinary IBAN, not a QR-IBAN",
    }


@server.tool()
def decode_bill(
    payload: Annotated[
        str,
        Field(description="The text content of a Swiss QR Code, starting with 'SPC'"),
    ],
) -> dict[str, object]:
    """Read the content of a Swiss QR Code that was scanned somewhere else.

    Use it to understand a bill that arrived, or to confirm what a code
    really contains before acting on it.
    """
    qr_bill = decode_payload(payload)
    return {
        "shows": _summary(qr_bill),
        "raw": {
            "account": qr_bill.account,
            "reference": qr_bill.reference,
            "amount": str(qr_bill.amount) if qr_bill.amount is not None else None,
            "currency": qr_bill.currency,
        },
        "findings": _findings(qr_bill),
    }


@server.tool()
def read_bill(
    path: Annotated[
        str, Field(description="A rendered QR-bill, as PDF or PNG")
    ],
    dpi: Annotated[int, Field(description="Resolution used to read a PDF", ge=150, le=1200)] = 300,
) -> dict[str, object]:
    """Read a rendered QR-bill back and report what a scanner would see.

    This closes the loop after create_bill: it decodes the printed symbol
    with the same reader that mobile banking applications use, and reports
    the size and position of the code on the sheet.  If the payment data
    that comes back is not what was intended, the file must not be sent.
    """
    try:
        import fitz
        import zxingcpp
        from PIL import Image
    except ImportError as error:  # pragma: no cover - depends on the install
        raise ImportError(
            "reading a bill back needs PyMuPDF, Pillow and zxing-cpp; "
            "install them with 'pip install swiss-qr-payment[mcp]'"
        ) from error

    source = _resolve_output(path)
    if not source.exists():
        raise FileNotFoundError(f"no such file: {source}")

    geometry: dict[str, object] | None = None
    if source.suffix.lower() == ".pdf":
        page = fitz.open(source)[0]
        pixmap = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
        image = Image.frombytes("L", (pixmap.width, pixmap.height), pixmap.samples)
        millimetre = 72.0 / 25.4
        geometry = {
            "page_width_mm": round(page.rect.width / millimetre, 2),
            "page_height_mm": round(page.rect.height / millimetre, 2),
            "fonts": sorted({font[3] for font in page.get_fonts()}),
        }
    else:
        image = Image.open(source).convert("L")

    results = zxingcpp.read_barcodes(image)
    payloads = [result.text for result in results]
    decoded = None
    findings: list[dict[str, str]] = []
    if len(payloads) == 1:
        try:
            qr_bill = decode_payload(payloads[0])
            decoded = _summary(qr_bill)
            findings = _findings(qr_bill)
        except ValueError as error:
            decoded = {"error": str(error)}

    return {
        "path": str(source),
        "symbols_found": len(results),
        "scannable": len(results) == 1,
        "payload": payloads[0] if len(payloads) == 1 else None,
        "shows": decoded,
        "findings": findings,
        "geometry": geometry,
    }


def main() -> None:
    """Run the server over stdio."""
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
