import httpx
import pytest

from app.voice.stt_client import STTClient, VoiceServiceError
from app.voice.tts_client import TTSClient
from core.config import get_settings


def _service_reachable(url: str) -> bool:
    try:
        return httpx.get(f"{url}/health", timeout=1.0).status_code == 200
    except httpx.HTTPError:
        return False


STT_UP = _service_reachable(get_settings().stt_service_url)
TTS_UP = _service_reachable(get_settings().tts_service_url)


@pytest.mark.skipif(not STT_UP, reason="STT Docker container not running locally")
async def test_stt_client_transcribes_silence_without_error():
    client = STTClient(get_settings().stt_service_url)
    # 0.5s of digital silence at 16kHz mono int16 — a real, valid (if content-free) utterance.
    silence = (b"\x00\x00") * 8000
    text = await client.transcribe(silence, sample_rate=16000)
    assert isinstance(text, str)


@pytest.mark.skipif(not TTS_UP, reason="TTS Docker container not running locally")
async def test_tts_client_synthesizes_nonempty_audio():
    client = TTSClient(get_settings().tts_service_url)
    audio, sample_rate = await client.synthesize("Hello from Shiru.")
    assert isinstance(audio, bytes) and len(audio) > 0
    assert sample_rate > 0


async def test_stt_client_raises_voice_service_error_when_unreachable():
    client = STTClient("http://localhost:1")  # nothing listens here
    with pytest.raises(VoiceServiceError):
        await client.transcribe(b"\x00\x00", sample_rate=16000)
