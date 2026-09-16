import re

from app.ingestion.base import Chunk, IngestionSource


class SimpleTextSource(IngestionSource):
    def extract(self, raw: str) -> list[Chunk]:
        paragraphs = [p.strip() for p in re.split(r"\r?\n\s*\r?\n", raw) if p.strip()]
        return [Chunk(text=p, metadata={"chunk_index": i}) for i, p in enumerate(paragraphs)]
