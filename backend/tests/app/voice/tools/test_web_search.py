from app.voice.tools.web_search import WebSearchTool
from core.config import get_settings


async def test_web_search_returns_results_for_a_real_query():
    tool = WebSearchTool(get_settings())
    result = await tool.run(query="Python programming language", max_results=3)
    assert result.ok
    assert len(result.content) > 0
