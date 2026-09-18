from typing import Optional

from pydantic import BaseModel


class PrFindingResponse(BaseModel):
    file: str
    line: Optional[int] = None
    issue: str
    suggestion: Optional[str] = None

    model_config = {"from_attributes": True}


class PrChecklistResponse(BaseModel):
    has_tests: Optional[bool] = None
    has_migration: Optional[bool] = None
    breaking_change: Optional[bool] = None
    doc_updated: Optional[bool] = None
    naming_consistent: Optional[bool] = None
    conventions_followed: Optional[bool] = None

    model_config = {"from_attributes": True}


class PrBlastRadiusResponse(BaseModel):
    affected_areas: list[str] = []
    risk_note: str = ""

    model_config = {"from_attributes": True}


class PrEffortEstimateResponse(BaseModel):
    label: str
    minutes_range: str

    model_config = {"from_attributes": True}


class PrReviewResponse(BaseModel):
    classification: str
    summary: str
    risk: str
    llm_effort: str
    walkthrough: str
    must_fix: list[PrFindingResponse]
    should_fix: list[PrFindingResponse]
    minor: list[PrFindingResponse]
    security: list[PrFindingResponse]
    checklist: PrChecklistResponse
    blast_radius: PrBlastRadiusResponse
    post_comment: str
    health_score: int
    effort_estimate: PrEffortEstimateResponse
    provider: str
    model: str

    model_config = {"from_attributes": True}
