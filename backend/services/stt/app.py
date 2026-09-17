"""Minimal FastAPI wrapper around faster-whisper. Runs either as a local
process (see backend/scripts/start_voice_services.py, the primary path on a
machine with a usable local GPU) or inside the Docker container defined by
this directory's Dockerfile (the fallback path)."""
import glob
import os

import numpy as np
from fastapi import FastAPI, Query, Request

if os.name == "nt":
    # Windows never searches site-packages for native DLLs, so the pip-installed
    # nvidia-cublas-cu12/nvidia-cudnn-cu12 wheels' bin/ dirs are invisible to
    # ctranslate2's dlopen calls unless explicitly registered. Docker's Linux
    # container doesn't need this (its CUDA libs are found via the normal
    # linker path), so this is a no-op there. `nvidia` and its subpackages
    # (nvidia.cublas, nvidia.cudnn, ...) are all namespace packages with no
    # __file__, so locate them via the interpreter's own site-packages path
    # instead of importing them.
    import sysconfig

    _site_packages = sysconfig.get_paths()["purelib"]
    for _bin_dir in glob.glob(os.path.join(_site_packages, "nvidia", "*", "bin")):
        os.add_dll_directory(_bin_dir)
        # ctranslate2's native loader resolves cublas/cudnn via a plain
        # LoadLibrary-by-name call at first inference time, which only
        # honors PATH - add_dll_directory alone (verified) is not enough.
        os.environ["PATH"] = _bin_dir + os.pathsep + os.environ.get("PATH", "")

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
