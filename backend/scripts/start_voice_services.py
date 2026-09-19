"""Local launcher for the STT/TTS voice services, GPU-enabled.

This is the local-process equivalent of
`docker compose -f docker-compose.voice.yml up --build` (the Docker compose
file still exists and works — see its header comment — but on this dev
machine, running two local Python processes against the RTX 4060 is the
primary/recommended path: no Docker Desktop, no WSL2 GPU passthrough, and
faster-whisper/Kokoro both support CUDA natively via a plain `pip install`.
See backend/services/stt/requirements.txt and backend/services/tts/requirements.txt
for the exact GPU-enabled install commands to run FIRST (heavy,
platform-specific — deliberately not baked into `pip install -r requirements.txt`).

Starts both services as subprocesses of THIS interpreter (`sys.executable`),
with STT_DEVICE=cuda / STT_COMPUTE_TYPE=float16 set so faster-whisper loads
on GPU (backend/services/stt/app.py reads these via os.environ — zero code
changes needed there, see commit f6aa686). Kokoro/TTS auto-detects CUDA via
PyTorch with no extra env vars required.

Run: python scripts/start_voice_services.py
Stops both services cleanly on Ctrl+C.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
STT_DIR = BACKEND_DIR / "services" / "stt"
TTS_DIR = BACKEND_DIR / "services" / "tts"
STT_PORT = 8101
TTS_PORT = 8102


def _stt_env() -> dict:
    env = os.environ.copy()
    env.setdefault("STT_MODEL", "medium.en")
    env["STT_DEVICE"] = "cuda"
    env["STT_COMPUTE_TYPE"] = "float16"
    return env


def _spawn(name: str, cwd: Path, port: int, env: dict) -> subprocess.Popen:
    print(f"Starting {name} on http://localhost:{port} ...")
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", str(port)],
        cwd=str(cwd),
        env=env,
    )


def main() -> None:
    procs: list[subprocess.Popen] = []
    try:
        procs.append(_spawn("STT (faster-whisper, CUDA)", STT_DIR, STT_PORT, _stt_env()))
        procs.append(_spawn("TTS (Kokoro)", TTS_DIR, TTS_PORT, os.environ.copy()))
        print("Both voice services starting. Press Ctrl+C to stop.")
        while True:
            for proc in procs:
                if proc.poll() is not None:
                    print(f"Process pid={proc.pid} exited with code {proc.returncode} — stopping the other service.")
                    raise KeyboardInterrupt
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping voice services...")
    finally:
        for proc in procs:
            if proc.poll() is None:
                proc.terminate()
        for proc in procs:
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        print("Voice services stopped.")


if __name__ == "__main__":
    main()
