from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass

from taxa.parse.wikitext import LawDoc, Node, section_text


@dataclass(frozen=True)
class Violation:
    rule: str
    detail: str


def walk(nodes: list[Node]) -> Iterator[Node]:
    for node in nodes:
        yield node
        yield from walk(node.children)


def check(law: LawDoc) -> list[Violation]:
    """Возвращает нарушения структурных инвариантов. Пустой список — корпус пригоден."""
    violations: list[Violation] = []
    if not law.title_he:
        violations.append(Violation("title_missing", "у закона нет названия"))

    sections = [n for n in walk(law.nodes) if n.level == "section"]
    if not sections:
        violations.append(Violation("no_sections", "в законе не найдено ни одной статьи"))

    for section in sections:
        address = section.number_he or section.anchor
        if not address:
            violations.append(
                Violation("section_unaddressable", f"статья без номера и якоря: {section.title_he}")
            )
        if not section.heading_only and not section_text(section).strip():
            violations.append(Violation("section_empty", f"пустой текст статьи: {address}"))

    numbers = Counter((s.anchor or s.number_he) for s in sections if s.anchor or s.number_he)
    for number, count in numbers.items():
        if count > 1:
            violations.append(
                Violation("duplicate_number", f"номер {number} встречается {count} раз")
            )

    return violations
