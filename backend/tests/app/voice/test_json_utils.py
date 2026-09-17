from app.voice.json_utils import parse_json_loosely


def test_parses_clean_json():
    assert parse_json_loosely('{"intent": "chat"}') == {"intent": "chat"}


def test_parses_json_wrapped_in_prose():
    text = 'Sure, here is my answer:\n{"intent": "tool", "tool": "web_search"}\nHope that helps!'
    assert parse_json_loosely(text) == {"intent": "tool", "tool": "web_search"}


def test_parses_json_in_markdown_fence():
    text = "```json\n{\"goal\": \"find weather\"}\n```"
    assert parse_json_loosely(text) == {"goal": "find weather"}


def test_returns_none_for_non_json_text():
    assert parse_json_loosely("The weather in Tokyo is sunny today.") is None


def test_returns_none_for_empty_string():
    assert parse_json_loosely("") is None
