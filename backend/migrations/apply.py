from pathlib import Path

from core.db import get_db_client
from core.utils.tables import MIGRATIONS_TABLE

MIGRATIONS_DIR = Path(__file__).parent


def _applied_migrations(client) -> set[str]:
    client.execute(
        f"CREATE TABLE IF NOT EXISTS {MIGRATIONS_TABLE} "
        "(filename TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
    )
    _, rows = client.fetch(f"SELECT filename FROM {MIGRATIONS_TABLE}")
    return {row[0] for row in rows}


def apply_all() -> None:
    client = get_db_client()
    done = _applied_migrations(client)
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if path.name in done:
            continue
        client.execute(path.read_text())
        client.execute(f"INSERT INTO {MIGRATIONS_TABLE} (filename) VALUES (%s)", [path.name])


if __name__ == "__main__":
    apply_all()
