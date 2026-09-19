from typing import Literal


def select_ocr_engine() -> Literal["vision_llm"]:
    """Image-only-page transcription always goes through the session/default
    LLM provider's vision call (OpenAI). The self-hosted PaddleOCR-VL path
    (app.ocr.client.PaddleOcrClient) is kept in the codebase but intentionally
    never selected -- it added a second, GPU-dependent failure surface with no
    benefit now that the pipeline is OpenAI-only."""
    return "vision_llm"
