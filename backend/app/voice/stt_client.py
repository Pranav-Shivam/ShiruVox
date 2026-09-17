import httpx


class VoiceServiceError(Exception):
    """Raised when the STT or TTS Docker container is unreachable or errors."""


class STTClient:
    def __init__(self, base_url: str) -> None:
        self._base_url = base_url

    async def transcribe(self, pcm16: bytes, sample_rate: int = 16000) -> str:
        try:
            async with httpx.AsyncClient(base_url=self._base_url, timeout=60.0) as client:
                response = await client.post(
                    "/transcribe", content=pcm16,
                    params={"sample_rate": sample_rate},
                    headers={"Content-Type": "application/octet-stream"},
                )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise VoiceServiceError(f"STT service request failed: {exc}") from exc
        return response.json()["text"]
