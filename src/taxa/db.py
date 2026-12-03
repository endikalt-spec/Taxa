from pathlib import Path

import psycopg

from taxa.config import Settings


def connect(settings: Settings) -> psycopg.Connection:
    return psycopg.connect(settings.database_url, autocommit=False)


def apply_migrations(conn: psycopg.Connection, path: Path) -> list[str]:
    if not path.is_dir():
        raise FileNotFoundError(f"Папка миграций не найдена: {path}")
    conn.execute("SELECT pg_advisory_xact_lock(731605261)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migration ("
        "  name TEXT PRIMARY KEY,"
        "  applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
    )
    done = {r[0] for r in conn.execute("SELECT name FROM schema_migration").fetchall()}
    applied = []
    for sql_file in sorted(path.glob("*.sql")):
        if sql_file.name in done:
            continue
        conn.execute(sql_file.read_text(encoding="utf-8"))
        conn.execute("INSERT INTO schema_migration (name) VALUES (%s)", (sql_file.name,))
        applied.append(sql_file.name)
    conn.commit()
    return applied
