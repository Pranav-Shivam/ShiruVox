"""Ingest the eval corpus through the normal DocumentService / YouTubeService.

Run from repo root with the backend env configured (DATABASE_URL, embedding
provider, ...):

    EVAL_USER_PASSWORD=... python eval/ingest.py [--with-study]

Creates (or reuses) the eval user, ingests each corpus PDF and video, and
writes eval/corpus/ingest_map.json mapping dataset source_id slugs to the DB
ids. Study-page generation is skipped by default so ingestion needs no LLM.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "eval" / "corpus"
sys.path.insert(0, str(ROOT / "backend"))
os.chdir(ROOT / "backend")  # relative settings paths (chroma dir, .env) resolve like the app

from isolate import use_eval_storage  # noqa: E402

use_eval_storage(ROOT / "backend")  # own DB + Chroma dir; backend tests truncate the dev DB


from app.auth.repository import UserRepository  # noqa: E402
from app.auth.service import UserService  # noqa: E402
from app.documents.service import DocumentService  # noqa: E402
from app.youtube.service import YouTubeService  # noqa: E402
from core.db.postgres.client import get_db_client  # noqa: E402

manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-study", action="store_true", help="also run eager Study-page generation (needs an LLM)")
    args = parser.parse_args()

    email = os.environ.get("EVAL_USER_EMAIL", "eval@shiruvox.local")
    password = os.environ["EVAL_USER_PASSWORD"]
    if not args.with_study:
        DocumentService._generate_study_content = lambda *a, **k: None  # type: ignore[method-assign]

    client = get_db_client()
    user = UserRepository().get_by_email(client, email) or UserService().register(client, email, password)

    id_map_path = CORPUS / "ingest_map.json"
    id_map = json.loads(id_map_path.read_text(encoding="utf-8")) if id_map_path.exists() else {}

    for slug, meta in manifest["sources"].items():
        if slug in id_map:
            print(f"skip {slug}: already ingested as {id_map[slug]['db_id']}")
            continue
        if meta["source_type"] == "document":
            doc = DocumentService().ingest_pdf(client, user.id, meta["file"], (CORPUS / meta["file"]).read_bytes())
            status, db_id = doc.status, doc.id
        else:
            video = YouTubeService().ingest_url(client, user.id, meta["url"])
            status, db_id = video.status, video.id
        print(f"{slug}: {status} ({db_id})")
        if status != "ready":
            sys.exit(f"ingestion of {slug} failed with status {status}")
        id_map[slug] = {"source_type": meta["source_type"], "db_id": db_id, "user_id": user.id}
        id_map_path.write_text(json.dumps(id_map, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
