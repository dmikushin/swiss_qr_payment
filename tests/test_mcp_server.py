"""The MCP server, driven through a real client over stdio.

Calling the tool functions directly would prove nothing about the server: the
schema, the transport and the structured results are what an agent actually
sees, so the tests speak MCP.
"""

from __future__ import annotations

import json
import os
import pathlib
import sys

import pytest

pytest.importorskip("mcp")

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent

CREDITOR = {
    "name": "Müller & Söhne AG",
    "street": "Bahnhofstrasse",
    "building_number": "42",
    "postal_code": "8001",
    "town": "Zürich",
    "country": "CH",
}
DEBTOR = {
    "name": "Sarah Beispiel",
    "street": "Seestrasse",
    "building_number": "7",
    "postal_code": "6300",
    "town": "Zug",
    "country": "CH",
}
QR_IBAN = "CH4431999123000889012"
IBAN = "CH5800791123000889012"


@pytest.fixture
def client(tmp_path):
    """A session against the server, confined to ``tmp_path``."""
    import anyio

    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "swiss_qr_payment.mcp_server"],
        env={
            **os.environ,
            "PYTHONPATH": str(ROOT),
            "SWISS_QR_BILL_OUTPUT_DIR": str(tmp_path),
        },
    )

    def call(name: str, arguments: dict):
        async def run():
            async with stdio_client(parameters) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    return await session.call_tool(name, arguments)

        return anyio.run(run)

    return call


def result_of(response):
    """The structured payload of a tool result."""
    if response.structured_content is not None:
        return response.structured_content
    return json.loads(response.content[0].text)


def test_the_server_advertises_its_tools():
    import anyio

    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "swiss_qr_payment.mcp_server"],
        env={**os.environ, "PYTHONPATH": str(ROOT)},
    )

    async def run():
        async with stdio_client(parameters) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await session.list_tools()

    tools = {tool.name: tool for tool in anyio.run(run).tools}
    assert set(tools) == {
        "create_bill",
        "check_bill",
        "make_reference",
        "decode_bill",
        "read_bill",
    }
    for tool in tools.values():
        assert tool.description, f"{tool.name} has no description for the agent"

    schema = tools["create_bill"].input_schema
    assert "bill" in schema["properties"]
    assert schema["required"] == ["bill"] or "bill" in schema["required"]


def test_creating_a_bill_writes_it_and_reports_what_it_shows(client, tmp_path):
    response = client(
        "create_bill",
        {
            "bill": {
                "account": QR_IBAN,
                "creditor": CREDITOR,
                "debtor": DEBTOR,
                "amount": "1234.55",
                "reference": "210000000003139471430009017",
                "message": "Rechnung 2026-07",
            },
            "output": "invoice.pdf",
            "printing": {"language": "de"},
        },
    )
    result = result_of(response)
    assert result["written"] is True
    assert pathlib.Path(result["path"]).exists()
    assert pathlib.Path(result["path"]).parent == tmp_path
    assert result["shows"]["account"] == "CH44 3199 9123 0008 8901 2"
    assert result["shows"]["amount"] == "1 234.55"
    assert result["shows"]["reference"] == "21 00000 00003 13947 14300 09017"
    assert result["shows"]["account_is_qr_iban"] is True
    assert result["payload"].startswith("SPC\r\n0200\r\n1\r\n")
    assert result["symbol"]["module_size_mm"] >= 0.4
    assert result["findings"] == []


def test_a_bill_that_breaks_the_rules_is_not_written(client, tmp_path):
    response = client(
        "create_bill",
        {
            "bill": {
                "account": QR_IBAN,
                "creditor": CREDITOR,
                "amount": "10.00",
                "reference": "RF18539007547034",
            },
            "output": "wrong.pdf",
        },
    )
    result = result_of(response)
    assert result["written"] is False
    assert not (tmp_path / "wrong.pdf").exists()
    codes = {(f["field"], f["code"]) for f in result["findings"]}
    assert ("reference_type", "combination") in codes
    assert any("IG" in f["guideline"] for f in result["findings"])


