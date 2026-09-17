import base64

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.voice.session import VoiceSession
from app.voice.stt_client import STTClient, VoiceServiceError
from app.voice.tts_client import TTSClient
from app.voice.types import Event, EventType
from core.config import get_settings
from core.logging import get_logger
from core.security.dependencies import get_current_user_id_ws

log = get_logger(__name__)
router = APIRouter(tags=["Voice"])


@router.websocket("/stream")
async def voice_stream(websocket: WebSocket) -> None:
    user_id = get_current_user_id_ws(websocket)
    if user_id is None:
        await websocket.close(code=1008)  # policy violation
        return

    await websocket.accept()
    settings = get_settings()
    stt = STTClient(settings.stt_service_url)
    tts = TTSClient(settings.tts_service_url)

    session = VoiceSession(user_id=user_id)
    await session.start()

    async def on_token(e: Event) -> None:
        await websocket.send_json({"type": "token", "token": e.payload.get("token", "")})

    async def on_tts_chunk(e: Event) -> None:
        text = e.payload.get("text", "")
        if not text:
            return
        try:
            audio, sample_rate = await tts.synthesize(text)
        except VoiceServiceError as exc:
            log.warning(f"TTS synthesis failed: {exc}")
            return
        await websocket.send_json({
            "type": "audio", "sample_rate": sample_rate,
            "pcm16": base64.b64encode(audio).decode(),
        })

    async def on_finished(_: Event) -> None:
        await websocket.send_json({"type": "tts_finished"})

    async def on_thinking(_: Event) -> None:
        await websocket.send_json({"type": "thinking"})

    session.bus.subscribe(EventType.ASSISTANT_TOKEN, on_token)
    session.bus.subscribe(EventType.TTS_CHUNK, on_tts_chunk)
    session.bus.subscribe(EventType.TTS_FINISHED, on_finished)
    session.bus.subscribe(EventType.ASSISTANT_THINKING, on_thinking)

    try:
        while True:
            msg = await websocket.receive_json()
            msg_type = msg.get("type")

            if msg_type == "text":
                await session.bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": msg.get("text", "")}))
            elif msg_type == "audio":
                raw = base64.b64decode(msg["pcm16"])
                try:
                    text = await stt.transcribe(raw, sample_rate=16000)
                except VoiceServiceError as exc:
                    log.warning(f"STT transcription failed: {exc}")
                    continue
                if text.strip():
                    await websocket.send_json({"type": "transcript", "text": text})
                    await session.bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": text}))
            elif msg_type == "barge_in":
                await session.bus.publish(Event(EventType.SPEECH_STARTED))
    except WebSocketDisconnect:
        pass
    finally:
        await session.shutdown()
