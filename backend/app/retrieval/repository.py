from typing import Optional

from app.retrieval.constant import CHUNKS_TABLE
from app.retrieval.schema import ChunkSchema


def _row_to_dict(cols: list[str], row: tuple) -> dict:
    return dict(zip(cols, row))


def _dict_to_chunk(r: dict) -> ChunkSchema:
    return ChunkSchema(
        id=r["id"],
        source_type=r["source_type"],
        source_id=r["source_id"],
        position=r["position"],
        text=r["text"],
        page_number=r.get("page_number"),
        timestamp_seconds=float(r["timestamp_seconds"]) if r.get("timestamp_seconds") is not None else None,
        created_by=r.get("created_by"),
        updated_by=r.get("updated_by"),
        created_at=r.get("created_at"),
        updated_at=r.get("updated_at"),
        deleted_at=r.get("deleted_at"),
    )


class ChunkRepository:
    def insert_many(self, client, chunks: list[ChunkSchema]) -> None:
        for c in chunks:
            client.execute(
                f"""
                INSERT INTO {CHUNKS_TABLE}
                    (id, source_type, source_id, position, page_number, timestamp_seconds, text, search_vector, created_by, updated_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, to_tsvector('english', %s), %s, %s)
                """,
                [c.id, c.source_type, c.source_id, c.position, c.page_number, c.timestamp_seconds,
                 c.text, c.text, c.created_by, c.updated_by],
            )

    def list_by_source(self, client, source_type: str, source_id: str) -> list[ChunkSchema]:
        sql = f"""
            SELECT * FROM {CHUNKS_TABLE}
            WHERE source_type = %s AND source_id = %s AND deleted_at IS NULL
            ORDER BY position ASC
        """
        cols, rows = client.fetch(sql, [source_type, source_id])
        return [_dict_to_chunk(_row_to_dict(cols, row)) for row in rows]

    def get_by_ids(self, client, ids: list[str]) -> list[ChunkSchema]:
        if not ids:
            return []
        placeholders = ",".join(["%s"] * len(ids))
        sql = f"SELECT * FROM {CHUNKS_TABLE} WHERE id IN ({placeholders}) AND deleted_at IS NULL"
        cols, rows = client.fetch(sql, ids)
        return [_dict_to_chunk(_row_to_dict(cols, row)) for row in rows]

    def keyword_search(
        self,
        client,
        source_type: str,
        source_id: str,
        query: str,
        limit: int = 10,
        page_number: Optional[int] = None,
        page_window: Optional[int] = None,
    ) -> list[str]:
        conditions = [
            "source_type = %s", "source_id = %s", "deleted_at IS NULL",
            "search_vector @@ plainto_tsquery('english', %s)",
        ]
        params: list = [source_type, source_id, query]
        if page_number is not None and page_window is not None:
            conditions.append("page_number BETWEEN %s AND %s")
            params += [page_number - page_window, page_number + page_window]
        elif page_number is not None:
            conditions.append("page_number = %s")
            params.append(page_number)

        sql = f"""
            SELECT id FROM {CHUNKS_TABLE}
            WHERE {' AND '.join(conditions)}
            ORDER BY ts_rank(search_vector, plainto_tsquery('english', %s)) DESC
            LIMIT %s
        """
        params += [query, limit]
        _, rows = client.fetch(sql, params)
        return [row[0] for row in rows]
