from pydantic import BaseModel


class OllamaRecommendationResponse(BaseModel):
    model: str
    vram_mb: int | None
