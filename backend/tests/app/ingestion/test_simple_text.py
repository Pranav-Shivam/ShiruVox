from app.ingestion.simple_text import SimpleTextSource


def test_extract_splits_on_blank_lines():
    source = SimpleTextSource()

    chunks = source.extract("First paragraph.\n\nSecond paragraph.\n\n\nThird paragraph.")

    assert len(chunks) == 3
    assert chunks[0].text == "First paragraph."
    assert chunks[0].metadata == {"chunk_index": 0}
    assert chunks[2].text == "Third paragraph."
    assert chunks[2].metadata == {"chunk_index": 2}


def test_extract_ignores_empty_input():
    source = SimpleTextSource()

    chunks = source.extract("   \n\n  \n")

    assert chunks == []
