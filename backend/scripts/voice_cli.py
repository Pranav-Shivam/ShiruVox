"""Local desktop entry point — analogue of shiru's `python -m shiru voice`.
Run: python scripts/voice_cli.py --user-id <a real user id>"""
import argparse
import asyncio

from app.voice.local_pipeline import LocalAudioPipeline
from app.voice.session import VoiceSession
from app.voice.stt_client import STTClient
from app.voice.tts_client import TTSClient
from app.voice.vad import EnergyVAD, WakeWord
from core.config import get_settings


async def _main(user_id: str) -> None:
    settings = get_settings()
    session = VoiceSession(user_id=user_id)
    await session.start()

    stt = STTClient(settings.stt_service_url)
    tts = TTSClient(settings.tts_service_url)
    vad = EnergyVAD(settings.voice_sample_rate, settings.voice_vad_activation_threshold)
    wake = WakeWord(settings.voice_wake_word_model_path, settings.voice_wake_word_threshold)

    pipeline = LocalAudioPipeline(settings, session, stt, tts, vad, wake)
    try:
        await pipeline.run()
    finally:
        pipeline.stop()
        await session.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-id", required=True)
    args = parser.parse_args()
    asyncio.run(_main(args.user_id))
