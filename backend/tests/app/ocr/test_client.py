import respx
import httpx

from app.ocr.client import PaddleOcrClient, OcrServiceError

OCR_PROMPT = (
    "Transcribe this document page completely and exactly as written. Include "
    "all text, mathematical notation (using LaTeX where applicable), and "
    "pseudocode. Describe diagrams and figures in [brackets] at the point they "
    "appear. Ignore watermarks. Output only the transcription, no commentary."
)


@respx.mock
def test_transcribe_pages_sends_one_multi_image_request():
    route = respx.post("http://localhost:8100/v1/chat/completions").mock(
        return_value=httpx.Response(200, json={
            "choices": [{"message": {"content": "<page>page one text<page>page two text"}}]
        })
    )
    client = PaddleOcrClient(base_url="http://localhost:8100")

    result = client.transcribe_pages([b"page1-png-bytes", b"page2-png-bytes"])

    assert route.called
    request_body = route.calls[0].request.content
    assert b"data:image/png;base64" in request_body
    assert isinstance(result, str)
    assert "page one text" in result


@respx.mock
def test_transcribe_pages_raises_on_failure():
    respx.post("http://localhost:8100/v1/chat/completions").mock(
        return_value=httpx.Response(500, json={"error": "server error"})
    )
    client = PaddleOcrClient(base_url="http://localhost:8100")

    try:
        client.transcribe_pages([b"page1-png-bytes"])
        assert False, "expected OcrServiceError"
    except OcrServiceError:
        pass


@respx.mock
def test_transcribe_pages_raises_ocr_service_error_on_non_json_200_response():
    # A 200 response with a malformed (non-JSON) body must not escape as a
    # raw JSONDecodeError -- it has to be caught and converted to
    # OcrServiceError so per-page tolerance in DocumentService still applies.
    respx.post("http://localhost:8100/v1/chat/completions").mock(
        return_value=httpx.Response(200, text="not json")
    )
    client = PaddleOcrClient(base_url="http://localhost:8100")

    try:
        client.transcribe_pages([b"page1-png-bytes"])
        assert False, "expected OcrServiceError"
    except OcrServiceError:
        pass


@respx.mock
def test_transcribe_pages_raises_ocr_service_error_on_malformed_shape():
    # "message" is a string, not a dict -- indexing it with ["content"] raises
    # TypeError, which must also be converted to OcrServiceError.
    respx.post("http://localhost:8100/v1/chat/completions").mock(
        return_value=httpx.Response(200, json={"choices": [{"message": "not-a-dict"}]})
    )
    client = PaddleOcrClient(base_url="http://localhost:8100")

    try:
        client.transcribe_pages([b"page1-png-bytes"])
        assert False, "expected OcrServiceError"
    except OcrServiceError:
        pass
