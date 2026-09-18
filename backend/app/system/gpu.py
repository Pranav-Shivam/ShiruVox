import subprocess
from typing import Optional


def detect_gpu_vram_mb() -> Optional[int]:
    """Returns the first NVIDIA GPU's total VRAM in MB, or None if no GPU is
    present / nvidia-smi isn't installed / the call fails for any reason.
    Never raises — callers treat None as 'no GPU, use the CPU/no-GPU path.'"""
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None
    first_line = result.stdout.strip().splitlines()[0] if result.stdout.strip() else ""
    try:
        return int(first_line.strip())
    except ValueError:
        return None


def recommend_ollama_model(vram_mb: Optional[int]) -> str:
    """Static VRAM->model table per the design spec. Advisory only -- callers
    must never auto-pull or auto-select based on this; it is shown to the user
    as a suggestion chip."""
    if vram_mb is not None and vram_mb >= 24_576:
        return "qwen2.5:32b"
    if vram_mb is not None and vram_mb >= 12_288:
        return "qwen2.5:14b"
    return "phi4-mini:3.8b"
