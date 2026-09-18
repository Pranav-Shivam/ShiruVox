from typing import Literal

import httpx

from app.system.gpu import detect_gpu_vram_mb
from core.config import get_settings


def _is_ocr_service_reachable() -> bool:
    try:
        response = httpx.get(f"{get_settings().ocr_service_url}/v1/models", timeout=2.0)
        return response.status_code == 200
    except httpx.HTTPError:
        return False


def select_ocr_engine() -> Literal["paddleocr_vl", "vision_llm"]:
    """Decided once per document at ingestion start (see documents/service.py's
    _process_and_index). GPU present and the local vLLM container reachable ->
    self-hosted PaddleOCR-VL; otherwise -> the session-provider vision LLM
    fallback. Never re-checked mid-document."""
    if detect_gpu_vram_mb() is None:
        return "vision_llm"
    if not _is_ocr_service_reachable():
        return "vision_llm"
    return "paddleocr_vl"
