import psycopg


def build_chunks(conn: psycopg.Connection, document_id: int) -> int:
    """Пересобирает чанки документа. Один чанк на редакцию статьи."""
    conn.execute(
        "DELETE FROM chunk WHERE version_id IN ("
        "  SELECT pv.id FROM provision_version pv"
        "  JOIN provision p ON p.id = pv.provision_id WHERE p.document_id = %s)",
        (document_id,),
    )
    rows = conn.execute(
        "SELECT pv.id, p.path_he, pv.text_he, pv.valid_from, pv.valid_to"
        " FROM provision_version pv JOIN provision p ON p.id = pv.provision_id"
        " WHERE p.document_id = %s ORDER BY p.ordinal",
        (document_id,),
    ).fetchall()

    for version_id, path, text, valid_from, valid_to in rows:
        conn.execute(
            "INSERT INTO chunk (version_id, text_he, path_he, valid_from, valid_to)"
            " VALUES (%s, %s, %s, %s, %s)",
            (version_id, f"{path}\n{text}", path, valid_from, valid_to),
        )
    return len(rows)
