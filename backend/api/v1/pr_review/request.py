from typing import Optional

from pydantic import BaseModel, Field


class AnalyzePrRequest(BaseModel):
    pr_title: str = Field(min_length=1)
    diff: str = Field(min_length=1)
    pr_id: Optional[str] = None
    pr_description: Optional[str] = None
    source_branch: Optional[str] = None
    target_branch: Optional[str] = None
    team_conventions: Optional[list[str]] = None
    reviewer_notes: Optional[str] = None
    # Passed through by the caller (the frontend, which fetches these from Azure
    # DevOps directly) since this backend never talks to ADO itself - see
    # app.pr_review.service._compute_health_score.
    open_thread_count: int = 0
    reviewer_rejection_count: int = 0
    provider: Optional[str] = None
    model: Optional[str] = None

    model_config = {"from_attributes": True}
