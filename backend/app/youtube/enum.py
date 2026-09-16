from enum import Enum


class VideoStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"
