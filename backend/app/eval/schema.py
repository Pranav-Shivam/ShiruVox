"""Pydantic mirror of eval/results/run.schema.json (schema_version 1)."""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

RUN_ID_PATTERN = r"^[A-Za-z0-9_.-]+$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Scores(_Strict):
    faithfulness: Optional[float] = Field(ge=0, le=1)
    context_precision: Optional[float] = Field(ge=0, le=1)
    context_recall: Optional[float] = Field(ge=0, le=1)
    answer_relevancy: Optional[float] = Field(ge=0, le=1)


class Dataset(_Strict):
    path: str
    sha256: str
    n_items: int = Field(ge=1)


class Config(_Strict):
    name: str
    mode: Literal["hybrid", "vector", "keyword"]
    use_hyde: bool
    rrf_k: int = Field(ge=1)
    overfetch: Optional[int]
    n_results: int = Field(ge=1)
    generation_model: str


class Judge(_Strict):
    model: str
    method: str
    rubric_version: str


class Metrics(_Strict):
    aggregate: Scores
    by_surface: dict[str, Scores]


class Latency(_Strict):
    mean_ms: float
    p50_ms: float
    p95_ms: float


class Cost(_Strict):
    generation_tokens_in: int = Field(ge=0)
    generation_tokens_out: int = Field(ge=0)
    judge_calls: int = Field(ge=0)


class Sample(_Strict):
    id: str
    surface: Literal["document_chat", "youtube_chat", "study"]
    source_type: Literal["document", "video"]
    source_id: str
    difficulty: str
    question: str
    ground_truth: str
    contexts: list[str]
    answer: str
    scores: Scores
    latency_ms: float


class Run(_Strict):
    schema_version: Literal[1]
    run_id: str = Field(pattern=RUN_ID_PATTERN)
    created_at: str
    git_sha: str
    dataset: Dataset
    config: Config
    judge: Judge
    metrics: Metrics
    latency: Latency
    cost: Cost
    samples: list[Sample] = Field(min_length=1)
