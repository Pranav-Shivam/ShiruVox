from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.system.response import OllamaRecommendationResponse
from app.system.gpu import detect_gpu_vram_mb, recommend_ollama_model
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, ok

router = APIRouter(tags=["System"])
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


@router.get(
    "/ollama-recommendation",
    response_model=ApiResponse[OllamaRecommendationResponse],
    summary="Recommend an Ollama model for this machine",
    description="Advisory only -- checks GPU VRAM via nvidia-smi and suggests a local model tier. Never auto-pulls or auto-selects.",
)
def get_ollama_recommendation(user_id: CurrentUserId):
    vram_mb = detect_gpu_vram_mb()
    model = recommend_ollama_model(vram_mb)
    return ok(OllamaRecommendationResponse(model=model, vram_mb=vram_mb), message="Recommendation computed.")
