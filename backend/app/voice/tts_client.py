import httpx

from app.voice.stt_client import VoiceServiceError


class TTSClient:
    def __init__(self, base_url: str) -> None:
        self._base_url = base_url

    async def synthesize(self, text: str) -> tuple[bytes, int]:
        try:
            async with httpx.AsyncClient(base_url=self._base_url, timeout=60.0) as client:
                response = await client.post("/synthesize", json={"text": text})
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise VoiceServiceError(f"TTS service request failed: {exc}") from exc
        sample_rate = int(response.headers.get("X-Sample-Rate", "24000"))
        return response.content, sample_rate
