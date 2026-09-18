import re
from typing import Optional

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.pr_review.schema import PrBlastRadius, PrChecklist, PrEffortEstimate, PrFinding, PrReviewResult
from app.voice.json_utils import parse_json_loosely
from core.config import get_settings

_MAX_FILES = 6
_MAX_DIFF_CHARS_PER_FILE = 1800
_NON_CORE_SUFFIXES = (".md", ".json")

_DIFF_GIT_HEADER = re.compile(r"^diff --git a/(?P<a>.+?) b/(?P<b>.+?)\s*$", re.MULTILINE)
_MINUS_PLUS_HEADER = re.compile(r"^--- .*\n\+\+\+ (?:b/)?(?P<path>.+?)\s*$", re.MULTILINE)

_PROMPT_TEMPLATE = (
    "You are a senior software engineer and architect performing a comprehensive pull request review.\n"
    'PR #{pr_id}: "{pr_title}"\n'
    "Description: {pr_description}\n"
    "Reviewer notes: {reviewer_notes}\n"
    "Team conventions:\n{conventions}\n"
    "Branch: {source_branch} -> {target_branch}\n"
    "Total changed files: {file_count}\n"
    "{file_sections}\n"
    "Respond ONLY with a single valid JSON object. No markdown code fences, no preamble, no text "
    "before or after the JSON. Use exactly this shape (use [] or null where you have nothing to "
    "report, but include every key):\n"
    "{{\n"
    '  "classification": "Red|Yellow|Green",\n'
    '  "summary": "2-3 sentence overview",\n'
    '  "risk": "Breaking change|Safe refactor|Logic change|Config change|Unknown",\n'
    '  "effort": "Low|Medium|High",\n'
    '  "walkthrough": "one paragraph describing what changed",\n'
    '  "mustFix": [{{"file": "path", "line": 12, "issue": "...", "suggestion": "..."}}],\n'
    '  "shouldFix": [{{"file": "path", "line": null, "issue": "...", "suggestion": "..."}}],\n'
    '  "minor": [{{"file": "path", "line": null, "issue": "...", "suggestion": "..."}}],\n'
    '  "security": [{{"file": "path", "line": null, "issue": "..."}}],\n'
    '  "checklist": {{"hasTests": true, "hasMigration": false, "breakingChange": false, '
    '"docUpdated": false, "namingConsistent": true, "conventionsFollowed": true}},\n'
    '  "blastRadius": {{"affectedAreas": ["area1"], "riskNote": "..."}},\n'
    "  \"postComment\": \"a short markdown PR comment starting with '## AI Review Summary'\"\n"
    "}}\n"
)


class PrReviewService:
    """Stateless wrapper around the LLM registry: builds the PR_Review_Agent
    (version_3)-style review prompt from a diff/PR context and returns a
    structured review. No repository layer, nothing persisted - same shape
    as app.dictation.service.DictationService's one-shot LLM call, scaled up
    to a richer JSON response. Deliberately tolerant of malformed/partial
    JSON from smaller local models (see _coerce_* helpers): a badly-formatted
    completion degrades to a best-effort response instead of raising, since
    ShiruVox has no server-side structured-output mode to fall back on."""

    def analyze(
        self,
        pr_title: str,
        diff: str,
        pr_id: Optional[str] = None,
        pr_description: Optional[str] = None,
        source_branch: Optional[str] = None,
        target_branch: Optional[str] = None,
        team_conventions: Optional[list[str]] = None,
        reviewer_notes: Optional[str] = None,
        open_thread_count: int = 0,
        reviewer_rejection_count: int = 0,
        provider_name: Optional[str] = None,
        model: Optional[str] = None,
    ) -> PrReviewResult:
        files = _split_diff_by_file(diff)
        prompt = _build_prompt(
            pr_id, pr_title, pr_description, reviewer_notes, team_conventions,
            source_branch, target_branch, files,
        )

        provider_name = provider_name or get_settings().llm_default_provider
        provider = get_provider(provider_name)
        completion = provider.complete([ChatMessage(role="user", content=prompt)], model=model)

        parsed = parse_json_loosely(completion.text) or {}

        core_files = [path for path, _ in files if not _is_non_core(path)]
        has_test_file = any("test" in path.lower() for path, _ in files)
        health_score = _compute_health_score(
            description_present=bool(pr_description and pr_description.strip()),
            core_file_count=len(core_files),
            open_thread_count=open_thread_count,
            reviewer_rejection_count=reviewer_rejection_count,
            has_test_file=has_test_file,
        )
        effort_estimate = _estimate_effort(len(core_files), open_thread_count)

        return PrReviewResult(
            classification=_coerce_str(parsed.get("classification"), "Yellow"),
            summary=_coerce_str(parsed.get("summary"), completion.text.strip()[:500]),
            risk=_coerce_str(parsed.get("risk"), "Unknown"),
            llm_effort=_coerce_str(parsed.get("effort"), "Medium"),
            walkthrough=_coerce_str(parsed.get("walkthrough"), ""),
            must_fix=_coerce_findings(parsed.get("mustFix")),
            should_fix=_coerce_findings(parsed.get("shouldFix")),
            minor=_coerce_findings(parsed.get("minor")),
            security=_coerce_findings(parsed.get("security")),
            checklist=_coerce_checklist(parsed.get("checklist")),
            blast_radius=_coerce_blast_radius(parsed.get("blastRadius")),
            post_comment=_coerce_str(parsed.get("postComment"), ""),
            health_score=health_score,
            effort_estimate=effort_estimate,
            provider=completion.provider,
            model=completion.model,
        )


