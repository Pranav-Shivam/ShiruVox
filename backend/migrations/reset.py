from pathlib import Path

from core.db import get_db_client

RESET_SQL_PATH = Path(__file__).parent / "reset.sql"


def reset_all() -> None:
    """Drops and recreates every application table from scratch. Destructive
    -- wipes all rows. Not tracked in shiruvox_migrations, so it can be
    re-run any time (unlike migrations/apply.py's one-shot files)."""
    client = get_db_client()
    client.execute(RESET_SQL_PATH.read_text())


if __name__ == "__main__":
    reset_all()
