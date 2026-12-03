import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from html import unescape

from taxa.hebrew import normalize


@dataclass
class Template:
    name: str
    args: list[str] = field(default_factory=list)
    named: dict[str, str] = field(default_factory=dict)
    start: int = 0
    end: int = 0


def _split_top_level(body: str) -> list[str]:
    """Делит тело шаблона по `|`, не заходя внутрь вложенных шаблонов."""
    parts, depth, current = [], 0, []
    for ch in body:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        if ch == "|" and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    parts.append("".join(current))
    return parts


def iter_templates(text: str) -> Iterator[Template]:
    """Перечисляет шаблоны верхнего уровня в порядке появления."""
    i = 0
    while True:
        start = text.find("{{", i)
        if start == -1:
            return
        depth, pos = 0, start
        end = -1
        while pos < len(text) - 1:
            pair = text[pos : pos + 2]
            if pair == "{{":
                depth += 1
                pos += 2
                continue
            if pair == "}}":
                depth -= 1
                pos += 2
                if depth == 0:
                    end = pos
                    break
                continue
            pos += 1
        if end == -1:
            return
        parts = _split_top_level(text[start + 2 : end - 2])
        template = Template(name=parts[0].strip(), start=start, end=end)
        for part in parts[1:]:
            key, sep, value = part.partition("=")
            if sep and re.fullmatch(r"[\w -]+", key.strip()):
                template.named[key.strip()] = value.strip()
            else:
                template.args.append(part.strip())
        yield template
        i = end


_LEVEL_BY_TEMPLATE = {
    "ח:קטע1": "part",
    "ח:קטע2": "chapter",
    "ח:קטע3": "sign",
    "ח:קטע4": "sign",
}
_SECTION_TEMPLATES = {"ח:סעיף", "ח:סעיף*"}
_TEXT_TEMPLATES = {"ח:ת", "ח:הערה"}
_INLINE_TEMPLATES = {"ח:פנימי", "ח:חיצוני"}
_AMENDMENT_PREFIX = "תיקון:"


@dataclass
class Node:
    level: str
    number_he: str | None = None
    anchor: str | None = None
    title_he: str | None = None
    amendments: list[str] = field(default_factory=list)
    text_he: str = ""
    raw_he: str = ""
    children: list["Node"] = field(default_factory=list)
    depth: int = 0
    heading_only: bool = False
    starred: bool = False


@dataclass
class LawDoc:
    title_he: str
    registry_id: str | None
    preamble: list[Template] = field(default_factory=list)
    nodes: list[Node] = field(default_factory=list)


def _subsection_depth(name: str) -> int | None:
    body = name.removeprefix("ח:")
    return len(body) if body and set(body) == {"ת"} and len(body) > 1 else None


def _parse_amendments(raw: str) -> list[str]:
    if not raw.startswith(_AMENDMENT_PREFIX):
        return []
    tail = raw[len(_AMENDMENT_PREFIX) :]
    return [normalize(part) for part in tail.split(",") if part.strip()]


