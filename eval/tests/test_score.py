"""Tests for eval/score.py aggregation against results/run.schema.json.

Run from repo root: python -m pytest eval/tests -q
"""
import json
import sys
from pathlib import Path

import jsonschema
import pytest

EVAL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(EVAL))
import score  # noqa: E402

SCHEMA = json.loads((EVAL / "results" / "run.schema.json").read_text(encoding="utf-8"))

META = {
    "run_id": "t1", "created_at": "2026-01-01T00:00:00+00:00", "git_sha": "abc123",
    "dataset": {"path": "eval/datasets/x.jsonl", "sha256": "0" * 64, "n_items": 3},
    "config": {"name": "baseline", "mode": "hybrid", "use_hyde": True, "rrf_k": 60, "overfetch": None,
               "n_results": 5},
    "generation_model": "openai:gpt-test",
}


def _gen(id_, surface, latency):
    return {"id": id_, "surface": surface, "source_type": "document", "source_id": "s", "difficulty": "easy",
            "question": "q", "ground_truth": "gt", "answerable": True, "contexts": ["c1"], "answer": "a",
            "latency_ms": latency, "tokens_in": 10, "tokens_out": 5}


GENERATED = [_gen("a", "document_chat", 100.0), _gen("b", "document_chat", 300.0), _gen("c", "study", 200.0)]


def _row(id_, f, p, r, a):
    return {"id": id_, "faithfulness": f, "context_precision": p, "context_recall": r, "answer_relevancy": a}


def test_result_validates_and_aggregates(tmp_path):
    (tmp_path / "s.jsonl").write_text("\n".join(json.dumps(r) for r in [
        _row("a", 1.0, 0.5, 1.0, 0.8), _row("b", 0.5, None, 0.0, 1.0),
        _row("c", 0.9, 0.7, 0.9, 0.9),  # study: recall/relevancy must be dropped
    ]), encoding="utf-8")
    rows, n_files = score.load_scores(tmp_path)
    result = score.build_result(META, GENERATED, rows, n_files, "claude-x")
    jsonschema.validate(result, SCHEMA)

    agg = result["metrics"]["aggregate"]
    assert agg["faithfulness"] == pytest.approx(0.8, abs=1e-3)
    assert agg["context_precision"] == pytest.approx(0.6, abs=1e-3)  # null ignored: (0.5+0.7)/2
    assert agg["context_recall"] == pytest.approx(0.5, abs=1e-3)      # study excluded: (1.0+0.0)/2
    study = result["metrics"]["by_surface"]["study"]
    assert study["context_recall"] is None and study["answer_relevancy"] is None
    assert result["latency"] == {"mean_ms": 200.0, "p50_ms": 200.0, "p95_ms": 290.0}
    assert result["cost"] == {"generation_tokens_in": 30, "generation_tokens_out": 15, "judge_calls": 1}
    assert result["judge"]["method"] == "claude-agent-batches"


def test_all_null_metric_aggregates_to_null():
    rows = {i: _row(i, 1.0, None, None, None) for i in "abc"}
    result = score.build_result(META, GENERATED, rows, 1, "m")
    jsonschema.validate(result, SCHEMA)
    assert result["metrics"]["aggregate"]["context_precision"] is None


def test_missing_score_rows_error_lists_ids():
    rows = {"a": _row("a", 1, 1, 1, 1)}
    with pytest.raises(ValueError, match=r"\['b', 'c'\]"):
        score.build_result(META, GENERATED, rows, 1, "m")


def test_out_of_range_score_rejected():
    rows = {i: _row(i, 1.0, 1.0, 1.0, 1.0) for i in "abc"}
    rows["a"]["faithfulness"] = 1.5
    with pytest.raises(ValueError, match="faithfulness"):
        score.build_result(META, GENERATED, rows, 1, "m")


def test_video_contexts_truncated_document_contexts_kept():
    long_ctx = "x" * 500
    video = {**_gen("v", "youtube_chat", 100.0), "source_type": "video", "contexts": [long_ctx, "short"]}
    doc = {**_gen("d", "document_chat", 100.0), "contexts": [long_ctx]}
    rows = {"v": _row("v", 1.0, 1.0, 1.0, 1.0), "d": _row("d", 1.0, 1.0, 1.0, 1.0)}
    result = score.build_result(META, [video, doc], rows, 1, "claude-x")
    by_id = {s["id"]: s for s in result["samples"]}
    assert by_id["v"]["contexts"] == ["x" * score.VIDEO_CONTEXT_CHARS + "...", "short"]
    assert by_id["d"]["contexts"] == [long_ctx]
