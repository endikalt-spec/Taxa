import pytest

from taxa.archive.store import Archive


def test_put_returns_sha256_and_roundtrips(tmp_path):
    archive = Archive(tmp_path)
    digest = archive.put(b"shalom", {"url": "https://example.test"})

    assert len(digest) == 64
    assert archive.get(digest) == b"shalom"
    assert archive.origin(digest)["url"] == "https://example.test"


def test_same_content_yields_same_digest(tmp_path):
    archive = Archive(tmp_path)
    assert archive.put(b"same", {"url": "a"}) == archive.put(b"same", {"url": "b"})


def test_has_reports_presence(tmp_path):
    archive = Archive(tmp_path)
    digest = archive.put(b"x", {})
    assert archive.has(digest)
    assert not archive.has("0" * 64)


def test_get_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        Archive(tmp_path).get("0" * 64)
