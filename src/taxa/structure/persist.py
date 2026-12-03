from datetime import date
from urllib.parse import quote

import psycopg

from taxa.parse.refs import extract_refs
from taxa.parse.wikitext import LawDoc, Node, section_text
from taxa.structure.invariants import check
from taxa.temporal.amendments import build_registry, valid_from

PATH_SEPARATOR = " › "


class CorpusError(RuntimeError):
    """Закон не прошёл структурную проверку и не записан."""


def _ensure_source(conn: psycopg.Connection, slug: str) -> int:
    return conn.execute(
        "INSERT INTO source (slug, title_he, base_url) VALUES (%s, %s, %s)"
        " ON CONFLICT (slug) DO UPDATE SET slug = EXCLUDED.slug RETURNING id",
        (slug, slug, "https://he.wikisource.org"),
    ).fetchone()[0]


def _label(node: Node) -> str:
    parts = [p for p in (node.number_he, node.title_he) if p]
    return " ".join(parts) or (node.anchor or node.level)


def store_law(
    conn: psycopg.Connection,
    law: LawDoc,
    *,
    source_slug: str,
    url: str,
    raw_sha256: str,
    enacted: date,
    snapshot_date: date | None = None,
    revision_url: str | None = None,
) -> int:
    violations = check(law)
    if violations:
        raise CorpusError("; ".join(f"{v.rule}: {v.detail}" for v in violations))

    registry = build_registry(law.preamble)
    source_id = _ensure_source(conn, source_slug)
    document_id = conn.execute(
        "INSERT INTO document (source_id, kind, title_he, external_id, url, raw_sha256)"
        " VALUES (%s, 'law', %s, %s, %s, %s)"
        " ON CONFLICT (source_id, url) DO UPDATE SET title_he = EXCLUDED.title_he,"
        " external_id = EXCLUDED.external_id, raw_sha256 = EXCLUDED.raw_sha256,"
        " fetched_at = now() RETURNING id",
        (source_id, law.title_he, law.registry_id, url, raw_sha256),
    ).fetchone()[0]

    conn.execute("DELETE FROM provision WHERE document_id = %s", (document_id,))
    ordinal = 0

    def insert(node: Node, parent_id: int | None, prefix: str) -> None:
        nonlocal ordinal
        ordinal += 1
        path = f"{prefix}{PATH_SEPARATOR}{_label(node)}" if prefix else _label(node)
        provision_id = conn.execute(
            "INSERT INTO provision"
            " (document_id, parent_id, level, number_he, anchor, title_he, path_he, ordinal)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                document_id,
                parent_id,
                node.level,
                node.number_he,
                node.anchor,
                node.title_he,
                path,
                ordinal,
            ),
        ).fetchone()[0]

        if node.level == "section" and not node.heading_only:
            when, label = valid_from(node.amendments, registry, enacted)
            anchor = node.anchor or f"סעיף {node.number_he}"
            source_ref = f"{revision_url or url}#{quote(anchor)}"
            conn.execute(
                "INSERT INTO provision_version"
                " (provision_id, text_he, valid_from, valid_to, amended_by, source_ref)"
                " VALUES (%s, %s, %s, NULL, %s, %s)",
                (provision_id, section_text(node), snapshot_date or when, label, source_ref),
            )
            for ref in extract_refs(node.raw_he):
                conn.execute(
                    "INSERT INTO citation (from_provision, kind, target_raw, surface_text)"
                    " VALUES (%s, %s, %s, %s)",
                    (provision_id, ref.kind, ref.target_raw, ref.surface_text),
                )

        for child in node.children:
            insert(child, provision_id, path)

    for root in law.nodes:
        insert(root, None, law.title_he)

    return document_id
