from click.testing import CliRunner

from taxa.cli import main


def test_help_lists_commands():
    result = CliRunner().invoke(main, ["--help"])
    assert result.exit_code == 0
    for command in ("ingest", "search", "sources"):
        assert command in result.output


def test_search_requires_as_of():
    result = CliRunner().invoke(main, ["search", "מס הכנסה"])
    assert result.exit_code != 0
    assert "as-of" in result.output


def test_ingest_help_mentions_law_option():
    result = CliRunner().invoke(main, ["ingest", "--help"])
    assert result.exit_code == 0
    assert "--law" in result.output
