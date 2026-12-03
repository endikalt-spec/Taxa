import os
from datetime import date
from pathlib import Path

import pytest

from taxa.config import load_settings
from taxa.db import apply_migrations, connect
from taxa.parse.wikitext import parse_law
from taxa.structure.persist import CorpusError, store_law

pytestmark = pytest.mark.skipif(not os.getenv("TAXA_TEST_DATABASE_URL"), reason="БД недоступна")

FIXTURE = Path(__file__).parent / "fixtures" / "pmh_sample.wiki"
ENACTED = date(1961, 1, 1)


@pytest.fixture
def conn():
    with connect(load_settings(os.environ["TAXA_TEST_DATABASE_URL"])) as connection:
        apply_migrations(connection, Path("migrations"))
        connection.execute(
            "TRUNCATE document, provision, provision_version, citation, chunk, source CASCADE"
        )
        connection.commit()
        yield connection


def _store(conn):
    law = parse_law(FIXTURE.read_text(encoding="utf-8"))
    return store_law(
        conn,
        law,
        source_slug="wikisource",
        url="https://he.wikisource.org/x",
        raw_sha256="0" * 64,
        enacted=ENACTED,
    )


def test_stores_sections_with_versions(conn):
    document_id = _store(conn)
    count = conn.execute(
        "SELECT count(*) FROM provision WHERE document_id = %s AND level = 'section'",
        (document_id,),
    ).fetchone()[0]
    assert count == 2

    versions = conn.execute("SELECT count(*) FROM provision_version").fetchone()[0]
    assert versions == count


def test_section_one_dated_by_latest_amendment(conn):
    _store(conn)
    row = conn.execute(
        "SELECT pv.valid_from, pv.valid_to, pv.amended_by FROM provision_version pv"
        " JOIN provision p ON p.id = pv.provision_id WHERE p.number_he = '1'"
    ).fetchone()
    assert row[0] == date(2016, 1, 1)
    assert row[1] is None
    assert row[2] == 'תשע"ו'


def test_path_contains_parent_hierarchy(conn):
    _store(conn)
    path = conn.execute("SELECT path_he FROM provision WHERE number_he = '2'").fetchone()[0]
    assert "חלק ב'" in path
    assert "פרק ראשון" in path


def test_citations_recorded(conn):
    _store(conn)
    kinds = conn.execute("SELECT kind, count(*) FROM citation GROUP BY kind").fetchall()
    assert dict(kinds) == {"internal": 1, "external": 1}


def test_broken_law_is_rejected_entirely(conn):
    law = parse_law(FIXTURE.read_text(encoding="utf-8"))
    law.title_he = ""
    with pytest.raises(CorpusError):
        store_law(
            conn,
            law,
            source_slug="wikisource",
            url="https://he.wikisource.org/y",
            raw_sha256="1" * 64,
            enacted=ENACTED,
        )
    conn.rollback()
    assert conn.execute("SELECT count(*) FROM document").fetchone()[0] == 0
