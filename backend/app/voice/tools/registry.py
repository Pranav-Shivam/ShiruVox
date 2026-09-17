from app.voice.tools.base import ToolRegistry
from app.voice.tools.browser import BrowserTool
from app.voice.tools.code_exec import CodeExecTool
from app.voice.tools.deep_research import DeepResearchTool
from app.voice.tools.file_search import FileSearchTool
from app.voice.tools.query_documents import QueryDocumentsTool
from app.voice.tools.vision import VisionTool
from app.voice.tools.web_search import WebSearchTool
from core.config import get_settings


def build_registry(user_id: str) -> ToolRegistry:
    settings = get_settings()
    registry = ToolRegistry()

    web_search = WebSearchTool(settings)

    registry.register(web_search)
    registry.register(CodeExecTool(settings))
    registry.register(QueryDocumentsTool(user_id=user_id))
    registry.register(FileSearchTool(user_id=user_id, files_root=settings.voice_files_root))
    registry.register(VisionTool(settings))
    registry.register(BrowserTool(settings))
    registry.register(DeepResearchTool(web_search=web_search))

    return registry
