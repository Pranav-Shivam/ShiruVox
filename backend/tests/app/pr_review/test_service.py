# backend/tests/app/pr_review/test_service.py
from app.pr_review.service import PrReviewService, _split_diff_by_file

_SAMPLE_DIFF = (
    "diff --git a/app/math_utils.py b/app/math_utils.py\n"
    "--- a/app/math_utils.py\n"
    "+++ b/app/math_utils.py\n"
    "@@ -1,5 +1,6 @@\n"
    " def add(a, b):\n"
    "-    return a + b\n"
    "+    result = a + b\n"
    "+    return result\n"
    " \n"
    " def divide(a, b):\n"
    "-    return a / b\n"
    "+    # BUG: no zero check\n"
    "+    return a / b\n"
)


def test_split_diff_by_file_extracts_path_and_body():
    files = _split_diff_by_file(_SAMPLE_DIFF)

    assert len(files) == 1
    path, body = files[0]
    assert path == "app/math_utils.py"
    assert "def divide" in body


def test_split_diff_by_file_handles_empty_and_plain_diffs():
    assert _split_diff_by_file("") == []

    plain = "--- a/foo.py\n+++ b/foo.py\n@@ -1 +1 @@\n-x\n+y\n"
    files = _split_diff_by_file(plain)
    assert files == [("foo.py", plain)]


def test_analyze_returns_well_formed_review_via_ollama():
    """Real test against a real configured provider - no mocking. Ollama is
    the project's guaranteed-available local provider (see
    tests/app/dictation/test_service.py for the same pattern), so the
    provider is pinned explicitly rather than relying on LLM_DEFAULT_PROVIDER
    (which defaults to "openai" and has no API key configured in dev/test).

    Smaller local models don't reliably emit strict JSON, so this asserts on
    the service's *guaranteed* structural contract (types, deterministic
    health score/effort fields) rather than on specific LLM-authored content -
    app.pr_review.service's _coerce_* helpers are what make that contract
    hold even when the raw completion is malformed."""
    service = PrReviewService()

    result = service.analyze(
        pr_title="Fix divide-by-zero and simplify add()",
        diff=_SAMPLE_DIFF,
        pr_id="42",
        pr_description="Small bugfix PR.",
        source_branch="feature/fix-math",
        target_branch="main",
        team_conventions=["Always add a test for bug fixes."],
        provider_name="ollama",
    )

    assert result.provider == "ollama"
    assert result.model
    assert isinstance(result.classification, str) and result.classification.strip() != ""
    assert isinstance(result.summary, str) and result.summary.strip() != ""
    assert isinstance(result.must_fix, list)
    assert isinstance(result.should_fix, list)
    assert isinstance(result.minor, list)
    assert isinstance(result.security, list)
    for bucket in (result.must_fix, result.should_fix, result.minor, result.security):
        for finding in bucket:
            assert isinstance(finding.file, str) and finding.file
            assert isinstance(finding.issue, str) and finding.issue
            assert finding.line is None or isinstance(finding.line, int)

    # Deterministic fields don't depend on the LLM at all.
    assert 0 <= result.health_score <= 100
    assert result.effort_estimate.label in {"Low", "Medium", "High"}
    assert result.effort_estimate.minutes_range
