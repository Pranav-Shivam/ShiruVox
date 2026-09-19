from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_ollama_recommendation_returns_a_model_name():
    # Public/unauthenticated: this endpoint is shown on the pre-login screen
    # (see frontend LlmProviderPicker), so it must work with no Authorization
    # header at all.
    response = client.get("/api/v1/system/ollama-recommendation")
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["model"] in {"qwen2.5:32b", "qwen2.5:14b", "phi4-mini:3.8b"}
