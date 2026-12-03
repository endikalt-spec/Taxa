import os

import pytest

from taxa.config import load_settings
from taxa.db import connect


def test_settings_read_database_url(monkeypatch):
    monkeypatch.setenv("TAXA_DATABASE_URL", "postgresql://u:p@localhost/db")
    assert load_settings().database_url == "postgresql://u:p@localhost/db"


@pytest.mark.skipif(not os.getenv("TAXA_TEST_DATABASE_URL"), reason="БД недоступна")
def test_connection_is_alive():
    with connect(load_settings(os.environ["TAXA_TEST_DATABASE_URL"])) as conn:
        assert conn.execute("SELECT 1").fetchone()[0] == 1
