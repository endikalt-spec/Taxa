import json
import os
from datetime import date
from pathlib import Path

import pytest

from taxa.config import load_settings
from taxa.db import apply_migrations, connect
from taxa.index.embed import DIMENSION, EmbeddingResult
from taxa.retrieve.search import search

pytestmark = pytest.mark.skipif(not os.getenv("TAXA_TEST_DATABASE_URL"), reason="БД недоступна")


class StubEmbedder:
    def __init__(self, vector: list[float]):
        self._vector = vector

    def encode(self, texts):
        return [EmbeddingResult(dense=self._vector, sparse={}) for _ in texts]


def _insert_chunk(conn, text, path, valid_from, valid_to, dense_value):
    version_id = conn.execute(
        "INSERT INTO source (slug, title_he, base_url) VALUES (%s, 'x', 'x') RETURNING id",
        (f"s{dense_value}{valid_from}",),
    ).fetchone()[0]
    document_id = conn.execute(
        "INSERT INTO document (source_id, kind, title_he, url, raw_sha256)"
        " VALUES (%s, 'law', 'חוק', %s, '0') RETURNING id",
        (version_id, f"https://x/{dense_value}/{valid_from}"),
    ).fetchone()[0]
    provision_id = conn.execute(
        "INSERT INTO provision (document_id, level, number_he, path_he, ordinal)"
        " VALUES (%s, 'section', '1', %s, 1) RETURNING id",
        (document_id, path),
    ).fetchone()[0]
    pv_id = conn.execute(
        "INSERT INTO provision_version (provision_id, text_he, valid_from, valid_to, source_ref)"
        " VALUES (%s, %s, %s, %s, 'ref') RETURNING id",
        (provision_id, text, valid_from, valid_to),
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO chunk (version_id, text_he, path_he, valid_from, valid_to, dense, sparse)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (pv_id, text, path, valid_from, valid_to, str([dense_value] * DIMENSION), json.dumps({})),
    )


@pytest.fixture
def conn():
    with connect(load_settings(os.environ["TAXA_TEST_DATABASE_URL"])) as connection:
        apply_migrations(connection, Path("migrations"))
        connection.execute(
            "TRUNCATE document, provision, provision_version, citation, chunk, source CASCADE"
        )
        _insert_chunk(
            connection, "שיעור המס הוא 25 אחוזים", "ישן", date(2015, 1, 1), date(2020, 1, 1), 0.1
        )
        _insert_chunk(connection, "שיעור המס הוא 23 אחוזים", "חדש", date(2020, 1, 1), None, 0.1)
        connection.commit()
        yield connection


def test_as_of_selects_the_edition_in_force(conn):
    hits = search(
        conn, "שיעור המס", as_of=date(2018, 6, 1), embedder=StubEmbedder([0.1] * DIMENSION)
    )
    assert [h.path_he for h in hits] == ["ישן"]


def test_as_of_today_selects_current_edition(conn):
    hits = search(
        conn, "שיעור המס", as_of=date(2026, 1, 1), embedder=StubEmbedder([0.1] * DIMENSION)
    )
    assert [h.path_he for h in hits] == ["חדש"]


def test_k_limits_results(conn):
    hits = search(conn, "מס", as_of=date(2018, 6, 1), embedder=StubEmbedder([0.1] * DIMENSION), k=1)
    assert len(hits) == 1


def test_query_is_normalized_before_search(conn):
    hits = search(
        conn, "  שיעור   המס  ", as_of=date(2026, 1, 1), embedder=StubEmbedder([0.1] * DIMENSION)
    )
    assert hits and hits[0].path_he == "חדש"
