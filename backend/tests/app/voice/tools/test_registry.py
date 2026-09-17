import uuid

from app.voice.tools.registry import build_registry


def test_build_registry_includes_all_seven_tools():
    registry = build_registry(user_id=uuid.uuid4().hex[:32])
    names = {t.name for t in registry.all()}
    assert names == {"web_search", "execute_code", "query_documents", "file_search",
                      "analyze_image", "browse", "deep_research"}
