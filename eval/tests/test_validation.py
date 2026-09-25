"""Tests for the judge-validation tooling (eval/validation)."""
import sys
from pathlib import Path

EVAL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(EVAL / "validation"))
import agreement  # noqa: E402
import make_sheet  # noqa: E402


def _sample(id_, surface, gt="gt"):
    return {"id": id_, "surface": surface, "ground_truth": gt}


def test_agreement_perfect_and_disagreeing():
    perfect = agreement.agreement([(0.0, 0.0), (0.5, 0.5), (1.0, 1.0)])
    assert perfect == {"n": 3, "pearson": 1.0, "mean_abs_diff": 0.0, "within_0.25": 1.0}
    off = agreement.agreement([(0.0, 1.0), (1.0, 0.0), (0.5, 0.5)])
    assert off["within_0.25"] == round(1 / 3, 3) and off["pearson"] < 0


def test_agreement_too_few_or_constant_has_no_pearson():
    assert agreement.agreement([(1.0, 1.0), (1.0, 1.0), (1.0, 1.0)])["pearson"] is None
    assert agreement.agreement([(1.0, 0.5)])["pearson"] is None


def test_collect_skips_blank_labels_and_null_judge_scores():
    samples = {"a": {"scores": {"faithfulness": 1.0, "context_precision": 0.5, "context_recall": None, "answer_relevancy": 0.9}}}
    labels = [{"id": "a", "human_faithfulness": "1", "human_context_precision": "", "human_context_recall": "0.5",
               "human_answer_relevancy": "1"}]
    got = agreement.collect(labels, samples)
    assert got["faithfulness"] == [(1.0, 1.0)]
    assert got["context_precision"] == [] and got["context_recall"] == []
    assert got["answer_relevancy"] == [(1.0, 0.9)]


def test_pick_is_deterministic_stratified_and_includes_unanswerable():
    samples = ([_sample(f"d{i}", "document_chat") for i in range(40)]
               + [_sample(f"u{i}", "document_chat", "NOT ANSWERABLE: x") for i in range(5)]
               + [_sample(f"y{i}", "youtube_chat") for i in range(20)]
               + [_sample(f"s{i}", "study") for i in range(9)])
    a = make_sheet.pick(samples, 40, seed=1)
    assert [s["id"] for s in a] == [s["id"] for s in make_sheet.pick(samples, 40, seed=1)]
    assert len({s["id"] for s in a}) == len(a)
    assert {s["surface"] for s in a} == {"document_chat", "youtube_chat", "study"}
    assert any(s["ground_truth"].startswith("NOT ANSWERABLE") for s in a)
