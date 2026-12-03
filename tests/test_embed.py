import os
from datetime import date
from pathlib import Path

import pytest

from taxa.config import load_settings
from taxa.db import apply_migrations, connect
from taxa.index.chunks import build_chunks
from taxa.index.embed import DIMENSION, EmbeddingResult, embed_document
from taxa.parse.wikitext import parse_law
from taxa.structure.persist import store_law

pytestmark = pytest.mark.skipif(not os.getenv("TAXA_TEST_DATABASE_URL"), reason="БД недоступна")

FIXTURE = Path(__file__).parent / "fixtures" / "pmh_sample.wiki"


class FakeEmbedder:
    def __init__(self):
        self.seen: list[str] = []

    def encode(self, texts: list[str]) -> list[EmbeddingResult]:
        self.seen.extend(texts)
        return [
            EmbeddingResult(dense=[float(len(t) % 7)] * DIMENSION, sparse={"מס": 0.9})
            for t in texts
        ]


@pytest.fixture
def prepared():
    with connect(load_settings(os.environ["TAXA_TEST_DATABASE_URL"])) as conn:
        apply_migrations(conn, Path("migrations"))
        conn.execute(
            "TRUNCATE document, provision, provision_version, citation, chunk, source CASCADE"
        )
        conn.commit()
        law = parse_law(FIXTURE.read_text(encoding="utf-8"))
        doc_id = store_law(
            conn,
            law,
            source_slug="wikisource",
            url="https://x",
            raw_sha256="0" * 64,
            enacted=date(1961, 1, 1),
        )
        build_chunks(conn, doc_id)
        yield conn, doc_id


def test_writes_dense_and_sparse(prepared):
    conn, doc_id = prepared
    assert embed_document(conn, doc_id, FakeEmbedder()) == 2
    row = conn.execute("SELECT vector_dims(dense), sparse FROM chunk LIMIT 1").fetchone()
    assert row[0] == DIMENSION
    assert row[1] == {"מס": 0.9}


def test_skips_already_embedded(prepared):
    conn, doc_id = prepared
    embedder = FakeEmbedder()
    embed_document(conn, doc_id, embedder)
    first_pass = len(embedder.seen)
    assert embed_document(conn, doc_id, embedder) == 0
    assert len(embedder.seen) == first_pass


def test_respects_batch_size(prepared):
    conn, doc_id = prepared

    class Counting(FakeEmbedder):
        batches = 0

        def encode(self, texts):
            Counting.batches += 1
            return super().encode(texts)

    embed_document(conn, doc_id, Counting(), batch_size=1)
    assert Counting.batches == 2
