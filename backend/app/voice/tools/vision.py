import base64
from pathlib import Path
from typing import Any

import httpx

from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from core.config import Settings


class VisionTool(Tool):
    name = "analyze_image"
    description = ("Analyze an image or PDF file and answer a question about it "
                    "(describe contents, read text, interpret charts). Provide the local "
                    "file path and the question.")
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Local path to an image or PDF."},
            "question": {"type": "string", "description": "What to find out about it."},
        },
        "required": ["path", "question"],
    }

    def __init__(self, settings: Settings) -> None:
        # Deviation 5: goes straight to Ollama's OpenAI-compatible endpoint,
        # bypassing app.llm entirely — ChatMessage is text-only and cannot
        # represent an image_url content block. This mirrors shiru's own
        # tools/vision.py, which never routed through its LLMClient either.
        self.settings = settings

    def _image_to_data_uri(self, path: Path) -> str:
        data = path.read_bytes()
        ext = path.suffix.lower().lstrip(".") or "png"
        return f"data:image/{ext};base64,{base64.b64encode(data).decode()}"

    def _pdf_first_page_png(self, path: Path) -> str | None:
        try:
            import fitz
            pix = fitz.open(str(path))[0].get_pixmap(dpi=150)
            return f"data:image/png;base64,{base64.b64encode(pix.tobytes('png')).decode()}"
        except Exception:
            return None

    async def run(self, path: str, question: str, **_: Any) -> ToolResult:
        p = Path(path)
        if not p.exists():
            return self._err(f"File not found: {path}")
        data_uri = self._pdf_first_page_png(p) if p.suffix.lower() == ".pdf" else self._image_to_data_uri(p)
        if data_uri is None:
            return self._err("Could not render PDF.")

        body = {
            "model": self.settings.voice_vision_model,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": question},
                {"type": "image_url", "image_url": {"url": data_uri}},
            ]}],
            "stream": False,
        }
        try:
            async with httpx.AsyncClient(base_url=f"{self.settings.ollama_host}/v1", timeout=120) as c:
                resp = await c.post("/chat/completions", json=body)
                resp.raise_for_status()
                answer = resp.json()["choices"][0]["message"]["content"]
        except httpx.HTTPError as e:
            return self._err(f"Vision model error: {e}")
        return self._ok(answer, path=str(p))
