"""Minimal FastAPI wrapper around faster-whisper. Runs ONLY inside Docker —
never imported by the ShiruVox backend process itself (per the resolved
"Docker for voice models only" decision)."""
import os

import numpy as np
from fastapi import FastAPI, Query, Request
from faster_whisper import WhisperModel

app = FastAPI(title="ShiruVox STT Service")
_model: WhisperModel | None = None


def _get_model() -> WhisperModel:
    global _model
    if _model is None:
        _model = WhisperModel(
            os.environ.get("STT_MODEL", "base.en"),
            device=os.environ.get("STT_DEVICE", "cpu"),
            compute_type=os.environ.get("STT_COMPUTE_TYPE", "int8"),
        )
    return _model


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/transcribe")
async def transcribe(request: Request, sample_rate: int = Query(default=16000)) -> dict:
    raw = await request.body()
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    segments, _ = _get_model().transcribe(audio, language="en", vad_filter=False)
    text = " ".join(seg.text for seg in segments).strip()
    return {"text": text}
