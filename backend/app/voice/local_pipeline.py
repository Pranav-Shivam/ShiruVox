"""Local microphone/speaker transport — ported from shiru/audio/pipeline.py.
Requires the `voice-extra` optional dependency group (sounddevice, openwakeword)
and real audio hardware; not used by the WebSocket route (Task 12), which is
click-to-talk with no wake word, matching old shiru's own browser client."""
from __future__ import annotations

import asyncio
from collections import deque

import numpy as np

from app.voice.session import VoiceSession
from app.voice.stt_client import STTClient
from app.voice.tts_client import TTSClient
from app.voice.types import Event, EventType
from app.voice.vad import EnergyVAD, WakeWord
from core.config import Settings
from core.logging import get_logger

log = get_logger(__name__)


class LocalAudioPipeline:
    def __init__(self, settings: Settings, session: VoiceSession, stt: STTClient, tts: TTSClient,
                 vad: EnergyVAD, wake: WakeWord) -> None:
        self.settings = settings
        self.session = session
        self.stt = stt
        self.tts = tts
        self.vad = vad
        self.wake = wake

        self._sr = settings.voice_sample_rate
        self._frame = int(self._sr * settings.voice_frame_ms / 1000)
        self._in_q: asyncio.Queue[np.ndarray] = asyncio.Queue()
        self._play_q: asyncio.Queue[np.ndarray | None] = asyncio.Queue()
        self._awake = not settings.voice_wake_word_enabled or not wake.available
        self._speaking = False
        self._stop = False

        session.bus.subscribe(EventType.TTS_CHUNK, self._on_tts_chunk)
        session.bus.subscribe(EventType.BARGE_IN, self._on_barge_in)
        session.bus.subscribe(EventType.TTS_FINISHED, self._on_tts_finished)

    async def _on_tts_chunk(self, event: Event) -> None:
        text = event.payload.get("text", "")
        if not text:
            return
        audio, _sample_rate = await self.tts.synthesize(text)
        pcm = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768.0
        await self._play_q.put(pcm)

    async def _on_tts_finished(self, _: Event) -> None:
        await self._play_q.put(None)

    async def _on_barge_in(self, _: Event) -> None:
        while not self._play_q.empty():
            try:
                self._play_q.get_nowait()
            except asyncio.QueueEmpty:
                break
        self._speaking = False

    async def _capture_loop(self) -> None:
        import sounddevice as sd

        loop = asyncio.get_running_loop()

        def _cb(indata, frames, time_info, status):  # noqa: ANN001
            loop.call_soon_threadsafe(self._in_q.put_nowait, indata[:, 0].copy())

        with sd.InputStream(samplerate=self._sr, channels=1, blocksize=self._frame, dtype="float32", callback=_cb):
            log.info("Microphone open." if not self.wake.available else "Say 'Hey Shiru'.")
            speech_frames: list[np.ndarray] = []
            silence_ms = 0
            in_utterance = False
            ring = deque(maxlen=int(0.3 * self._sr / self._frame))

            while not self._stop:
                frame = await self._in_q.get()
                ring.append(frame)

                if not self._awake:
                    int16 = (frame * 32768).astype(np.int16)
                    if self.wake.detect(int16):
                        self._awake = True
                        await self.session.bus.publish(Event(EventType.WAKE_DETECTED))
                    continue

                is_speech = self.vad.is_speech(frame)
                if is_speech and self._speaking:
                    await self.session.bus.publish(Event(EventType.SPEECH_STARTED))

                if is_speech:
                    if not in_utterance:
                        in_utterance = True
                        speech_frames = list(ring)
                        await self.session.bus.publish(Event(EventType.SPEECH_STARTED))
                    speech_frames.append(frame)
                    silence_ms = 0
                elif in_utterance:
                    speech_frames.append(frame)
                    silence_ms += self.settings.voice_frame_ms
                    if silence_ms >= self.settings.voice_vad_min_silence_ms:
                        in_utterance = False
                        await self.session.bus.publish(Event(EventType.SPEECH_ENDED))
                        audio = np.concatenate(speech_frames)
                        speech_frames = []
                        asyncio.create_task(self._transcribe(audio))
                        if self.wake.available:
                            self._awake = False

    async def _transcribe(self, audio: np.ndarray) -> None:
        pcm16 = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()
        text = await self.stt.transcribe(pcm16, sample_rate=self._sr)
        if text.strip():
            await self.session.bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": text}))

    async def _playback_loop(self) -> None:
        import sounddevice as sd

        stream = sd.OutputStream(samplerate=self.tts.sample_rate if hasattr(self.tts, "sample_rate") else 24_000,
                                  channels=1, dtype="float32")
        stream.start()
        try:
            while not self._stop:
                chunk = await self._play_q.get()
                if chunk is None:
                    self._speaking = False
                    continue
                self._speaking = True
                for i in range(0, len(chunk), 1024):
                    if not self._speaking:
                        break
                    await asyncio.to_thread(stream.write, chunk[i:i + 1024])
        finally:
            stream.stop()
            stream.close()

    async def run(self) -> None:
        await asyncio.gather(self._capture_loop(), self._playback_loop())

    def stop(self) -> None:
        self._stop = True
