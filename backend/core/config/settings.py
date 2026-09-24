from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:5173"]
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    ollama_host: str = Field(default="http://localhost:11434", validation_alias="SHIRUVOX_OLLAMA_HOST")
    llm_default_provider: str = "openai"
    llm_openai_default_model: str = "gpt-5-mini"
    llm_anthropic_default_model: str = "claude-haiku-4-5"
    llm_gemini_default_model: str = "gemini-2.5-flash"
    llm_ollama_default_model: str = "phi4-mini:3.8b"
    embedding_provider: str = "openai"
    embedding_model: str = "nomic-embed-text"
    embedding_openai_model: str = "text-embedding-3-small"
    embedding_gemini_model: str = "gemini-embedding-001"
    chroma_persist_dir: str = "./data/chroma"
    document_storage_dir: str = "./data/uploads"
    stt_service_url: str = Field(default="http://localhost:8101", validation_alias="SHIRUVOX_STT_SERVICE_URL")
    tts_service_url: str = Field(default="http://localhost:8102", validation_alias="SHIRUVOX_TTS_SERVICE_URL")
    youtube_whisper_fallback_enabled: bool = Field(
        default=True, validation_alias="YOUTUBE_WHISPER_FALLBACK_ENABLED"
    )
    voice_web_search_provider: str = "duckduckgo"  # duckduckgo | tavily | searxng
    voice_tavily_api_key: Optional[str] = None
    voice_searxng_url: str = "http://localhost:8080"
    voice_code_exec_enabled: bool = True
    voice_code_exec_timeout_s: int = 30
    voice_files_root: str = "./data/voice_files"
    voice_vision_model: str = "qwen2.5vl:7b"
    voice_browser_enabled: bool = True
    voice_browser_headless: bool = True
    voice_wake_word_enabled: bool = True
    voice_wake_word_model_path: Optional[str] = None
    voice_wake_word_threshold: float = 0.5
    voice_vad_activation_threshold: float = 0.5
    voice_vad_min_silence_ms: int = 700
    voice_sample_rate: int = 16_000
    voice_frame_ms: int = 20
    ocr_service_url: str = Field(default="http://localhost:8100", validation_alias="SHIRUVOX_OCR_SERVICE_URL")
    ocr_service_timeout_s: int = 120
    eval_results_dir: str = str(Path(__file__).resolve().parents[3] / "eval" / "results")


@lru_cache
def get_settings() -> Settings:
    return Settings()
