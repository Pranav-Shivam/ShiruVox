import base64

import httpx

from core.config import get_settings

_OCR_PROMPT = (
    "Transcribe this document page completely and exactly as written. Include "
    "all text, mathematical notation (using LaTeX where applicable), and "
    "pseudocode. Describe diagrams and figures in [brackets] at the point they "
    "appear. Ignore watermarks. Output only the transcription, no commentary."
)


class OcrServiceError(Exception):
    """Raised when the self-hosted PaddleOCR-VL service call fails for any
    reason (network, timeout, non-2xx response)."""


class PaddleOcrClient:
    """Thin OpenAI-compatible HTTP client for the self-hosted PaddleOCR-VL-1.6
    vLLM container (see docker-compose.ocr.yml, Task 8). Deliberately
    independent of app.llm.registry -- this is a dedicated OCR engine, not a
    general chat provider, and never goes through session-provider/BYOK
    resolution."""

    def __init__(self, base_url: str | None = None) -> None:
        self._base_url = base_url or get_settings().ocr_service_url
        self._timeout = get_settings().ocr_service_timeout_s

    def transcribe_pages(self, page_images: list[bytes]) -> str:
        """Sends every page as one multi-image chat-completions call (not one
        call per page), matching PaddleOCR-VL's batch design and bounding
        request-count latency on longer documents."""
        content = [{"type": "text", "text": _OCR_PROMPT}]
        for image_bytes in page_images:
            encoded = base64.b64encode(image_bytes).decode("ascii")
            content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}})

        try:
            response = httpx.post(
                f"{self._base_url}/v1/chat/completions",
                json={
                    "model": "PaddlePaddle/PaddleOCR-VL-1.6",
                    "messages": [{"role": "user", "content": content}],
                    "temperature": 0.0,
                },
                timeout=self._timeout,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise OcrServiceError(f"PaddleOCR-VL request failed: {exc}") from exc

        try:
            body = response.json()
            return body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise OcrServiceError("PaddleOCR-VL returned an unexpected response shape.") from exc