def _visible(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<wbr\s*/?>", "", text, flags=re.I)
    text = re.sub(r"</?(?:br|div|span|small|sup|sub|table|tr|td|th)\b[^>]*>", " ", text)
    return normalize(unescape(text))


def _tail_text(text: str, template: Template, next_start: int) -> str:
    return _visible(text[template.end : next_start])


def _append(node: Node, addition: str) -> None:
    if addition:
        node.text_he = normalize(f"{node.text_he} {addition}".strip())


def section_text(node: Node) -> str:
    """Полный текст статьи вместе с подпунктами — единица цитирования по спеке."""
    parts = [node.text_he]
    for child in node.children:
        label = f"{child.number_he} " if child.number_he else ""
        parts.append(f"{label}{section_text(child)}")
    return normalize(" ".join(p for p in parts if p))


def parse_law(wikitext: str) -> LawDoc:
    """Разбирает страницу «ספר החוקים הפתוח» в дерево узлов."""
    templates = list(iter_templates(wikitext))
    title, registry_id = "", None
    preamble: list[Template] = []
    for tpl in templates:
        if tpl.name == "ח:כותרת" and tpl.args:
            title = normalize(tpl.args[0])
        elif tpl.name == "ח:מאגר" and tpl.args:
            registry_id = tpl.args[0].strip()
        elif tpl.name == "ח:תיבה":
            preamble.append(tpl)

    roots: list[Node] = []
    stack: list[Node] = []
    current_text_owner: Node | None = None
    section_marks: list[tuple[Node, int]] = []
    block_starts: list[int] = []

    def attach(node: Node, rank: int) -> None:
        while stack and _rank(stack[-1]) >= rank:
            stack.pop()
        (stack[-1].children if stack else roots).append(node)
        stack.append(node)

    def _rank(node: Node) -> int:
        order = {"part": 1, "chapter": 2, "sign": 3, "section": 4}
        return order.get(node.level, 4 + node.depth)

    for index, tpl in enumerate(templates):
        next_start = templates[index + 1].start if index + 1 < len(templates) else len(wikitext)

        if tpl.name in _LEVEL_BY_TEMPLATE:
            level = _LEVEL_BY_TEMPLATE[tpl.name]
            anchor = tpl.args[0].strip() if tpl.args else None
            heading = _visible(tpl.args[1]) if len(tpl.args) > 1 else None
            node = Node(level=level, anchor=anchor or None, title_he=heading)
            attach(node, _rank(node))
            block_starts.append(tpl.start)
            current_text_owner = None
            continue

        if tpl.name in _SECTION_TEMPLATES:
            block_starts.append(tpl.start)
            if tpl.name == "ח:סעיף*" and not tpl.args and not tpl.named:
                # Unaddressed editorial blocks (tables, glossaries, and links).
                current_text_owner = None
                continue
            number = normalize(tpl.args[0]) if tpl.args else ""
            heading = _visible(tpl.args[1]) if len(tpl.args) > 1 else None
            amendments: list[str] = []
            for arg in tpl.args[2:]:
                amendments.extend(_parse_amendments(normalize(arg)))
            node = Node(
                level="section",
                number_he=number or None,
                anchor=tpl.named.get("עוגן"),
                title_he=heading or None,
                amendments=amendments,
                starred=tpl.name == "ח:סעיף*",
            )
            attach(node, 4)
            section_marks.append((node, tpl.start))
            current_text_owner = node
            node.text_he = _tail_text(wikitext, tpl, next_start)
            continue

        depth = _subsection_depth(tpl.name)
        if depth is not None:
            number = normalize(tpl.args[0]) if tpl.args else None
            node = Node(level="subsection", number_he=number or None, depth=depth)
            attach(node, 4 + depth)
            current_text_owner = node
            node.text_he = _tail_text(wikitext, tpl, next_start)
            continue

        if current_text_owner is None:
            continue

        if tpl.name in _INLINE_TEMPLATES:
            # Ссылка стоит внутри абзаца: сохраняем её видимый текст и продолжение абзаца.
            surface = (
                normalize(tpl.args[1])
                if len(tpl.args) > 1
                else (normalize(tpl.args[0]) if tpl.args else "")
            )
            _append(current_text_owner, surface)
            _append(current_text_owner, _tail_text(wikitext, tpl, next_start))
            continue

        if tpl.name == "ח:הערה" and tpl.args:
            status = re.match(r"^\((בוטל|פקע|נמחק)[);]", tpl.args[0].strip())
            if status:
                _append(current_text_owner, f"({status[1]}).")

        if tpl.name in _TEXT_TEMPLATES:
            _append(current_text_owner, _tail_text(wikitext, tpl, next_start))

    for node, start in section_marks:
        later = [s for s in block_starts if s > start]
        node.raw_he = wikitext[start : min(later)] if later else wikitext[start:]

    for (section, _), (following, _) in zip(section_marks, section_marks[1:], strict=False):
        if (
            section.number_he
            and not section_text(section)
            and following.starred
            and (following.anchor or "").startswith(f"סעיף {section.number_he}.")
        ):
            section.heading_only = True

    return LawDoc(title_he=title, registry_id=registry_id, preamble=preamble, nodes=roots)
