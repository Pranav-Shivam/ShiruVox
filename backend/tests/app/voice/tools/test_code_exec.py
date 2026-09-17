from app.voice.tools.code_exec import CodeExecTool
from core.config import get_settings


async def test_execute_code_runs_python_and_captures_stdout():
    tool = CodeExecTool(get_settings())
    result = await tool.run(code="print(2 + 2)")
    assert result.ok
    assert "4" in result.content


async def test_execute_code_times_out_on_infinite_loop(monkeypatch):
    from core.config import Settings
    settings = get_settings()
    monkeypatch.setattr(settings, "voice_code_exec_timeout_s", 1)
    tool = CodeExecTool(settings)

    result = await tool.run(code="while True: pass")

    assert not result.ok
    assert "timed out" in result.content
