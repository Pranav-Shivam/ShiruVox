from app.voice.tools.base import Tool, ToolRegistry


class EchoTool(Tool):
    name = "echo"
    description = "echo text back"
    parameters = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}

    async def run(self, text: str, **_):
        return self._ok(f"echo: {text}")


async def test_tool_registry_executes_registered_tool():
    registry = ToolRegistry()
    registry.register(EchoTool())

    result = await registry.execute("echo", {"text": "hi"})

    assert result.ok and result.content == "echo: hi"
    assert registry.specs()[0]["function"]["name"] == "echo"


async def test_tool_registry_reports_unknown_tool():
    registry = ToolRegistry()
    result = await registry.execute("nope", {})
    assert not result.ok and "Unknown tool" in result.content


async def test_tool_registry_reports_bad_arguments():
    registry = ToolRegistry()
    registry.register(EchoTool())
    result = await registry.execute("echo", {"wrong_kwarg": "x"})
    assert not result.ok
