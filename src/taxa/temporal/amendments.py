from dataclasses import dataclass
from datetime import date

from taxa.hebrew import hebrew_year_to_gregorian, normalize
from taxa.parse.wikitext import Template


@dataclass(frozen=True)
class AmendmentRef:
    label: str
    gazette: str
    hebrew_year: str
    gregorian_year: int
    title_he: str
    url: str | None


def _split_citation(raw: str) -> tuple[str, str]:
    """`ס"ח תשע"ו, 47` → (`ס"ח`, `תשע"ו`)."""
    head = normalize(raw).split(",")[0]
    parts = head.split()
    if len(parts) >= 2:
        return parts[0], parts[1]
    return "", head


def build_registry(preamble: list[Template]) -> dict[str, AmendmentRef]:
    """Строит реестр תיקונים из шаблонов `ח:תיבה` преамбулы."""
    registry: dict[str, AmendmentRef] = {}
    for tpl in preamble:
        if not tpl.args:
            continue
        gazette, hebrew_year = _split_citation(tpl.args[0])
        if not hebrew_year:
            continue
        try:
            gregorian = hebrew_year_to_gregorian(hebrew_year)
        except ValueError:
            continue
        title = normalize(tpl.args[1]) if len(tpl.args) > 1 else ""
        url = tpl.args[2].strip() if len(tpl.args) > 2 and tpl.args[2].strip() else None
        registry[hebrew_year] = AmendmentRef(
            label=hebrew_year,
            gazette=gazette,
            hebrew_year=hebrew_year,
            gregorian_year=gregorian,
            title_he=title,
            url=url,
        )
    return registry


def valid_from(
    amendments: list[str],
    registry: dict[str, AmendmentRef],
    fallback: date,
) -> tuple[date, str | None]:
    """Дата последней редакции статьи и метка внёсшего её תיקון.

    Викитекст не хранит точный день вступления в силу, поэтому берётся 1 января
    григорианского года. Точные даты приходят из PDF Кнессета на вехе M4.
    """
    best: tuple[int, str] | None = None
    for raw in amendments:
        label = normalize(raw)
        entry = registry.get(label.split("-")[0])
        try:
            year = entry.gregorian_year if entry else hebrew_year_to_gregorian(label)
        except ValueError:
            continue
        if best is None or year > best[0]:
            best = (year, label)
    if best is None:
        return fallback, None
    return date(best[0], 1, 1), best[1]
