import abc
from typing import Any

from app.voice.types import ToolResult
from core.logging import get_logger

log = get_logger(__name__)


class Tool(abc.ABC):
    name: str = "tool"
    description: str = ""
    parameters: dict[str, Any] = {"type": "object", "properties": {}}
    is_background: bool = False

    @abc.abstractmethod
    async def run(self, **kwargs: Any) -> ToolResult: ...

    def spec(self) -> dict[str, Any]:
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                                                   "parameters": self.parameters}}

    def _ok(self, content: str, **meta: Any) -> ToolResult:
        return ToolResult(call_id="", name=self.name, ok=True, content=content, meta=meta)

    def _err(self, content: str, **meta: Any) -> ToolResult:
        return ToolResult(call_id="", name=self.name, ok=False, content=content, meta=meta)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def all(self) -> list[Tool]:
        return list(self._tools.values())

    def specs(self) -> list[dict[str, Any]]:
        return [t.spec() for t in self._tools.values()]

    async def execute(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(call_id="", name=name, ok=False, content=f"Unknown tool '{name}'.")
        try:
            result = await tool.run(**arguments)
            result.name = name
            return result
        except TypeError as e:
            return ToolResult(call_id="", name=name, ok=False, content=f"Bad arguments for {name}: {e}")
        except Exception as e:
            log.exception(f"Tool {name} failed")
            return ToolResult(call_id="", name=name, ok=False, content=f"Tool {name} error: {e}")
