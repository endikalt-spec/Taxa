import json

import httpx

from taxa.sources.wikisource import API_URL, WikisourceSource


def _api_response(content: str, revid: int = 42) -> httpx.Response:
    payload = {
        "query": {
            "pages": {
                "8989": {
                    "title": "פקודת מס הכנסה",
                    "pageid": 8989,
                    "revisions": [
                        {
                            "revid": revid,
                            "timestamp": "2026-07-21T10:00:18Z",
                            "slots": {"main": {"*": content}},
                        }
                    ],
                }
            }
        }
    }
    return httpx.Response(200, text=json.dumps(payload))


def test_discover_lists_configured_laws():
    docs = list(WikisourceSource().discover())
    titles = [d.title_he for d in docs]
    assert "פקודת מס הכנסה" in titles
    assert all(d.kind == "law" for d in docs)
    assert all(d.url.startswith("https://he.wikisource.org/wiki/") for d in docs)


def test_fetch_returns_wikitext_and_origin():
    transport = httpx.MockTransport(lambda request: _api_response("{{ח:התחלה}}"))
    source = WikisourceSource(transport=transport)
    doc = next(d for d in source.discover() if d.title_he == "פקודת מס הכנסה")

    data, origin = source.fetch(doc)

    assert data.decode("utf-8") == "{{ח:התחלה}}"
    assert origin["revid"] == 42
    assert origin["url"] == doc.url
    assert origin["api_url"] == API_URL


def test_health_fails_when_marker_template_missing():
    transport = httpx.MockTransport(lambda request: _api_response("текст без шаблонов"))
    ok, detail = WikisourceSource(transport=transport).health()
    assert not ok
    assert "ח:התחלה" in detail
