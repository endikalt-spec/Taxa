from datetime import date

from taxa.parse.wikitext import iter_templates
from taxa.temporal.amendments import build_registry, valid_from

PREAMBLE = (
    "{{ח:תיבה|דמ״י תשכ״א, 120|פקודת מס הכנסה|https://fs.knesset.gov.il/a.pdf}}; "
    "{{ח:תיבה|ס״ח תשע״ו, 47|תיקון מס׳ 234|https://fs.knesset.gov.il/b.pdf}}"
)
FALLBACK = date(1961, 1, 1)


def _registry():
    return build_registry([t for t in iter_templates(PREAMBLE) if t.name == "ח:תיבה"])


def test_registry_keyed_by_hebrew_year():
    registry = _registry()
    assert set(registry) == {'תשכ"א', 'תשע"ו'}


def test_registry_entry_fields():
    entry = _registry()['תשע"ו']
    assert entry.gazette == 'ס"ח'
    assert entry.gregorian_year == 2016
    assert entry.title_he == "תיקון מס' 234"
    assert entry.url == "https://fs.knesset.gov.il/b.pdf"


def test_valid_from_uses_latest_amendment():
    when, label = valid_from(['תשל"ג', 'תשע"ו'], _registry(), FALLBACK)
    assert when == date(2016, 1, 1)
    assert label == 'תשע"ו'


def test_unknown_amendment_still_dated_by_year():
    when, label = valid_from(['תשפ"ג'], _registry(), FALLBACK)
    assert when == date(2023, 1, 1)
    assert label == 'תשפ"ג'


def test_no_amendments_falls_back_to_enactment():
    when, label = valid_from([], _registry(), FALLBACK)
    assert when == FALLBACK
    assert label is None
