import asyncio
import tempfile
from pathlib import Path
from typing import Any

from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from core.config import Settings


class CodeExecTool(Tool):
    name = "execute_code"
    description = ("Execute a snippet of Python code and return its stdout/stderr. Use for "
                    "calculations, data processing, or anything requiring real computation.")
    parameters = {
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "Python source to run."},
            "language": {"type": "string", "enum": ["python", "bash"], "description": "Language (default python)."},
        },
        "required": ["code"],
    }

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def run(self, code: str, language: str = "python", **_: Any) -> ToolResult:
        if not self.settings.voice_code_exec_enabled:
            return self._err("Code execution is disabled in configuration.")

        with tempfile.TemporaryDirectory(prefix="shiruvox_voice_exec_") as tmp:
            if language == "bash":
                cmd = ["bash", "-c", code]
            else:
                script = Path(tmp) / "snippet.py"
                script.write_text(code, encoding="utf-8")
                cmd = ["python", str(script)]

            proc = None
            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd, cwd=tmp, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                )
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=self.settings.voice_code_exec_timeout_s)
            except asyncio.TimeoutError:
                if proc is not None:
                    proc.kill()
                    await proc.wait()
                return self._err(f"Execution timed out after {self.settings.voice_code_exec_timeout_s}s.")

            out = stdout.decode(errors="ignore").strip()
            err = stderr.decode(errors="ignore").strip()
            body = out + (f"\n[stderr]\n{err}" if err else "")
            return ToolResult(call_id="", name=self.name, ok=proc.returncode == 0,
                               content=body or "(no output)", meta={"returncode": proc.returncode})
