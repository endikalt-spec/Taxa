import pytest

from taxa.hebrew import gematria, hebrew_year_to_gregorian


@pytest.mark.parametrize(
    "text,expected",
    [
        ("א", 1),
        ("י", 10),
        ('כ"א', 21),
        ("כא", 21),
        ("תשם", 740),
        ('תשע"ו', 776),
    ],
)
def test_gematria(text, expected):
    assert gematria(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ('תשע"ו', 2016),
        ("תשכ״א", 1961),
        ('תש"ע', 2010),
    ],
)
def test_hebrew_year(text, expected):
    assert hebrew_year_to_gregorian(text) == expected


def test_year_strips_amendment_ordinal():
    assert hebrew_year_to_gregorian("תשע״ו־15") == 2016


def test_gematria_rejects_non_hebrew():
    with pytest.raises(ValueError):
        gematria("abc")
