import os
from datetime import date
from pathlib import Path

import pytest

from taxa.config import load_settings
from taxa.db import apply_migrations, connect
from taxa.index.chunks import build_chunks
from taxa.parse.wikitext import parse_law
from taxa.structure.persist import store_law

pytestmark = pytest.mark.skipif(not os.getenv("TAXA_TEST_DATABASE_URL"), reason="БД недоступна")

FIXTURE = Path(__file__).parent / "fixtures" / "pmh_sample.wiki"


@pytest.fixture
def document_id():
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
        yield conn, doc_id


def test_creates_one_chunk_per_version(document_id):
    conn, doc_id = document_id
    assert build_chunks(conn, doc_id) == 2
    assert conn.execute("SELECT count(*) FROM chunk").fetchone()[0] == 2


def test_chunk_text_starts_with_path(document_id):
    conn, doc_id = document_id
    build_chunks(conn, doc_id)
    text = conn.execute(
        "SELECT text_he FROM chunk WHERE path_he LIKE %s", ("%פרק ראשון%",)
    ).fetchone()[0]
    assert text.startswith("פקודת מס הכנסה")
    assert "מס הכנסה יהא משתלם" in text


def test_chunk_copies_validity_period(document_id):
    conn, doc_id = document_id
    build_chunks(conn, doc_id)
    row = conn.execute(
        "SELECT valid_from, valid_to FROM chunk WHERE path_he LIKE %s", ("%הגדרות%",)
    ).fetchone()
    assert row == (date(2016, 1, 1), None)


def test_rebuild_is_idempotent(document_id):
    conn, doc_id = document_id
    build_chunks(conn, doc_id)
    build_chunks(conn, doc_id)
    assert conn.execute("SELECT count(*) FROM chunk").fetchone()[0] == 2
