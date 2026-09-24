"""Point eval scripts at their own Postgres database and Chroma directory.

backend/conftest.py truncates every app table on the dev database at the end
of each test session, which would wipe the ingested eval corpus. Call
use_eval_storage() before importing anything from the backend.

Overrides: EVAL_DATABASE_URL, EVAL_CHROMA_PERSIST_DIR. Create the database once
and apply migrations with `DATABASE_URL=<eval url> python -m migrations.apply`
from backend/.
"""
import os
from pathlib import Path

EVAL_DB_NAME = "shiruvox_eval"


def _dev_database_url(env_file: Path) -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("DATABASE_URL="):
            return line.split("=", 1)[1].strip().strip('"')
    raise RuntimeError(f"DATABASE_URL not set in environment or {env_file}")


def use_eval_storage(backend_dir: Path) -> None:
    eval_url = os.environ.get("EVAL_DATABASE_URL")
    if not eval_url:
        dev_url = _dev_database_url(backend_dir / ".env")
        eval_url = dev_url.rpartition("/")[0] + "/" + EVAL_DB_NAME
    os.environ["DATABASE_URL"] = eval_url
    os.environ["CHROMA_PERSIST_DIR"] = os.environ.get("EVAL_CHROMA_PERSIST_DIR", "./data/chroma_eval")
