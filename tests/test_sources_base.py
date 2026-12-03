from taxa.sources.base import USER_AGENT, SourceDoc, http_client


def test_user_agent_identifies_project():
    assert "Taxa" in USER_AGENT
    assert "github.com/endikalt-spec/Taxa" in USER_AGENT


def test_client_sends_user_agent():
    with http_client() as client:
        assert client.headers["user-agent"] == USER_AGENT


def test_source_doc_is_hashable():
    doc = SourceDoc(doc_id="8989", title_he="פקודת מס הכנסה", url="https://x", kind="law")
    assert {doc, doc} == {doc}
