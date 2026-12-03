import re

_REPLACEMENTS = {
    "״": '"',  # גרשיים
    "׳": "'",  # גרש
    "”": '"',
    "“": '"',
    "’": "'",
    "‘": "'",
    "־": "-",  # מקף
    "–": "-",
    "—": "-",
}

_WHITESPACE = re.compile(r"\s+")

_GEMATRIA = {
    "א": 1, "ב": 2, "ג": 3, "ד": 4, "ה": 5, "ו": 6, "ז": 7, "ח": 8, "ט": 9,
    "י": 10, "כ": 20, "ך": 20, "ל": 30, "מ": 40, "ם": 40, "נ": 50, "ן": 50,
    "ס": 60, "ע": 70, "פ": 80, "ף": 80, "צ": 90, "ץ": 90,
    "ק": 100, "ר": 200, "ש": 300, "ת": 400,
}  # fmt: skip

_HEBREW_EPOCH_OFFSET = 3760


def normalize(text: str) -> str:
    """Приводит ивритскую типографику к машинно-сравнимому виду."""
    for src, dst in _REPLACEMENTS.items():
        text = text.replace(src, dst)
    return _WHITESPACE.sub(" ", text).strip()


def gematria(text: str) -> int:
    """Числовое значение ивритской буквенной записи."""
    letters = [ch for ch in normalize(text) if ch in _GEMATRIA]
    if not letters:
        raise ValueError(f"не ивритская буквенная запись: {text!r}")
    return sum(_GEMATRIA[ch] for ch in letters)


def hebrew_year_to_gregorian(text: str) -> int:
    """Еврейский год буквами → григорианский год.

    Порядковый номер תיקון внутри года (`תשע"ו-15`) отбрасывается.
    """
    year_part = normalize(text).split("-")[0]
    value = gematria(year_part)
    if value < 1000:
        value += 5000
    return value - _HEBREW_EPOCH_OFFSET
