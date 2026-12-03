import time
from collections.abc import Iterator
from urllib.parse import quote

import httpx

from taxa.sources.base import MIN_DELAY_SECONDS, USER_AGENT, SourceDoc

API_URL = "https://he.wikisource.org/w/api.php"
PAGE_URL = "https://he.wikisource.org/wiki/"

#: Налоговое ядро. Расширяется по мере прохождения вех.
LAWS: tuple[str, ...] = (
    "פקודת מס הכנסה",
    "חוק מס ערך מוסף",
    "חוק מיסוי מקרקעין (שבח ורכישה)",
)

START_TEMPLATE = "{{ח:התחלה}}"


class WikisourceSource:
    """Адаптер проекта «ספר החוקים הפתוח» на he.wikisource.org."""

    slug = "wikisource"

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport
        self._last_request = 0.0

    def _client(self) -> httpx.Client:
        return httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=60.0,
            follow_redirects=True,
            transport=self._transport,
        )

    def _throttle(self) -> None:
        if self._transport is not None:
            return
        elapsed = time.monotonic() - self._last_request
        if elapsed < MIN_DELAY_SECONDS:
            time.sleep(MIN_DELAY_SECONDS - elapsed)
        self._last_request = time.monotonic()

    def discover(self) -> Iterator[SourceDoc]:
        for title in LAWS:
            yield SourceDoc(
                doc_id=title,
                title_he=title,
                url=PAGE_URL + quote(title.replace(" ", "_")),
                kind="law",
            )

    def fetch(self, doc: SourceDoc) -> tuple[bytes, dict]:
        self._throttle()
        params = {
            "action": "query",
            "prop": "revisions",
            "titles": doc.title_he,
            "rvprop": "content|timestamp|ids",
            "rvslots": "main",
            "format": "json",
        }
        with self._client() as client:
            response = client.get(API_URL, params=params)
        response.raise_for_status()
        pages = response.json()["query"]["pages"]
        page = next(iter(pages.values()))
        if "revisions" not in page:
            raise LookupError(f"страница отсутствует: {doc.title_he}")
        revision = page["revisions"][0]
        content = revision["slots"]["main"]["*"]
        origin = {
            "url": doc.url,
            "api_url": API_URL,
            "title": page["title"],
            "pageid": page.get("pageid"),
            "revid": revision["revid"],
            "revision_timestamp": revision.get("timestamp"),
        }
        return content.encode("utf-8"), origin

    def health(self) -> tuple[bool, str]:
        doc = next(iter(self.discover()))
        try:
            data, origin = self.fetch(doc)
        except Exception as exc:  # noqa: BLE001 — отчёт о доступности, не поток управления
            return False, f"{doc.title_he}: {exc}"
        text = data.decode("utf-8")
        if START_TEMPLATE not in text:
            return False, f"{doc.title_he}: не найден шаблон {START_TEMPLATE}"
        return True, f"{doc.title_he}: {len(text)} символов, revid {origin['revid']}"
