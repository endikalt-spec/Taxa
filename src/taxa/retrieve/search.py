import re
from dataclasses import dataclass
from datetime import date

import psycopg

from taxa.hebrew import normalize
from taxa.index.embed import Embedder

RRF_K = 60
_STOP_WORDS = frozenset(
    "מה מי איך האם כמה של את על לפי עם או גם זה זו אני שלי כיצד עבור בשנת שנה מסוים".split()
)


@dataclass(frozen=True)
class Hit:
    chunk_id: int
    path_he: str
    text_he: str
    valid_from: date
    score: float
    source_ref: str


_PERIOD = "c.valid_from <= %(as_of)s AND (c.valid_to IS NULL OR c.valid_to > %(as_of)s)"
_BASE = f"""
SELECT c.id, c.path_he, pv.text_he, c.valid_from, pv.source_ref
FROM chunk c JOIN provision_version pv ON pv.id = c.version_id
WHERE {_PERIOD}
"""
_DENSE = (
    _BASE
    + """
AND c.dense IS NOT NULL
ORDER BY c.dense <=> %(vector)s::vector, c.id
LIMIT %(limit)s
"""
)
_LEXICAL = (
    _BASE
    + """
AND to_tsvector('simple', c.text_he) @@ to_tsquery('simple', %(terms)s)
ORDER BY ts_rank(to_tsvector('simple', c.text_he), to_tsquery('simple', %(terms)s), 1) DESC,
         word_similarity(%(query)s, c.text_he) DESC, c.id
LIMIT %(limit)s
"""
)


def search(
    conn: psycopg.Connection,
    query: str,
    *,
    as_of: date,
    embedder: Embedder | None = None,
    k: int = 10,
) -> list[Hit]:
    normalized = normalize(query)
    terms = list(
        dict.fromkeys(
            token
            for token in re.findall(r"[^\W_]+", normalized.lower())
            if len(token) >= 2 and not token.isdecimal() and token not in _STOP_WORDS
        )
    )[:40]
    if not terms or k < 1:
        return []
    variants = set(terms)
    for term in terms:
        if re.fullmatch("[א-ת]+", term):
            variants.update(prefix + term for prefix in "בהוכלמש")
            if len(term) >= 4 and term[0] in "בהוכלמש":
                variants.add(term[1:])
    params = {
        "query": normalized,
        "terms": " | ".join(sorted(variants)),
        "as_of": as_of,
        "limit": k * 5,
    }
    lexical = conn.execute(_LEXICAL, params).fetchall()
    rankings = [lexical]
    if embedder is not None and lexical:
        params["vector"] = str(embedder.encode([normalized])[0].dense)
        rankings.append(conn.execute(_DENSE, params).fetchall())

    scores: dict[int, float] = {}
    payload = {row[0]: row for row in lexical}
    for rows in rankings:
        for rank, row in enumerate(rows, start=1):
            chunk_id = row[0]
            if chunk_id in payload:
                scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (RRF_K + rank)

    ordered = sorted(scores, key=scores.__getitem__, reverse=True)[:k]
    hits = []
    for chunk_id in ordered:
        _, path, text, valid_from, source_ref = payload[chunk_id]
        hits.append(Hit(chunk_id, path, text, valid_from, scores[chunk_id], source_ref))
    return hits
