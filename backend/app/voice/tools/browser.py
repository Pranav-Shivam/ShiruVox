from typing import Any

from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from core.config import Settings


class BrowserTool(Tool):
    name = "browse"
    description = ("Open a web page in a real browser and extract its readable text, or "
                    "click an element by visible text then read.")
    parameters = {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "URL to open."},
            "action": {"type": "string", "enum": ["read", "click"], "description": "read or click."},
            "selector_text": {"type": "string", "description": "Visible text to click (action=click)."},
        },
        "required": ["url"],
    }

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def run(self, url: str, action: str = "read", selector_text: str = "", **_: Any) -> ToolResult:
        if not self.settings.voice_browser_enabled:
            return self._err("Browser automation is disabled in configuration.")
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            return self._err("Install the voice-extra dependency group: playwright.")

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=self.settings.voice_browser_headless)
                page = await browser.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
                if action == "click" and selector_text:
                    try:
                        await page.get_by_text(selector_text, exact=False).first.click(timeout=8000)
                        await page.wait_for_load_state("domcontentloaded")
                    except Exception:
                        pass
                text = await page.inner_text("body")
                await browser.close()
        except Exception as e:
            return self._err(f"Browser error: {e}")

        text = " ".join(text.split())
        return self._ok(text[:6000] + (" …[truncated]" if len(text) > 6000 else ""), url=url)
