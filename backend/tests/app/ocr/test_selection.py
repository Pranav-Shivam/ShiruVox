from unittest.mock import patch

from app.ocr.selection import select_ocr_engine


def test_selects_paddleocr_vl_when_gpu_and_service_reachable():
    with patch("app.ocr.selection.detect_gpu_vram_mb", return_value=8192), \
         patch("app.ocr.selection._is_ocr_service_reachable", return_value=True):
        assert select_ocr_engine() == "paddleocr_vl"


def test_falls_back_to_vision_llm_when_no_gpu():
    with patch("app.ocr.selection.detect_gpu_vram_mb", return_value=None):
        assert select_ocr_engine() == "vision_llm"


def test_falls_back_to_vision_llm_when_gpu_but_service_unreachable():
    with patch("app.ocr.selection.detect_gpu_vram_mb", return_value=8192), \
         patch("app.ocr.selection._is_ocr_service_reachable", return_value=False):
        assert select_ocr_engine() == "vision_llm"
