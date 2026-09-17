from pathlib import Path
from typing import Any

from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from app.vectorstore.store import VectorStore
from core.logging import get_logger

log = get_logger(__name__)

TEXT_EXT = {".txt", ".md", ".py", ".js", ".ts", ".json", ".csv", ".html", ".yaml", ".yml"}


def _chunk(text: str, size: int = 800, overlap: int = 120) -> list[str]:
    words = text.split()
    chunks, i = [], 0
    while i < len(words):
        chunks.append(" ".join(words[i:i + size]))
        i += size - overlap
    return chunks or [text]


class FileSearchTool(Tool):
    name = "file_search"
    description = ("Search the user's local files (documents, notes, code) for relevant "
                    "content. Call with reindex=true if files were recently added.")
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "What to look for."},
            "reindex": {"type": "boolean", "description": "Re-scan the files directory before searching."},
        },
        "required": ["query"],
    }

    def __init__(self, user_id: str, files_root: str) -> None:
        self.user_id = user_id
        self.files_root = Path(files_root)
        self._vector_store = VectorStore(source_id=f"voice_files_{user_id}")

    def _read(self, path: Path) -> str:
        if path.suffix.lower() == ".pdf":
            try:
                import fitz
                return "\n".join(p.get_text() for p in fitz.open(str(path)))
            except Exception as e:
                log.warning(f"PDF read failed for {path}: {e}")
                return ""
        if path.suffix.lower() in TEXT_EXT:
            try:
                return path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                return ""
        return ""

    def index(self) -> int:
        self.files_root.mkdir(parents=True, exist_ok=True)
        indexed = 0
        for path in self.files_root.rglob("*"):
            if not path.is_file():
                continue
            text = self._read(path)
            if not text.strip():
                continue
            chunks = _chunk(text)
            ids = [f"{path.name}:{j}" for j in range(len(chunks))]
            self._vector_store.add(ids=ids, documents=chunks, metadatas=[{"path": str(path)}] * len(chunks))
            indexed += len(chunks)
        return indexed

    async def run(self, query: str, reindex: bool = False, **_: Any) -> ToolResult:
        if reindex:
            self.index()
        hits = self._vector_store.query(query_text=query, n_results=5)
        if not hits:
            return self._ok("No matching content found in local files.")
        lines = [f"[{h['metadata'].get('path', '?')}] {h['document']}" for h in hits]
        return self._ok("\n\n".join(lines))
