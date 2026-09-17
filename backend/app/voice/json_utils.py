import json
import re
from typing import Optional

_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.DOTALL)


def parse_json_loosely(text: str) -> Optional[dict]:
    """Best-effort JSON object extraction from an LLM's plain-text reply.

    Used in place of native `json_mode`/structured-output APIs, which
    `app.llm.LLMProvider` does not expose (see this plan's Deviation 2).
    Tries a direct parse first, then falls back to extracting the first
    balanced-looking `{...}` block (handles prose wrapping and markdown
    code fences around the JSON). Returns None, never raises, so callers
    can fall back to treating the text as a plain-language answer.
    """
    if not text or not text.strip():
        return None
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    match = _JSON_OBJECT_RE.search(text)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
