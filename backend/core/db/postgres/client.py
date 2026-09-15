from core.db.postgres_pool import get_pool


class DBClient:
    def __init__(self, pool) -> None:
        self._pool = pool

    def fetch(self, sql: str, params: list | tuple | None = None) -> tuple[list[str], list[tuple]]:
        """Runs sql and returns (columns, rows). Commits on success, like execute()."""
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                cols = [desc[0] for desc in cur.description] if cur.description else []
                rows = cur.fetchall()
                return cols, rows

    def execute(self, sql: str, params: list | tuple | None = None) -> int:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                try:
                    cur.execute(sql, params)
                    conn.commit()
                    return cur.rowcount
                except Exception:
                    conn.rollback()
                    raise


def get_db_client() -> DBClient:
    return DBClient(get_pool())
