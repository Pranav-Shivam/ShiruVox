from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.eval.response import RunResponse, RunSummaryResponse
from app.eval.repository import EvalRunRepository
from core.config import get_settings
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, not_found, ok

router = APIRouter(tags=["Eval"])
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


def get_eval_repository() -> EvalRunRepository:
    return EvalRunRepository(get_settings().eval_results_dir)


EvalRepo = Annotated[EvalRunRepository, Depends(get_eval_repository)]


@router.get(
    "/runs",
    response_model=ApiResponse[list[RunSummaryResponse]],
    summary="List eval runs",
    description="Summaries of RAG eval runs (no samples), newest first.",
)
def list_runs(repo: EvalRepo, _user_id: CurrentUserId):
    return ok([RunSummaryResponse.from_run(r) for r in repo.list_runs()], message="Eval runs retrieved.")


@router.get(
    "/runs/{run_id}",
    response_model=ApiResponse[RunResponse],
    summary="Get an eval run",
    description="Full eval run including per-sample results. 404 for unknown or malformed run ids.",
)
def get_run(run_id: str, repo: EvalRepo, _user_id: CurrentUserId):
    run = repo.get_run(run_id)
    if run is None:
        raise not_found("Eval run not found.")
    return ok(run, message="Eval run retrieved.")