def _split_diff_by_file(diff: str) -> list[tuple[str, str]]:
    """Splits a unified diff into (file_path, file_diff_text) pairs using
    'diff --git a/X b/Y' headers, falling back to '--- a/X\\n+++ b/X' header
    pairs for plain unified diffs without git headers, and finally to a
    single untouched blob so a review can still run on odd/minimal input."""
    diff = diff or ""

    matches = list(_DIFF_GIT_HEADER.finditer(diff))
    if matches:
        files = []
        for i, m in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(diff)
            path = (m.group("b") or m.group("a")).strip()
            files.append((path, diff[m.start():end]))
        return files

    matches = [m for m in _MINUS_PLUS_HEADER.finditer(diff) if m.group("path").strip() != "/dev/null"]
    if matches:
        files = []
        for i, m in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(diff)
            files.append((m.group("path").strip(), diff[m.start():end]))
        return files

    return [("(diff)", diff)] if diff.strip() else []


def _is_non_core(path: str) -> bool:
    p = path.lower()
    return "test" in p or p.endswith(_NON_CORE_SUFFIXES)


def _build_prompt(pr_id, pr_title, pr_description, reviewer_notes, team_conventions,
                   source_branch, target_branch, files) -> str:
    conventions = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(team_conventions or [])) or "(none provided)"
    prioritized = sorted(files, key=lambda f: _is_non_core(f[0]))[:_MAX_FILES]
    sections = "\n".join(
        f"--- {path} ---\n{file_diff[:_MAX_DIFF_CHARS_PER_FILE]}" for path, file_diff in prioritized
    ) or "(no diff content provided)"

    return _PROMPT_TEMPLATE.format(
        pr_id=pr_id or "N/A",
        pr_title=pr_title,
        pr_description=pr_description or "(none provided)",
        reviewer_notes=reviewer_notes or "(none)",
        conventions=conventions,
        source_branch=source_branch or "?",
        target_branch=target_branch or "?",
        file_count=len(files),
        file_sections=sections,
    )


def _coerce_str(value: object, default: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return default


def _coerce_findings(raw: object) -> list[PrFinding]:
    if not isinstance(raw, list):
        return []
    findings = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        file = str(item.get("file") or "").strip()
        issue = str(item.get("issue") or "").strip()
        if not file or not issue:
            continue
        line = item.get("line")
        line = int(line) if isinstance(line, (int, float)) and not isinstance(line, bool) else None
        suggestion = item.get("suggestion")
        findings.append(PrFinding(
            file=file, line=line, issue=issue,
            suggestion=suggestion.strip() if isinstance(suggestion, str) and suggestion.strip() else None,
        ))
    return findings


def _coerce_checklist(raw: object) -> PrChecklist:
    if not isinstance(raw, dict):
        return PrChecklist()

    def _bool_or_none(value):
        return value if isinstance(value, bool) else None

    return PrChecklist(
        has_tests=_bool_or_none(raw.get("hasTests")),
        has_migration=_bool_or_none(raw.get("hasMigration")),
        breaking_change=_bool_or_none(raw.get("breakingChange")),
        doc_updated=_bool_or_none(raw.get("docUpdated")),
        naming_consistent=_bool_or_none(raw.get("namingConsistent")),
        conventions_followed=_bool_or_none(raw.get("conventionsFollowed")),
    )


def _coerce_blast_radius(raw: object) -> PrBlastRadius:
    if not isinstance(raw, dict):
        return PrBlastRadius()
    areas = raw.get("affectedAreas")
    areas = [str(a) for a in areas if isinstance(a, (str, int, float))] if isinstance(areas, list) else []
    note = raw.get("riskNote")
    return PrBlastRadius(affected_areas=areas, risk_note=note.strip() if isinstance(note, str) else "")


def _compute_health_score(
    description_present: bool, core_file_count: int, open_thread_count: int,
    reviewer_rejection_count: int, has_test_file: bool,
) -> int:
    """Adapted from PR_Review_Agent's computePRScore(). The source computed this
    client-side from live ADO data (open comment threads, reviewer votes) that
    this backend never fetches (ADO calls stay client-side per the privacy
    model) - open_thread_count/reviewer_rejection_count are passed through by
    the caller (who does have that ADO data) instead."""
    score = 100
    score -= min(open_thread_count * 7, 35)
    if core_file_count > 15:
        score -= 20
    elif core_file_count > 8:
        score -= 10
    if not description_present:
        score -= 10
    score -= reviewer_rejection_count * 12
    if has_test_file:
        score = min(100, score + 5)
    return max(0, min(100, score))


def _estimate_effort(core_file_count: int, open_thread_count: int) -> PrEffortEstimate:
    """Adapted from PR_Review_Agent's estimateEffort() - same thresholds/labels."""
    score = core_file_count * 2.5 + open_thread_count * 3
    if score <= 10:
        return PrEffortEstimate(label="Low", minutes_range="5-15 min")
    if score <= 30:
        return PrEffortEstimate(label="Medium", minutes_range="15-45 min")
    return PrEffortEstimate(label="High", minutes_range="45+ min")
