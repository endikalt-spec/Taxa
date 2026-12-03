from taxa.parse.wikitext import LawDoc, Node
from taxa.structure.invariants import check


def _law(nodes):
    return LawDoc(title_he="חוק", registry_id="1", preamble=[], nodes=nodes)


def _section(number="1", text="טקסט", anchor=None):
    return Node(level="section", number_he=number, anchor=anchor, text_he=text)


def test_valid_law_has_no_violations():
    assert check(_law([_section()])) == []


def test_missing_title_reported():
    law = _law([_section()])
    law.title_he = ""
    assert any(v.rule == "title_missing" for v in check(law))


def test_law_without_sections_reported():
    assert any(v.rule == "no_sections" for v in check(_law([])))


def test_section_without_number_or_anchor_reported():
    assert any(v.rule == "section_unaddressable" for v in check(_law([_section(number=None)])))


def test_section_with_anchor_only_is_valid():
    assert check(_law([_section(number=None, anchor="סעיף 2.1")])) == []


def test_empty_section_text_reported():
    assert any(v.rule == "section_empty" for v in check(_law([_section(text="")])))


def test_duplicate_numbers_reported():
    assert any(v.rule == "duplicate_number" for v in check(_law([_section(), _section()])))
