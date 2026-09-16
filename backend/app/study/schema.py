from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class PageSummarySchema:
    id: str
    document_id: str
    page_number: int
    explanation: str
    key_terms: str
    created_at: Optional[datetime] = None
