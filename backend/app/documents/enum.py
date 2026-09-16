from enum import Enum


class DocumentStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"
