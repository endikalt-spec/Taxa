from dataclasses import dataclass

from taxa.hebrew import normalize
from taxa.parse.wikitext import iter_templates

_KINDS = {"ח:פנימי": "internal", "ח:חיצוני": "external"}


@dataclass(frozen=True)
class Ref:
    kind: str
    target_raw: str
    surface_text: str


def extract_refs(wikitext: str) -> list[Ref]:
    """Собирает ссылки из шаблонов, включая вложенные в примечания."""
    refs: list[Ref] = []
    for tpl in iter_templates(wikitext):
        kind = _KINDS.get(tpl.name)
        if kind and tpl.args:
            target = normalize(tpl.args[0])
            surface = normalize(tpl.args[1]) if len(tpl.args) > 1 else target
            refs.append(Ref(kind=kind, target_raw=target, surface_text=surface))
            continue
        for arg in tpl.args:
            if "{{" in arg:
                refs.extend(extract_refs(arg))
    return refs
