import re

_KEY_TERMS_MARKER = re.compile(r"KEY_TERMS:", re.IGNORECASE)


def parse_explanation_completion(text: str) -> tuple[str, str]:
    """Parse an LLM completion in the shared 'EXPLANATION:\\n...\\nKEY_TERMS:\\n...'
    format used by both app.study.service and app.youtube.service, returning
    (explanation, key_terms)."""
    match = _KEY_TERMS_MARKER.search(text)
    if match is None:
        return text.replace("EXPLANATION:", "").strip(), ""
    explanation_part, key_terms_part = text[: match.start()], text[match.end():]
    return explanation_part.replace("EXPLANATION:", "").strip(), key_terms_part.strip()
