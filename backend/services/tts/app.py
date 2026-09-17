"""Minimal FastAPI wrapper around Kokoro-82M. Runs ONLY inside Docker."""
import numpy as np
from fastapi import FastAPI, Response
from kokoro import KPipeline
from pydantic import BaseModel

app = FastAPI(title="ShiruVox TTS Service")
_pipeline: KPipeline | None = None
SAMPLE_RATE = 24_000


class SynthesizeRequest(BaseModel):
    text: str
    voice: str = "af_heart"
    speed: float = 1.0


def _get_pipeline() -> KPipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = KPipeline(lang_code="a")
    return _pipeline


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/synthesize")
def synthesize(payload: SynthesizeRequest) -> Response:
    chunks = []
    for _, _, audio in _get_pipeline()(payload.text, voice=payload.voice, speed=payload.speed):
        chunks.append(np.asarray(audio, dtype=np.float32))
    full = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    pcm16 = (np.clip(full, -1, 1) * 32767).astype(np.int16).tobytes()
    return Response(content=pcm16, media_type="application/octet-stream",
                     headers={"X-Sample-Rate": str(SAMPLE_RATE)})
