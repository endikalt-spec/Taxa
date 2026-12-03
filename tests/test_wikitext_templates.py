from taxa.parse.wikitext import iter_templates


def test_parses_positional_args():
    (tpl,) = list(iter_templates("{{ח:סעיף|1|הגדרות}}"))
    assert tpl.name == "ח:סעיף"
    assert tpl.args == ["1", "הגדרות"]


def test_parses_named_args():
    (tpl,) = list(iter_templates("{{ח:ת|סוג=הגדרה}}"))
    assert tpl.args == []
    assert tpl.named == {"סוג": "הגדרה"}


def test_keeps_empty_positional_args():
    (tpl,) = list(iter_templates("{{ח:סעיף*|||תיקון: תשכ״ח־2|עוגן=סעיף 2.3}}"))
    assert tpl.args == ["", "", "תיקון: תשכ״ח־2"]
    assert tpl.named == {"עוגן": "סעיף 2.3"}


def test_nested_template_is_not_split():
    text = "{{ח:הערה|פורסם {{ח:חיצוני|צו מס הכנסה|הצו}}.}}"
    outer = next(iter_templates(text))
    assert outer.name == "ח:הערה"
    assert outer.args == ["פורסם {{ח:חיצוני|צו מס הכנסה|הצו}}."]


def test_reports_offsets_in_source():
    text = "שלום {{ח:ת}} עולם"
    (tpl,) = list(iter_templates(text))
    assert text[tpl.start : tpl.end] == "{{ח:ת}}"


def test_unclosed_template_is_skipped():
    assert list(iter_templates("{{ח:ת")) == []
