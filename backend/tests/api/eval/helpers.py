import copy
import json
from pathlib import Path

RUN_SCHEMA_PATH = Path(__file__).resolve().parents[4] / "eval" / "results" / "run.schema.json"

_SCORES = {"faithfulness": 0.9, "context_precision": 0.8, "context_recall": 0.7, "answer_relevancy": 0.6}

_MINIMAL_RUN = {
    "schema_version": 1,
    "run_id": "run-a",
    "created_at": "2026-01-01T00:00:00Z",
    "git_sha": "abc1234",
    "dataset": {"path": "eval/dataset/v1.json", "sha256": "0" * 64, "n_items": 1},
    "config": {
        "name": "baseline",
        "mode": "hybrid",
        "use_hyde": False,
        "rrf_k": 60,
        "overfetch": None,
        "n_results": 5,
        "generation_model": "gen-model",
    },
    "judge": {"model": "judge-model", "method": "rubric", "rubric_version": "v1"},
    "metrics": {"aggregate": _SCORES, "by_surface": {"document_chat": _SCORES}},
    "latency": {"mean_ms": 100.0, "p50_ms": 90.0, "p95_ms": 200.0},
    "cost": {"generation_tokens_in": 10, "generation_tokens_out": 5, "judge_calls": 1},
    "samples": [
        {
            "id": "q1",
            "surface": "document_chat",
            "source_type": "document",
            "source_id": "doc1",
            "difficulty": "easy",
            "question": "Q?",
            "ground_truth": "A.",
            "contexts": ["ctx"],
            "answer": "A.",
            "scores": _SCORES,
            "latency_ms": 100.0,
        }
    ],
}


def make_run(run_id: str = "run-a", **overrides) -> dict:
    """Minimal run dict valid against eval/results/run.schema.json. Top-level keys can be overridden."""
    run = copy.deepcopy(_MINIMAL_RUN)
    run["run_id"] = run_id
    run.update(overrides)
    return run


def write_run(directory: Path, run: dict) -> Path:
    path = directory / f"{run['run_id']}.json"
    path.write_text(json.dumps(run), encoding="utf-8")
    return path


def validate_against_schema(run: dict) -> None:
    import jsonschema

    jsonschema.validate(run, json.loads(RUN_SCHEMA_PATH.read_text(encoding="utf-8")))
