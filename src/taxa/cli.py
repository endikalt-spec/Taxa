from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import click

from taxa import __version__
from taxa.config import load_settings
from taxa.db import apply_migrations, connect

MIGRATIONS = Path("migrations")
ISRAEL = ZoneInfo("Asia/Jerusalem")


@click.group()
@click.version_option(__version__)
def main() -> None:
    """Taxa — корпус израильского налогового права."""


@main.group()
def sources() -> None:
    """Работа с источниками."""


@sources.command("check")
def sources_check() -> None:
    """Проверяет API ויקיטקסט."""
    from taxa.sources.wikisource import WikisourceSource

    ok, detail = WikisourceSource().health()
    if not ok:
        raise click.ClickException(detail)
    click.echo(detail)


@main.command()
def migrate() -> None:
    """Применяет миграции PostgreSQL."""
    with connect(load_settings()) as conn:
        for name in apply_migrations(conn, MIGRATIONS):
            click.echo(name)


@main.command()
@click.option("--law", "law_title", type=str, help="Название закона из списка поставщика.")
@click.option("--embeddings", is_flag=True, help="Построить векторы BGE-M3 (extra embed).")
def ingest(law_title: str | None, embeddings: bool) -> None:
    """Архивирует и индексирует текущие снимки открытых законов."""
    from taxa.archive.store import Archive
    from taxa.index.chunks import build_chunks
    from taxa.index.embed import BGEM3Embedder, embed_document
    from taxa.parse.wikitext import parse_law
    from taxa.sources.wikisource import WikisourceSource
    from taxa.structure.persist import CorpusError, store_law

    settings = load_settings()
    archive = Archive(settings.data_dir / "archive")
    source = WikisourceSource()
    docs = [doc for doc in source.discover() if law_title is None or doc.title_he == law_title]
    if not docs:
        raise click.BadParameter("закон отсутствует в реестре источника", param_hint="--law")
    embedder = BGEM3Embedder() if embeddings else None

    with connect(settings) as conn:
        apply_migrations(conn, MIGRATIONS)
        for doc in docs:
            data, origin = source.fetch(doc)
            digest = archive.put(data, origin)
            observed = datetime.fromisoformat(archive.origin(digest)["stored_at"])
            snapshot_date = observed.astimezone(ISRAEL).date()
            revision_url = f"https://he.wikisource.org/w/index.php?oldid={int(origin['revid'])}"
            law = parse_law(data.decode("utf-8"))
            try:
                with conn.transaction():
                    document_id = store_law(
                        conn,
                        law,
                        source_slug=source.slug,
                        url=doc.url,
                        raw_sha256=digest,
                        enacted=snapshot_date,
                        snapshot_date=snapshot_date,
                        revision_url=revision_url,
                    )
                    count = build_chunks(conn, document_id)
                    if embedder is not None:
                        embed_document(conn, document_id, embedder)
            except CorpusError as exc:
                raise click.ClickException(f"{doc.title_he}: {exc}") from exc
            click.echo(f"{doc.title_he} · {count} · {revision_url}")


@main.command()
@click.argument("query")
@click.option("--as-of", required=True, type=click.DateTime(formats=["%Y-%m-%d"]))
@click.option("-k", "limit", default=5, type=click.IntRange(1, 30))
@click.option("--embeddings", is_flag=True, help="Поиск по векторному индексу BGE-M3.")
def search(query: str, as_of: datetime, limit: int, embeddings: bool) -> None:
    """Ищет доступные редакции на указанную дату."""
    from taxa.index.embed import BGEM3Embedder
    from taxa.retrieve.search import search as run_search

    embedder = BGEM3Embedder() if embeddings else None
    with connect(load_settings()) as conn:
        for hit in run_search(conn, query, as_of=as_of.date(), embedder=embedder, k=limit):
            click.echo(f"{hit.path_he}\n{hit.text_he[:200]}\n{hit.source_ref}")


@main.command("bot")
@click.option("--embeddings", is_flag=True, help="Включить векторный поиск BGE-M3.")
def bot_command(embeddings: bool) -> None:
    """Запускает закрытого Telegram-бота в режиме polling."""
    from taxa.bot import BotConfigError, run
    from taxa.index.embed import BGEM3Embedder

    try:
        run(load_settings(), BGEM3Embedder() if embeddings else None)
    except BotConfigError as exc:
        raise click.ClickException(str(exc)) from exc
