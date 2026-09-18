from pathlib import Path
from typing import Optional

from app.audio.constant import ALLOWED_AUDIO_EXTENSIONS
from app.audio.repository import AudioRepository
from app.audio.schema import AudioSchema
from core.config.settings import get_settings
from core.utils.api_status_mapping import not_found
from core.utils.id import generate_id


class UnsupportedAudioFormatError(Exception):
    """Raised when an uploaded file's extension isn't a recognized playback format."""


class AudioStorageMissingError(Exception):
    """Raised when an audio row has no file saved on disk to stream (e.g. the
    write failed at upload time, or the file was removed out-of-band)."""


def _extension(filename: str) -> str:
    return Path(filename).suffix.lstrip(".").lower()


class AudioService:
    def __init__(self) -> None:
        self._audio = AudioRepository()

    def upload_audio(self, client, user_id: str, filename: str, audio_bytes: bytes) -> AudioSchema:
        ext = _extension(filename)
        if ext not in ALLOWED_AUDIO_EXTENSIONS:
            raise UnsupportedAudioFormatError(
                f"Unsupported audio format: '.{ext}'. Allowed formats: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}."
            )

        audio = self._audio.insert(client, AudioSchema(id=generate_id(), user_id=user_id, filename=filename))

        storage_dir = Path(get_settings().document_storage_dir) / "audio"
        storage_path = storage_dir / f"{audio.id}.{ext}"
        try:
            storage_dir.mkdir(parents=True, exist_ok=True)
            storage_path.write_bytes(audio_bytes)
        except Exception:
            self._audio.update_status(client, audio.id, "failed")
            return self._audio.get_by_id(client, audio.id)

        self._audio.update_storage_path(client, audio.id, str(storage_path))
        self._audio.update_status(client, audio.id, "ready")
        return self._audio.get_by_id(client, audio.id)

    def get_playable(self, client, user_id: str, audio_id: str) -> AudioSchema:
        audio = self._audio.get_by_id(client, audio_id)
        if audio is None or audio.user_id != user_id:
            raise not_found("Audio track not found.")
        if not audio.storage_path or not Path(audio.storage_path).exists():
            raise AudioStorageMissingError("This audio track has no file available to stream.")
        return audio

    def delete_audio(self, client, user_id: str, audio_id: str) -> None:
        audio = self._audio.get_by_id(client, audio_id)
        if audio is None or audio.user_id != user_id:
            raise not_found("Audio track not found.")
        self._audio.soft_delete(client, audio_id)
