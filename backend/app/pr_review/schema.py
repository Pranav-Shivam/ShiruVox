from dataclasses import dataclass, field
from typing import Optional


@dataclass
class PrFinding:
    file: str
    line: Optional[int]
    issue: str
    suggestion: Optional[str] = None


@dataclass
class PrChecklist:
    has_tests: Optional[bool] = None
    has_migration: Optional[bool] = None
    breaking_change: Optional[bool] = None
    doc_updated: Optional[bool] = None
    naming_consistent: Optional[bool] = None
    conventions_followed: Optional[bool] = None


@dataclass
class PrBlastRadius:
    affected_areas: list[str] = field(default_factory=list)
    risk_note: str = ""


@dataclass
class PrEffortEstimate:
    label: str
    minutes_range: str


@dataclass
class PrReviewResult:
    """Mirrors PR_Review_Agent (version_3)'s Claude response JSON shape as
    closely as sensible (classification/summary/risk/effort/walkthrough/
    mustFix/shouldFix/minor/security/checklist/blastRadius/postComment),
    plus two fields the source computed client-side with deterministic JS
    (computePRScore/estimateEffort) that we compute server-side instead:
    health_score and effort_estimate. llm_effort is the source's subjective
    "effort" field from the model; effort_estimate is the deterministic one."""

    classification: str
    summary: str
    risk: str
    llm_effort: str
    walkthrough: str
    must_fix: list[PrFinding]
    should_fix: list[PrFinding]
    minor: list[PrFinding]
    security: list[PrFinding]
    checklist: PrChecklist
    blast_radius: PrBlastRadius
    post_comment: str
    health_score: int
    effort_estimate: PrEffortEstimate
    provider: str
    model: str
