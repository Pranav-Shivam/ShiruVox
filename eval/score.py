"""Aggregate judge score files into eval/results/<run_id>.json (see results/run.schema.json).

    python eval/score.py --run-id ID [--judge-model NAME]

Reads eval/results/.work/<run_id>/{meta.json,generated.jsonl,scores/*.jsonl}. Judge rows are
{id, faithfulness, context_precision, context_recall, answer_relevancy}, floats in [0, 1] or null.
Every generated item must have a score row. Study items never carry recall or relevancy.
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
METRICS = ("faithfulness", "context_precision", "context_recall", "answer_relevancy")
STUDY_NULL = ("context_recall", "answer_relevancy")
VIDEO_CONTEXT_CHARS = 200  # committed results keep only an excerpt of third-party transcript text
SAMPLE_FIELDS = ("id", "surface", "source_type", "source_id", "difficulty", "question", "ground_truth")


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def load_scores(scores_dir: Path) -> tuple[dict[str, dict], int]:
    files = sorted(scores_dir.glob("*.jsonl"))
    rows: dict[str, dict] = {}
    for f in files:
        for row in _read_jsonl(f):
            rows[row["id"]] = row
    return rows, len(files)


def _clean(row: dict, surface: str) -> dict:
    scores = {}
    for m in METRICS:
        v = row.get(m)
        if v is not None and not (isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1):
            raise ValueError(f"{row['id']}: {m}={v!r} not in [0, 1] or null")
        scores[m] = None if surface == "study" and m in STUDY_NULL else v
    return scores


def mean_ignoring_null(values: list) -> float | None:
    vals = [v for v in values if v is not None]
    return round(statistics.fmean(vals), 4) if vals else None


def aggregate(samples: list[dict]) -> dict:
    return {m: mean_ignoring_null([s["scores"][m] for s in samples]) for m in METRICS}


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    pos = (len(ordered) - 1) * pct / 100
    lo, hi = int(pos), min(int(pos) + 1, len(ordered) - 1)
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo), 1)


def build_result(meta: dict, generated: list[dict], score_rows: dict[str, dict], n_score_files: int,
                 judge_model: str) -> dict:
    missing = [g["id"] for g in generated if g["id"] not in score_rows]
    if missing:
        raise ValueError(f"missing score rows for {len(missing)} items: {missing}")
    samples = []
    for g in generated:
        contexts = g["contexts"]
        if g["source_type"] == "video":
            contexts = [c if len(c) <= VIDEO_CONTEXT_CHARS else c[:VIDEO_CONTEXT_CHARS] + "..." for c in contexts]
        samples.append({
            **{k: g[k] for k in SAMPLE_FIELDS}, "contexts": contexts, "answer": g["answer"],
            "scores": _clean(score_rows[g["id"]], g["surface"]), "latency_ms": g["latency_ms"],
        })
    latencies = [s["latency_ms"] for s in samples]
    surfaces = sorted({s["surface"] for s in samples})
    return {
        "schema_version": 1,
        "run_id": meta["run_id"],
        "created_at": meta["created_at"],
        "git_sha": meta["git_sha"],
        "dataset": {**meta["dataset"], "n_items": len(samples)},
        "config": {**meta["config"], "generation_model": meta["generation_model"]},
        "judge": {"model": judge_model, "method": "claude-agent-batches", "rubric_version": "v1"},
        "metrics": {
            "aggregate": aggregate(samples),
            "by_surface": {s: aggregate([x for x in samples if x["surface"] == s]) for s in surfaces},
        },
        "latency": {"mean_ms": round(statistics.fmean(latencies), 1), "p50_ms": percentile(latencies, 50),
                    "p95_ms": percentile(latencies, 95)},
        "cost": {"generation_tokens_in": sum(g.get("tokens_in", 0) for g in generated),
                 "generation_tokens_out": sum(g.get("tokens_out", 0) for g in generated),
                 "judge_calls": n_score_files},
        "samples": samples,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--judge-model", default="claude")
    args = parser.parse_args()

    work = RESULTS / ".work" / args.run_id
    meta = json.loads((work / "meta.json").read_text(encoding="utf-8"))
    generated = _read_jsonl(work / "generated.jsonl")
    score_rows, n_files = load_scores(work / "scores")
    try:
        result = build_result(meta, generated, score_rows, n_files, args.judge_model)
    except ValueError as exc:
        sys.exit(f"error: {exc}")
    out = RESULTS / f"{args.run_id}.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