def test_a_draft_can_be_rendered_on_purpose(client, tmp_path):
    response = client(
        "create_bill",
        {
            "bill": {"account": IBAN, "creditor": CREDITOR, "amount": "10.00",
                     "currency": "EUR", "reference": "210000000003139471430009017"},
            "output": "draft.svg",
            "allow_invalid": True,
        },
    )
    result = result_of(response)
    assert result["written"] is True
    assert (tmp_path / "draft.svg").exists()
    assert any(f["level"] == "error" for f in result["findings"])


def test_checking_a_bill_writes_nothing(client, tmp_path):
    response = client(
        "check_bill",
        {"bill": {"account": IBAN, "creditor": CREDITOR, "amount": "42.00"}},
    )
    result = result_of(response)
    assert result["valid"] is True
    assert result["shows"]["debtor"] is None
    assert list(tmp_path.iterdir()) == []


def test_checking_reports_the_broken_rule_with_its_chapter(client):
    response = client(
        "check_bill",
        {
            "bill": {
                "account": IBAN,
                "creditor": {**CREDITOR, "country": "XX"},
                "amount": "0.00",
            }
        },
    )
    result = result_of(response)
    assert result["valid"] is False
    fields = {f["field"] for f in result["findings"]}
    assert "creditor.country" in fields
    assert "amount" in fields


def test_references_come_back_with_check_digits(client):
    qr = result_of(client("make_reference", {"kind": "qr", "value": "2026073100017"}))
    assert len(qr["reference"]) == 27
    assert qr["reference_type"] == "QRR"
    assert qr["printed"].count(" ") == 5

    creditor = result_of(
        client("make_reference", {"kind": "creditor", "value": "539007547034"})
    )
    assert creditor["reference"] == "RF18539007547034"
    assert creditor["printed"] == "RF18 5390 0754 7034"


def test_decoding_a_scanned_code(client):
    payload = "\r\n".join(
        ["SPC", "0200", "1", IBAN, "S", "Muster AG", "Musterstrasse", "1",
         "8000", "Seldwyla", "CH"] + [""] * 7
        + ["199.95", "CHF", "S", "Sarah Beispiel", "Seestrasse", "7", "6300",
           "Zug", "CH", "SCOR", "RF18539007547034", "Invoice 42", "EPD"]
    )
    result = result_of(client("decode_bill", {"payload": payload}))
    assert result["shows"]["amount"] == "199.95"
    assert result["shows"]["reference"] == "RF18 5390 0754 7034"
    assert result["raw"]["account"] == IBAN
    assert result["findings"] == []


def test_a_written_bill_can_be_read_back(client, tmp_path):
    created = result_of(
        client(
            "create_bill",
            {
                "bill": {
                    "account": IBAN,
                    "creditor": CREDITOR,
                    "debtor": DEBTOR,
                    "amount": "199.95",
                    "reference": "RF18539007547034",
                },
                "output": "readable.pdf",
            },
        )
    )
    read = result_of(client("read_bill", {"path": "readable.pdf"}))
    assert read["scannable"] is True
    assert read["payload"] == created["payload"]
    assert read["shows"]["amount"] == "199.95"
    assert read["geometry"]["page_width_mm"] == 210.0
    assert read["geometry"]["page_height_mm"] == 297.0
    assert all("LiberationSans" in font for font in read["geometry"]["fonts"])


def test_the_output_directory_confines_the_agent(client, tmp_path):
    response = client(
        "create_bill",
        {
            "bill": {"account": IBAN, "creditor": CREDITOR, "amount": "1.00"},
            "output": "../escaped.pdf",
        },
    )
    assert response.is_error, "writing outside the output directory must fail"
    assert not (tmp_path.parent / "escaped.pdf").exists()
