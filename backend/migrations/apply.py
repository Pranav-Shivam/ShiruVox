from pathlib import Path

from core.db import get_db_client

MIGRATIONS_DIR = Path(__file__).parent


def _applied_migrations(client) -> set[str]:
    client.execute(
        "CREATE TABLE IF NOT EXISTS public.shiruvox_migrations "
        "(filename TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
    )
    _, rows = client.fetch("SELECT filename FROM public.shiruvox_migrations")
    return {row[0] for row in rows}


def apply_all() -> None:
    client = get_db_client()
    done = _applied_migrations(client)
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if path.name in done:
            continue
        client.execute(path.read_text())
        client.execute("INSERT INTO public.shiruvox_migrations (filename) VALUES (%s)", [path.name])


if __name__ == "__main__":
    apply_all()
