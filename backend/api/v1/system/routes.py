from fastapi import APIRouter

from api.v1.system.response import OllamaRecommendationResponse
from app.system.gpu import detect_gpu_vram_mb, recommend_ollama_model
from core.utils.api_status_mapping import ApiResponse, ok

router = APIRouter(tags=["System"])


@router.get(
    "/ollama-recommendation",
    response_model=ApiResponse[OllamaRecommendationResponse],
    summary="Recommend an Ollama model for this machine",
    description="Advisory only -- checks GPU VRAM via nvidia-smi and suggests a local model tier. Never auto-pulls or auto-selects. "
    "Public/unauthenticated: shown on the pre-login screen, returns no user-specific or sensitive data.",
)
def get_ollama_recommendation():
    vram_mb = detect_gpu_vram_mb()
    model = recommend_ollama_model(vram_mb)
    return ok(OllamaRecommendationResponse(model=model, vram_mb=vram_mb), message="Recommendation computed.")
