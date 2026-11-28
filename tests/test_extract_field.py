"""Regressions from the field test with virtual importers (eval/): layouts that were not read before."""
from pathlib import Path

from cbam.extract import extract_lines, parse_number

FX = Path(__file__).parent / "fixtures"


def _by_cn(lines):
    return {l["cn"]: l for l in lines}


def test_table_without_lines_header_on_two_lines_and_wrapped_descriptions():
    lines = _by_cn(extract_lines(FX / "field_plain_en_wrapped_header.pdf"))
    assert lines["7219 33 10"]["net_mass_kg"] == 10032.4
    assert lines["7615 10 80"]["net_mass_kg"] == 3852.9
    assert lines["7219 33 10"]["origin"] == "TH"
    assert "stainless" in lines["7219 33 10"]["description"]  # wrapped text joined, not lost
    assert len(lines) == 2


def test_text_position_wrapped_over_two_lines():
    (line,) = extract_lines(FX / "field_text_en_wrapped.pdf")
    assert (line["cn"], line["net_mass_kg"], line["origin"]) == ("7308 90 98", 12118.3, "BA")


def test_german_tonnes_with_three_decimals_are_not_thousands():
    lines = _by_cn(extract_lines(FX / "field_tonnes_de_comma.pdf"))  # "33,500 t" on a German invoice
    assert lines["7208 51 20"]["net_mass_kg"] == 33500
    assert lines["7318 15 88"]["net_mass_kg"] == 21250


def test_erp_export_with_german_headers_and_semicolons():
    lines = _by_cn(extract_lines(FX / "field_erp_export_de.csv"))
    assert lines["7326 90 98"]["net_mass_kg"] == 17000
    assert lines["7604 29 90"]["origin"] == "CN"
    assert lines["7604 29 90"]["invoice"] == "CN-2026-0029"
    assert lines["7604 29 90"]["date"].startswith("2026-")


def test_parse_number_decimal_comma_hint():
    assert parse_number("33,500") == 33500
    assert parse_number("33,500", decimal_comma=True) == 33.5
    assert parse_number("1.234,5", decimal_comma=False) == 1234.5


def test_cn_code_split_over_text_columns():
    got = [(l["cn"], l["origin"]) for l in extract_lines(FX / "field_lbs_cn_split_columns.pdf")]
    assert got == [("2523 29 00", "TR"), ("7602 00 90", "TR"), ("8544 49 93", "TR")]


def test_german_table_without_lines_and_two_line_header():
    (line,) = extract_lines(FX / "field_plain_de_two_line_header.pdf")
    assert (line["cn"], line["net_mass_kg"], line["origin"]) == ("2523 29 00", 29467.0, "VN")


def test_header_found_when_description_is_split_goods_description():
    (line,) = extract_lines(FX / "field_long_en_goods_description.pdf")
    assert (line["cn"], line["net_mass_kg"], line["origin"]) == ("7210 49 00", 6078.9, "CA")


def test_page_footer_is_not_merged_into_the_last_position():
    last = extract_lines(FX / "field_footer_not_merged.pdf")[-1]
    assert (last["cn"], last["net_mass_kg"]) == ("7616 99 10", 1125.5)
    assert "Hackathon" not in last["description"]
