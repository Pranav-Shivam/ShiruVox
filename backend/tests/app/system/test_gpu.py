from app.system.gpu import recommend_ollama_model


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
