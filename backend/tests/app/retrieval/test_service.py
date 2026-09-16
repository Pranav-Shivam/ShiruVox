from app.retrieval.service import _rrf_merge


def test_rrf_merge_prefers_ids_ranked_high_in_both_lists():
    vector_ranked = ["a", "b", "c"]
    keyword_ranked = ["b", "a", "c"]

    merged = _rrf_merge(vector_ranked, keyword_ranked)

    assert merged[0] in ("a", "b")
    assert set(merged) == {"a", "b", "c"}


def test_rrf_merge_handles_empty_list():
    assert _rrf_merge(["a", "b"], []) == ["a", "b"]
    assert _rrf_merge([], []) == []
