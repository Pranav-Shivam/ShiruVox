from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.pr_review.request import AnalyzePrRequest
from api.v1.pr_review.response import (
    PrBlastRadiusResponse,
    PrChecklistResponse,
    PrEffortEstimateResponse,
    PrFindingResponse,
    PrReviewResponse,
)
from app.llm.base import LLMError
from app.llm.registry import resolve_provider_name
from app.pr_review.schema import PrFinding
from app.pr_review.service import PrReviewService
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, bad_request, ok

router = APIRouter(tags=["PR Review"])
_service = PrReviewService()
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


def _finding_response(finding: PrFinding) -> PrFindingResponse:
    return PrFindingResponse(file=finding.file, line=finding.line, issue=finding.issue, suggestion=finding.suggestion)


@router.post(
    "/analyze",
    response_model=ApiResponse[PrReviewResponse],
    summary="Run an AI review over a pull request diff",
    description=(
        "Takes a PR's title/description/unified diff (fetched client-side straight from Azure "
        "DevOps - the PAT never reaches this backend) and returns a severity-bucketed AI review, "
        "a deterministic PR health score, and an effort estimate, generated via app.llm's "
        "multi-provider abstraction. Stateless: no ownership check, nothing persisted."
    ),
)
def analyze(payload: AnalyzePrRequest, user_id: CurrentUserId):
    try:
        provider_name = resolve_provider_name(payload.provider)
        result = _service.analyze(
            pr_title=payload.pr_title,
            diff=payload.diff,
            pr_id=payload.pr_id,
            pr_description=payload.pr_description,
            source_branch=payload.source_branch,
            target_branch=payload.target_branch,
            team_conventions=payload.team_conventions,
            reviewer_notes=payload.reviewer_notes,
            open_thread_count=payload.open_thread_count,
            reviewer_rejection_count=payload.reviewer_rejection_count,
            provider_name=provider_name,
            model=payload.model,
        )
    except LLMError as exc:
        raise bad_request(str(exc))

    response = PrReviewResponse(
        classification=result.classification,
        summary=result.summary,
        risk=result.risk,
        llm_effort=result.llm_effort,
        walkthrough=result.walkthrough,
        must_fix=[_finding_response(f) for f in result.must_fix],
        should_fix=[_finding_response(f) for f in result.should_fix],
        minor=[_finding_response(f) for f in result.minor],
        security=[_finding_response(f) for f in result.security],
        checklist=PrChecklistResponse(
            has_tests=result.checklist.has_tests,
            has_migration=result.checklist.has_migration,
            breaking_change=result.checklist.breaking_change,
            doc_updated=result.checklist.doc_updated,
            naming_consistent=result.checklist.naming_consistent,
            conventions_followed=result.checklist.conventions_followed,
        ),
        blast_radius=PrBlastRadiusResponse(
            affected_areas=result.blast_radius.affected_areas,
            risk_note=result.blast_radius.risk_note,
        ),
        post_comment=result.post_comment,
        health_score=result.health_score,
        effort_estimate=PrEffortEstimateResponse(
            label=result.effort_estimate.label,
            minutes_range=result.effort_estimate.minutes_range,
        ),
        provider=result.provider,
        model=result.model,
    )
    return ok(response, message="PR review generated.")
