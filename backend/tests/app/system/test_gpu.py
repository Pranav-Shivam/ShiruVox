import subprocess
from unittest.mock import patch, MagicMock

from app.system.gpu import detect_gpu_vram_mb, recommend_ollama_model


def test_recommend_ollama_model_high_vram():
    assert recommend_ollama_model(24_576) == "qwen2.5:32b"


def test_recommend_ollama_model_mid_vram():
    assert recommend_ollama_model(12_288) == "qwen2.5:14b"


def test_recommend_ollama_model_low_vram():
    assert recommend_ollama_model(8_192) == "phi4-mini:3.8b"


def test_recommend_ollama_model_no_gpu():
    assert recommend_ollama_model(None) == "phi4-mini:3.8b"


def test_recommend_ollama_model_below_all_tiers():
    assert recommend_ollama_model(4_096) == "phi4-mini:3.8b"


# Exception handling tests for detect_gpu_vram_mb()

def test_detect_gpu_vram_mb_file_not_found():
    with patch("app.system.gpu.subprocess.run") as mock_run:
        mock_run.side_effect = FileNotFoundError("nvidia-smi not found")
        assert detect_gpu_vram_mb() is None


def test_detect_gpu_vram_mb_permission_error():
    with patch("app.system.gpu.subprocess.run") as mock_run:
        mock_run.side_effect = PermissionError("nvidia-smi not executable")
        assert detect_gpu_vram_mb() is None


def test_detect_gpu_vram_mb_subprocess_timeout():
    with patch("app.system.gpu.subprocess.run") as mock_run:
        mock_run.side_effect = subprocess.TimeoutExpired(["nvidia-smi"], 5)
        assert detect_gpu_vram_mb() is None


def test_detect_gpu_vram_mb_subprocess_error():
    with patch("app.system.gpu.subprocess.run") as mock_run:
        mock_run.side_effect = subprocess.CalledProcessError(1, ["nvidia-smi"])
        assert detect_gpu_vram_mb() is None


def test_detect_gpu_vram_mb_unparseable_output():
    with patch("app.system.gpu.subprocess.run") as mock_run:
        mock_result = MagicMock()
        mock_result.stdout = "not-a-number\n"
        mock_run.return_value = mock_result
        assert detect_gpu_vram_mb() is None


def test_detect_gpu_vram_mb_successful():
    with patch("app.system.gpu.subprocess.run") as mock_run:
        mock_result = MagicMock()
        mock_result.stdout = "24576\n"
        mock_run.return_value = mock_result
        assert detect_gpu_vram_mb() == 24576
