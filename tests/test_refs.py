from taxa.parse.refs import extract_refs


def test_extracts_internal_ref():
    (ref,) = extract_refs("{{ח:פנימי|סעיף 64ב|סעיף 64ב}}")
    assert ref.kind == "internal"
    assert ref.target_raw == "סעיף 64ב"
    assert ref.surface_text == "סעיף 64ב"


def test_extracts_external_ref():
    (ref,) = extract_refs("{{ח:חיצוני|חוק ניירות ערך|בחוק ניירות ערך}}")
    assert ref.kind == "external"
    assert ref.target_raw == "חוק ניירות ערך"


def test_target_is_normalized():
    (ref,) = extract_refs("{{ח:פנימי|סעיף כ״א|שם}}")
    assert ref.target_raw == 'סעיף כ"א'


def test_nested_refs_inside_note_are_found():
    text = "{{ח:הערה|פורסם {{ח:חיצוני|צו מס הכנסה|הצו}}.}}"
    assert [r.kind for r in extract_refs(text)] == ["external"]


def test_other_templates_ignored():
    assert extract_refs("{{ח:ת|סוג=הגדרה}}") == []
