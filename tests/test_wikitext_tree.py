from pathlib import Path

import pytest

from taxa.parse.wikitext import parse_law

FIXTURE = Path(__file__).parent / "fixtures" / "pmh_sample.wiki"


@pytest.fixture
def law():
    return parse_law(FIXTURE.read_text(encoding="utf-8"))


def test_reads_title_and_registry_id(law):
    assert law.title_he == "פקודת מס הכנסה [נוסח חדש]"
    assert law.registry_id == "2000944"


def test_top_level_nodes_are_parts(law):
    assert [n.level for n in law.nodes] == ["part", "part"]
    assert law.nodes[0].title_he == "חלק א': פרשנות"


def test_section_carries_number_and_amendments(law):
    section = law.nodes[0].children[0]
    assert section.level == "section"
    assert section.number_he == "1"
    assert section.title_he == "הגדרות"
    assert section.amendments == ['תשל"ג', 'תשע"ו']


def test_section_text_is_normalized_and_joined(law):
    section = law.nodes[0].children[0]
    assert "בפקודה זו" in section.text_he
    assert '"אדם"' in section.text_he
    assert "חבר בני-אדם" in section.text_he


def test_chapter_nests_under_part(law):
    chapter = law.nodes[1].children[0]
    assert chapter.level == "chapter"
    assert chapter.title_he == "פרק ראשון: המקור"
    assert chapter.children[0].number_he == "2"


def test_subsection_depth_follows_tav_count(law):
    section = law.nodes[1].children[0].children[0]
    sub = section.children[0]
    assert sub.level == "subsection"
    assert sub.number_he == "(1)"
    assert sub.children[0].number_he == "(א)"


def test_link_surface_text_stays_in_paragraph(law):
    section = law.nodes[0].children[0]
    assert "סעיף 64ב" in section.text_he


def test_section_text_includes_subsections(law):
    from taxa.parse.wikitext import section_text

    section = law.nodes[1].children[0].children[0]
    full = section_text(section)
    assert "מס הכנסה יהא משתלם" in full
    assert "(1)" in full
    assert "עסק ומשלח-יד" in full
    assert "הכנסה מעסק" in full


def test_raw_he_covers_subsections(law):
    section = law.nodes[1].children[0].children[0]
    assert "{{ח:חיצוני|חוק ניירות ערך" in section.raw_he
    assert "{{ח:סעיף|1|" not in section.raw_he


def test_named_anchor_and_repealed_notes_in_live_template_variants():
    from taxa.parse.wikitext import parse_law, section_text
    from taxa.structure.invariants import check

    law = parse_law(
        "{{ח:כותרת|חוק לדוגמה}}\n"
        "{{ח:סעיף|3|הכנסות}}\n"
        "{{ח:סעיף*||מקור|עוגן=סעיף 3.א}}\n"
        "{{ח:ת}} הכנסה אחרת.\n"
        "{{ח:סעיף*}}\n"
        "{{ח:ת}} {{ח:הערה|טבלה להמחשה בלבד.}}\n"
        "{{ח:סעיף|127}}\n"
        "{{ח:ת}} {{ח:הערה|(בוטל; מידע היסטורי.)}}\n"
        "{{ח:סעיף*|3|תוספת|עוגן=תוספת א פרט 3}}\n"
        "{{ח:ת}} פירוט התוספת."
    )
    header, sub, repealed, schedule = law.nodes
    assert header.heading_only
    assert sub.anchor == "סעיף 3.א"
    assert section_text(sub) == "הכנסה אחרת."
    assert section_text(repealed) == "(בוטל)."
    assert schedule.number_he == header.number_he
    assert check(law) == []
