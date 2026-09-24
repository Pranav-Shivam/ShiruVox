"""Schema and integrity checks for eval/datasets/eval_v1.jsonl.

Run from repo root: python -m pytest eval/tests -q
"""
import hashlib
import json
from pathlib import Path

import pytest

EVAL = Path(__file__).resolve().parent.parent
DATASET = EVAL / "datasets" / "eval_v1.jsonl"
CORPUS = EVAL / "corpus"

REQUIRED = {
    "id": str, "question": str, "ground_truth": str, "source_type": str, "source_id": str,
    "surface": str, "difficulty": str, "answerable": bool, "multi_chunk": bool,
}
SURFACES = {"document_chat", "youtube_chat", "study"}
DIFFICULTIES = {"easy", "medium", "hard", "unanswerable"}
SOURCE_TYPES = {"document", "video"}


@pytest.fixture(scope="module")
def items() -> list[dict]:
    return [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.fixture(scope="module")
def manifest() -> dict:
    return json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))["sources"]


def test_dataset_size_and_ids(items):
    assert 100 <= len(items) <= 160
    ids = [i["id"] for i in items]
    assert len(ids) == len(set(ids)), "duplicate ids"


def test_dataset_hash_recorded(items):
    recorded = (EVAL / "datasets" / "eval_v1.sha256").read_text(encoding="utf-8").split()[0]
    assert hashlib.sha256(DATASET.read_bytes()).hexdigest() == recorded, "rerun eval/datasets/build_dataset.py"


def test_fields_and_enums(items):
    for item in items:
        for key, typ in REQUIRED.items():
            assert isinstance(item.get(key), typ), f"{item.get('id')}: bad/missing {key}"
        assert item["question"].strip() and item["ground_truth"].strip(), item["id"]
        assert item["source_type"] in SOURCE_TYPES, item["id"]
        assert item["surface"] in SURFACES, item["id"]
        assert item["difficulty"] in DIFFICULTIES, item["id"]
        assert not (item["surface"] == "youtube_chat") ^ (item["source_type"] == "video"), item["id"]


def test_answerable_consistency(items):
    for item in items:
        unanswerable = item["difficulty"] == "unanswerable"
        assert item["answerable"] is (not unanswerable), item["id"]
        assert item["ground_truth"].startswith("NOT ANSWERABLE") is unanswerable, item["id"]
        if unanswerable:
            assert item["surface"] != "study", item["id"]


def test_every_source_exists(items, manifest):
    for item in items:
        meta = manifest.get(item["source_id"])
        assert meta is not None, f"{item['id']}: unknown source {item['source_id']}"
        assert meta["source_type"] == item["source_type"], item["id"]
        if meta["source_type"] == "document":
            assert (CORPUS / meta["file"]).is_file(), meta["file"]
        else:
            assert (CORPUS / "transcripts" / f"{item['source_id']}.json").is_file()


def test_evidence_locations(items, manifest):
    for item in items:
        evidence = item.get("evidence_pages") if item["source_type"] == "document" else item.get("evidence_seconds")
        assert isinstance(evidence, list), item["id"]
        assert bool(evidence) is item["answerable"], f"{item['id']}: evidence must be empty iff unanswerable"
        if item["source_type"] == "document":
            pages = manifest[item["source_id"]]["pages"]
            assert all(isinstance(p, int) and 1 <= p <= pages for p in evidence), item["id"]
            assert evidence == sorted(set(evidence)), item["id"]
        if item["multi_chunk"]:
            assert len(evidence) >= 2 or item["source_type"] == "video", f"{item['id']}: multi_chunk needs >=2 pages"


def test_study_items_point_at_named_page(items):
    for item in items:
        if item["surface"] == "study":
            assert f"page {item['evidence_pages'][0]}" in item["question"].lower(), item["id"]
            assert len(item["evidence_pages"]) == 1, item["id"]


def test_dataset_mix(items):
    by_surface = {s: sum(i["surface"] == s for i in items) for s in SURFACES}
    assert by_surface["document_chat"] >= 60
    assert by_surface["study"] >= 8
    assert sum(i["difficulty"] == "unanswerable" for i in items) >= 8
    assert sum(i["multi_chunk"] for i in items) >= 8


def test_corpus_pdfs_match_page_files(manifest):
    pymupdf = pytest.importorskip("pymupdf")
    for slug, meta in manifest.items():
        if meta["source_type"] != "document":
            continue
        pages = json.loads((CORPUS / "pages" / f"{slug}.json").read_text(encoding="utf-8"))
        assert len(pages) == meta["pages"]
        doc = pymupdf.open(CORPUS / meta["file"])
        assert len(doc) == meta["pages"]
        for expected, page in zip(pages, doc):
            got = " ".join(page.get_text().split())
            want = " ".join(expected["text"].split())
            assert got == want, f"{slug} page {expected['page']} text mismatch"
