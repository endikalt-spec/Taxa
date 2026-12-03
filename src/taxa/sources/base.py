from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

import httpx

USER_AGENT = "Taxa/0.1 (+https://github.com/endikalt-spec/Taxa)"
MIN_DELAY_SECONDS = 1.0


@dataclass(frozen=True)
class SourceDoc:
    doc_id: str
    title_he: str
    url: str
    kind: str


class Source(Protocol):
    slug: str

    def discover(self) -> Iterator[SourceDoc]: ...

    def fetch(self, doc: SourceDoc) -> tuple[bytes, dict]: ...

    def health(self) -> tuple[bool, str]: ...


def http_client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=60.0, follow_redirects=True)
