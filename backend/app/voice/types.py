from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EventType(str, Enum):
    WAKE_DETECTED = "wake_detected"
    SPEECH_STARTED = "speech_started"
    SPEECH_ENDED = "speech_ended"
    TRANSCRIPT_FINAL = "transcript_final"

    ASSISTANT_THINKING = "assistant_thinking"
    ASSISTANT_TOKEN = "assistant_token"
    ASSISTANT_REPLY = "assistant_reply"
    TTS_STARTED = "tts_started"
    TTS_CHUNK = "tts_chunk"
    TTS_FINISHED = "tts_finished"

    BARGE_IN = "barge_in"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    BACKGROUND_RESULT = "background_result"
    ERROR = "error"
    SESSION_END = "session_end"


@dataclass
class Event:
    type: EventType
    payload: dict[str, Any] = field(default_factory=dict)
    ts: float = field(default_factory=time.time)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])


class Role(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


@dataclass
class Turn:
    role: Role
    content: str
    ts: float = field(default_factory=time.time)
    meta: dict[str, Any] = field(default_factory=dict)

    def as_message(self) -> dict[str, Any]:
        msg: dict[str, Any] = {"role": self.role.value, "content": self.content}
        if self.role is Role.TOOL and "tool_call_id" in self.meta:
            msg["tool_call_id"] = self.meta["tool_call_id"]
        return msg


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    call_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])


@dataclass
class ToolResult:
    call_id: str
    name: str
    ok: bool
    content: str
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Plan:
    goal: str
    steps: list[str] = field(default_factory=list)
    requires_tools: list[str] = field(default_factory=list)
    is_background: bool = False
    reasoning: str = ""
