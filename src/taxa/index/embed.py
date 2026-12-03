import json
from dataclasses import dataclass
from typing import Protocol

import psycopg

DIMENSION = 1024
MODEL_NAME = "BAAI/bge-m3"


@dataclass(frozen=True)
class EmbeddingResult:
    dense: list[float]
    sparse: dict[str, float]


class Embedder(Protocol):
    def encode(self, texts: list[str]) -> list[EmbeddingResult]: ...


class BGEM3Embedder:
    """Плотные и разреженные веса одной моделью — иврит без отдельного стеммера."""

    def __init__(self, use_fp16: bool = False) -> None:
        from FlagEmbedding import BGEM3FlagModel

        self._model = BGEM3FlagModel(MODEL_NAME, use_fp16=use_fp16)

    def encode(self, texts: list[str]) -> list[EmbeddingResult]:
        output = self._model.encode(texts, return_dense=True, return_sparse=True, max_length=1024)
        results = []
        for dense, sparse in zip(output["dense_vecs"], output["lexical_weights"], strict=True):
            results.append(
                EmbeddingResult(
                    dense=[float(x) for x in dense],
                    sparse={str(k): float(v) for k, v in sparse.items()},
                )
            )
        return results


def embed_document(
    conn: psycopg.Connection,
    document_id: int,
    embedder: Embedder,
    batch_size: int = 16,
) -> int:
    """Векторизует чанки документа, у которых ещё нет вектора."""
    rows = conn.execute(
        "SELECT c.id, c.text_he FROM chunk c"
        " JOIN provision_version pv ON pv.id = c.version_id"
        " JOIN provision p ON p.id = pv.provision_id"
        " WHERE p.document_id = %s AND c.dense IS NULL ORDER BY c.id",
        (document_id,),
    ).fetchall()

    done = 0
    for start in range(0, len(rows), batch_size):
        batch = rows[start : start + batch_size]
        for (chunk_id, _), result in zip(
            batch, embedder.encode([t for _, t in batch]), strict=True
        ):
            conn.execute(
                "UPDATE chunk SET dense = %s::vector, sparse = %s::jsonb WHERE id = %s",
                (str(result.dense), json.dumps(result.sparse, ensure_ascii=False), chunk_id),
            )
            done += 1
    return done
