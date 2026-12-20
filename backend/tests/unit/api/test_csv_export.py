import pytest

from api.v1.csv_export import FORMULA_PREFIXES, csv_safe


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@", "\t", "\r"])
def test_every_formula_prefix_is_neutralized(prefix):
    value = f"{prefix}HYPERLINK(\"http://evil\",\"x\")"
    assert csv_safe(value) == "'" + value


def test_prefixes_cover_the_owasp_list():
    assert set(FORMULA_PREFIXES) == {"=", "+", "-", "@", "\t", "\r"}


@pytest.mark.parametrize(
    "value",
    ["Torta de limon", "", "123", "12,50", "$1.234,56", "#00042", "a=b", "x-y"],
)
def test_plain_text_and_numbers_are_unchanged(value):
    assert csv_safe(value) == value
