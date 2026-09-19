from pathlib import Path
from typing import Any

from app.llm.base import ChatMessage, LLMError
from app.llm.registry import get_provider
from app.voice.types import ToolResult
from app.voice.tools.base import Tool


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

    def _pdf_first_page_png(self, path: Path) -> bytes | None:
        try:
            import fitz
            pix = fitz.open(str(path))[0].get_pixmap(dpi=150)
            return pix.tobytes("png")
        except Exception:
            return None

    async def run(self, path: str, question: str, **_: Any) -> ToolResult:
        p = Path(path)
        if not p.exists():
            return self._err(f"File not found: {path}")
        image_bytes = self._pdf_first_page_png(p) if p.suffix.lower() == ".pdf" else p.read_bytes()
        if image_bytes is None:
            return self._err("Could not render PDF.")

        message = ChatMessage(role="user", content=question, image=image_bytes)
        try:
            result = get_provider("openai").complete([message])
        except LLMError as e:
            return self._err(f"Vision model error: {e}")
        return self._ok(result.text, path=str(p))
