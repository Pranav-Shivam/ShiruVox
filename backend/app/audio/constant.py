# Not sourced from core.utils.tables: that module is a shared file owned by
# other in-flight work, so this table name is kept self-contained here rather
# than adding a new constant to it.
SCHEMA_NAME = "public"
AUDIO_TABLE = f"{SCHEMA_NAME}.shiruvox_audio"

# Playback-only formats the <audio> element and this API are expected to
# support. Anything else is rejected at upload time with a 400.
ALLOWED_AUDIO_EXTENSIONS = {"mp3", "wav", "flac", "ogg", "m4a", "aac", "webm", "opus"}

AUDIO_CONTENT_TYPES: dict[str, str] = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "flac": "audio/flac",
    "ogg": "audio/ogg",
    "m4a": "audio/mp4",
    "aac": "audio/aac",
    "webm": "audio/webm",
    "opus": "audio/opus",
}
