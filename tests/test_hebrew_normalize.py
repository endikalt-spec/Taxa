from taxa.hebrew import normalize


def test_gershayim_becomes_plain_quote():
    assert normalize("מע״מ") == 'מע"מ'


def test_geresh_becomes_apostrophe():
    assert normalize("חלק א׳") == "חלק א'"


def test_typographic_quotes_unified():
    assert normalize("”אדם“") == '"אדם"'


def test_maqaf_becomes_hyphen():
    assert normalize("חבר בני־אדם") == "חבר בני-אדם"


def test_whitespace_collapsed():
    assert normalize("  שתי   מילים \n") == "שתי מילים"


def test_normalize_is_idempotent():
    once = normalize("מע״מ  ”אדם“")
    assert normalize(once) == once
