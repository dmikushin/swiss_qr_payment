"""Output formats and the command line interface."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ElementTree

import pytest

from specimens import SPECIMENS
from swiss_qr_payment import PrintOptions, generate, layout_bill
from swiss_qr_payment.cli import main
from swiss_qr_payment.fonts import resolve_font
from swiss_qr_payment.layout import PP_LEFT_COLUMN_LEFT, PP_QR_TOP, QR_SIZE
from swiss_qr_payment.render import render_pdf, render_svg
from swiss_qr_payment.validation import ValidationError

BILL = SPECIMENS[1].bill
FONT = resolve_font("Liberation Sans")


# ---------------------------------------------------------------------------
# formats
# ---------------------------------------------------------------------------
def test_pdf_is_produced_and_embeds_the_typeface(tmp_path):
    fitz = pytest.importorskip("fitz")
    path = tmp_path / "bill.pdf"
    generate(BILL, str(path))
    document = fitz.open(path)
    assert document.page_count == 1
    fonts = document[0].get_fonts()
    assert fonts, "no font resources in the page"
    # Only the permitted typeface may appear, and it must be embedded so that
    # the printout does not depend on the fonts installed on the reader.
    assert all(entry[1] == "ttf" and "LiberationSans" in entry[3] for entry in fonts), fonts


def test_svg_is_well_formed_and_measured_in_millimetres(tmp_path):
    path = tmp_path / "bill.svg"
    generate(BILL, str(path), PrintOptions(page="slip"))
    root = ElementTree.fromstring(path.read_text("utf-8"))
    assert root.get("width") == "210.0mm"
    assert root.get("height") == "105.0mm"
    assert root.get("viewBox") == "0 0 210.0 105.0"
    texts = [element.text for element in root.iter("{http://www.w3.org/2000/svg}text")]
    assert "Receipt" in texts
    assert "Payment part" in texts


def test_png_is_rasterised_at_the_requested_resolution(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    path = tmp_path / "bill.png"
    generate(BILL, str(path), PrintOptions(page="slip"), dpi=150)
    image = Image.open(path)
    assert image.size[0] == pytest.approx(210 * 150 / 25.4, abs=1)
    assert image.size[1] == pytest.approx(105 * 150 / 25.4, abs=1)


def test_an_unknown_extension_is_refused(tmp_path):
    with pytest.raises(ValueError):
        generate(BILL, str(tmp_path / "bill.eps"))


def test_all_backends_draw_the_same_number_of_elements():
    drawing = layout_bill(BILL, PrintOptions(page="slip"))
    svg = render_svg(drawing, FONT)
    assert svg.count("<rect") == len([i for i in drawing.items if type(i).__name__ == "Rect"]) + 1
    assert svg.count("<text") == len([i for i in drawing.items if type(i).__name__ == "Text"])
    assert render_pdf(drawing, FONT).startswith(b"%PDF")


def test_an_invalid_bill_is_refused_before_rendering(tmp_path):
    broken = BILL.replace(currency="USD")
    with pytest.raises(ValidationError):
        generate(broken, str(tmp_path / "bill.pdf"))
    generate(broken, str(tmp_path / "bill.pdf"), check=False)


# ---------------------------------------------------------------------------
# command line
# ---------------------------------------------------------------------------
def test_the_command_line_renders_a_complete_bill(tmp_path, capsys):
    path = tmp_path / "bill.pdf"
    code = main(
        [
            "--account", "CH4431999123000889012",
            "--creditor-name", "Max Muster & Söhne",
            "--creditor-street", "Musterstrasse",
            "--creditor-building-number", "123",
            "--creditor-postal-code", "8000",
            "--creditor-town", "Seldwyla",
            "--creditor-country", "CH",
            "--amount", "1949.75",
            "--reference", "210000000003139471430009017",
            "--language", "de",
            "--output", str(path),
        ]
    )
    assert code == 0
    assert path.exists()
    assert capsys.readouterr().out.strip() == str(path)


def test_the_command_line_reads_json(tmp_path):
    document = {
        "account": "CH5800791123000889012",
        "creditor": {
            "name": "Muster AG",
            "street": "Musterstrasse",
            "building_number": "1",
            "postal_code": "8000",
            "town": "Seldwyla",
            "country": "CH",
        },
        "amount": "42.00",
        "reference": "RF18539007547034",
        "message": "Invoice 2026-07",
    }
    source = tmp_path / "bill.json"
    source.write_text(json.dumps(document), encoding="utf-8")
    path = tmp_path / "bill.svg"
    assert main(["--from-json", str(source), "--output", str(path)]) == 0
    assert "RF18 5390 0754 7034" in path.read_text("utf-8")


def test_command_line_options_override_the_json(tmp_path):
    source = tmp_path / "bill.json"
    source.write_text(
        json.dumps({"account": "CH5800791123000889012", "amount": "1.00",
                    "creditor": {"name": "A", "street": "B", "building_number": "1",
                                 "postal_code": "8000", "town": "T", "country": "CH"}}),
        encoding="utf-8",
    )
    path = tmp_path / "bill.svg"
    assert main(["--from-json", str(source), "--amount", "99.90", "--output", str(path)]) == 0
    assert "99.90" in path.read_text("utf-8")


def test_the_payload_can_be_printed(capsys):
    assert main(
        [
            "--account", "CH5204835012345671000",
            "--creditor-name", "Muster Stiftung",
            "--creditor-street", "P.O. box",
            "--creditor-postal-code", "3001",
            "--creditor-town", "Bern",
            "--creditor-country", "CH",
            "--print-payload",
        ]
    ) == 0
    assert capsys.readouterr().out.startswith("SPC\r\n0200\r\n1\r\nCH5204835012345671000")


def test_validation_failures_are_reported(capsys):
    assert main(["--account", "CH5800791123000889012", "--check-only"]) == 1
    assert "creditor" in capsys.readouterr().err


def test_a_valid_bill_passes_the_check(capsys):
    assert main(
        [
            "--account", "CH5204835012345671000",
            "--creditor-name", "Muster Stiftung",
            "--creditor-street", "P.O. box",
            "--creditor-postal-code", "3001",
            "--creditor-town", "Bern",
            "--creditor-country", "CH",
            "--check-only",
        ]
    ) == 0
    assert "complies" in capsys.readouterr().out


def test_the_reference_helpers(capsys):
    assert main(["--make-creditor-reference", "539007547034"]) == 0
    assert capsys.readouterr().out.strip() == "RF18539007547034"
    assert main(["--make-qr-reference", "313947143000901"]) == 0
    reference = capsys.readouterr().out.strip()
    assert len(reference) == 27 and reference.endswith("8")


def test_nothing_to_do_is_an_error():
    with pytest.raises(SystemExit):
        main(
            [
                "--account", "CH5204835012345671000",
                "--creditor-name", "Muster Stiftung",
                "--creditor-street", "P.O. box",
                "--creditor-postal-code", "3001",
                "--creditor-town", "Bern",
                "--creditor-country", "CH",
            ]
        )


# ---------------------------------------------------------------------------
# cross-backend agreement
# ---------------------------------------------------------------------------
def _rsvg(svg_path, png_path, dpi):
    import shutil
    import subprocess

    if shutil.which("rsvg-convert") is None:
        pytest.skip("rsvg-convert is not installed")
    subprocess.run(
        ["rsvg-convert", "-d", str(dpi), "-p", str(dpi), "-f", "png",
         "-o", str(png_path), str(svg_path)],
        check=True,
    )


def test_the_svg_carries_a_readable_symbol(tmp_path):
    """An independent renderer must produce a scannable slip from the SVG."""
    Image = pytest.importorskip("PIL.Image")
    zxingcpp = pytest.importorskip("zxingcpp")
    svg = tmp_path / "bill.svg"
    png = tmp_path / "bill.png"
    generate(BILL, str(svg), PrintOptions(page="slip"))
    _rsvg(svg, png, 300)
    results = zxingcpp.read_barcodes(Image.open(png).convert("L"))
    assert [result.text for result in results] == [BILL.payload()]


def test_svg_and_pdf_draw_the_symbol_identically(tmp_path):
    """The two backends consume one display list, so the vector geometry must
    come out pixel identical.  Text is left out of the comparison: glyph
    rasterisation legitimately differs between an embedded font and a system
    one, and a fuzzy whole page threshold would not distinguish that from a
    real regression."""
    Image = pytest.importorskip("PIL.Image")
    pytest.importorskip("fitz")
    dpi = 300
    svg, from_svg = tmp_path / "bill.svg", tmp_path / "from_svg.png"
    from_pdf = tmp_path / "from_pdf.png"
    generate(BILL, str(svg), PrintOptions(page="slip"))
    generate(BILL, str(from_pdf), PrintOptions(page="slip"), dpi=dpi)
    _rsvg(svg, from_svg, dpi)

    scale = dpi / 25.4
    box = (
        round(PP_LEFT_COLUMN_LEFT * scale),
        round(PP_QR_TOP * scale),
        round((PP_LEFT_COLUMN_LEFT + QR_SIZE) * scale),
        round((PP_QR_TOP + QR_SIZE) * scale),
    )
    left = Image.open(from_svg).convert("L").crop(box)
    right = Image.open(from_pdf).convert("L").crop(box)
    assert left.size == right.size
    differing = sum(
        1 for a, b in zip(left.tobytes(), right.tobytes()) if abs(a - b) > 96
    )
    assert differing == 0, f"{differing} pixels of the symbol differ"


def test_the_command_line_reports_a_bad_amount_instead_of_crashing(capsys, tmp_path):
    code = main(
        [
            "--account", "CH5204835012345671000",
            "--creditor-name", "Muster Stiftung",
            "--creditor-postal-code", "3001",
            "--creditor-town", "Bern",
            "--creditor-country", "CH",
            "--amount", "not a number",
            "--output", str(tmp_path / "bill.pdf"),
        ]
    )
    assert code == 2
    assert "invalid amount" in capsys.readouterr().err


def test_the_command_line_accepts_swiss_amount_notation(tmp_path):
    path = tmp_path / "bill.svg"
    assert main(
        [
            "--account", "CH5204835012345671000",
            "--creditor-name", "Muster Stiftung",
            "--creditor-postal-code", "3001",
            "--creditor-town", "Bern",
            "--creditor-country", "CH",
            "--amount", "1'949.75",
            "--output", str(path),
        ]
    ) == 0
    assert "1 949.75" in path.read_text("utf-8")
