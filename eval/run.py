"""Generate answers for an eval dataset through the app's retrieval + chat prompt path.

Run from repo root with the backend env configured (backend/.env):

    python eval/run.py --config eval/configs/baseline.yaml --dataset eval/datasets/eval_v1.jsonl \
        [--limit N] [--run-id ID]

Config keys (YAML):
    name        label stored in the results file
    mode        hybrid | vector | keyword
    use_hyde    bool, HyDE query expansion for the vector leg
    rrf_k       int, reciprocal-rank-fusion constant
    overfetch   int or null (null = retrieval default max(n_results*4, 10))
    n_results   int, chunks passed to the LLM

Outputs eval/results/.work/<run_id>/generated.jsonl and meta.json. Rows already in
generated.jsonl are skipped, so an interrupted run resumes. Judging is a separate step
(eval/judge/, eval/score.py).
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "eval" / "results" / ".work"
ID_MAP = ROOT / "eval" / "corpus" / "ingest_map.json"
sys.path.insert(0, str(ROOT / "backend"))
os.chdir(ROOT / "backend")  # relative settings paths (chroma dir, .env) resolve like the app

from isolate import use_eval_storage  # noqa: E402

use_eval_storage(ROOT / "backend")  # own DB + Chroma dir; backend tests truncate the dev DB


from app.llm.base import ChatMessage  # noqa: E402
from app.llm.registry import get_provider  # noqa: E402
from app.retrieval.service import RetrievalService  # noqa: E402
from core.config import get_settings  # noqa: E402
from core.db.postgres.client import get_db_client  # noqa: E402

CONFIG_KEYS = ("name", "mode", "use_hyde", "rrf_k", "overfetch", "n_results")

# Mirrors ChatService.send_message (backend/app/chat/service.py), which builds this inline and
# exposes no reusable function: default (no persona) system prompt + "Relevant context" block.
DEFAULT_SYSTEM_PROMPT = "You are a helpful tutor answering questions about the provided material."


def build_messages(question: str, contexts: list[str]) -> list[ChatMessage]:
    context_text = "\n\n".join(contexts)
    return [
        ChatMessage(role="system", content=f"{DEFAULT_SYSTEM_PROMPT}\n\nRelevant context:\n{context_text}"),
        ChatMessage(role="user", content=question),
    ]


def load_config(path: Path) -> dict:
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    missing = [k for k in CONFIG_KEYS if k not in cfg]
    if missing:
        sys.exit(f"config {path} missing keys: {missing}")
    return {k: cfg[k] for k in CONFIG_KEYS}


def git_sha() -> str:
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                          text=True).stdout.strip() or "unknown"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--run-id")
    args = parser.parse_args()

    # resolve against the launch dir (cwd changed to backend/ at import time)
    config_path = args.config if args.config.is_absolute() else ROOT / args.config
    dataset_path = args.dataset if args.dataset.is_absolute() else ROOT / args.dataset
    cfg = load_config(config_path)
    run_id = args.run_id or f"{cfg['name']}-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}"
    items = [json.loads(l) for l in dataset_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.limit:
        items = items[: args.limit]
    id_map = json.loads(ID_MAP.read_text(encoding="utf-8"))

    out_dir = WORK / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    generated = out_dir / "generated.jsonl"
    done = {json.loads(l)["id"] for l in generated.read_text(encoding="utf-8").splitlines() if l.strip()} \
        if generated.exists() else set()

    provider_name = get_settings().llm_default_provider
    provider = get_provider(provider_name)
    client = get_db_client()
    retrieval = RetrievalService()

    (out_dir / "meta.json").write_text(json.dumps({
        "run_id": run_id,
        "config": cfg,
        "dataset": {"path": dataset_path.relative_to(ROOT).as_posix() if dataset_path.is_relative_to(ROOT)
                    else str(dataset_path),
                    "sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(), "n_items": len(items)},
        "git_sha": git_sha(),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generation_model": f"{provider_name}:{provider.default_model}",
    }, indent=2), encoding="utf-8")

    with generated.open("a", encoding="utf-8") as fh:
        for n, item in enumerate(items, 1):
            if item["id"] in done:
                continue
            src = id_map[item["source_id"]]
            start = time.perf_counter()
            hits = retrieval.hybrid_search(
                client, src["source_type"], src["db_id"], item["question"], n_results=cfg["n_results"],
                provider_name=provider_name, use_hyde=cfg["use_hyde"], rrf_k=cfg["rrf_k"],
                overfetch=cfg["overfetch"], mode=cfg["mode"],
            )
            contexts = [h.text for h in hits]
            if not contexts and cfg["mode"] != "keyword":  # keyword-only can legitimately match nothing
                sys.exit(f"{item['id']}: retrieval returned no chunks for {item['source_id']} "
                         f"(db_id {src['db_id']}); is it still ingested? rerun eval/ingest.py")
            result = provider.complete(build_messages(item["question"], contexts))
            latency_ms = round((time.perf_counter() - start) * 1000, 1)
            # CompletionResult carries no usage, so token counts are unavailable: recorded as 0.
            row = {**item, "contexts": contexts, "answer": result.text, "latency_ms": latency_ms,
                   "tokens_in": 0, "tokens_out": 0}
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            print(f"[{n}/{len(items)}] {item['id']} {latency_ms:.0f}ms contexts={len(contexts)}")


if __name__ == "__main__":
    main()
