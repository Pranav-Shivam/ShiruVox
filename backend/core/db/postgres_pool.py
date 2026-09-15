from psycopg_pool import ConnectionPool

from core.config import get_settings

_pool: ConnectionPool | None = None


def get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(conninfo=get_settings().database_url, min_size=1, max_size=10, open=True)
    return _pool
