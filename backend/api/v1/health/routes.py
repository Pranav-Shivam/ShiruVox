from fastapi import APIRouter

from api.v1.health.response import HealthResponse
from core.utils.api_status_mapping import ApiResponse, ok

router = APIRouter(tags=["Health"])


@router.get(
    "",
    response_model=ApiResponse[HealthResponse],
    summary="Health check",
    description="Returns service status. Used by deploy/monitoring checks and local smoke tests.",
)
def get_health():
    return ok(HealthResponse(status="ok"), message="Service healthy.")
