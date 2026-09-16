from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class Chunk:
    text: str
    metadata: dict


class IngestionSource(ABC):
    @abstractmethod
    def extract(self, raw: str) -> list[Chunk]:
        """Extract raw content into chunks ready for embedding."""
