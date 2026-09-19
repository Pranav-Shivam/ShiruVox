from app.ocr.selection import select_ocr_engine


def test_always_selects_vision_llm():
    assert select_ocr_engine() == "vision_llm"
