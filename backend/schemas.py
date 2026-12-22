from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


Modality = Literal["text", "audio", "image", "video"]
TaskType = Literal[
    "chat",
    "qa",
    "translation",
    "code",
    "summarise",
    "stt",
    "tts",
    "image_understanding",
    "image_generation",
    "video_generation",
    "video_summarise",
]


class ModelInfo(BaseModel):
    id: str
    provider_id: str
    name: str
    tasks: list[str]
    source: Literal["api", "config"] = "config"
    cost_per_1m_in: float = 0.0
    cost_per_1m_out: float = 0.0
    cost_per_unit: float = 0.0
    unit_type: str = "tokens"
    speed_score: int = 80


class ProviderInfo(BaseModel):
    id: str
    name: str
    group: str
    configured: bool
    status: Literal["Configured", "Not configured"]
    env_key: str
    tasks: list[str]
    dynamic_models: bool


class MetricsInfo(BaseModel):
    latency_ms: int
    usage_units: float
    unit_type: str = "tokens"
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0


class ExecutionRequest(BaseModel):
    modality: Modality
    task: TaskType
    provider: str = Field(..., description="Provider ID or 'auto:cheapest' / 'auto:fastest'")
    model: Optional[str] = None
    prompt: str = ""
    system_prompt: Optional[str] = None
    target_language: Optional[str] = None
    word_limit: int = Field(default=100, ge=25, le=500)
    media_b64: Optional[str] = None
    media_mime: Optional[str] = None
    media_filename: Optional[str] = None
    simulate_failure: Optional[Literal["rate_limit", "timeout", "missing_key"]] = None


class ExecutionResponse(BaseModel):
    id: str
    modality: Modality
    task: TaskType
    requested_provider: str
    requested_model: str
    provider_used: str
    model_used: str
    output_text: str = ""
    media_url: Optional[str] = None
    media_mime: Optional[str] = None
    word_count: int = 0
    metrics: MetricsInfo
    fallback_triggered: bool = False
    fallback_reason: Optional[str] = None
    routing_note: Optional[str] = None
    created_at: str


class CompareTarget(BaseModel):
    provider: str
    model: Optional[str] = None


class CompareRequest(BaseModel):
    modality: Modality
    task: TaskType
    prompt: str = ""
    system_prompt: Optional[str] = None
    target_language: Optional[str] = None
    word_limit: int = Field(default=100, ge=25, le=500)
    media_b64: Optional[str] = None
    media_mime: Optional[str] = None
    media_filename: Optional[str] = None
    targets: list[CompareTarget] = Field(..., min_length=1)


class CompareResponse(BaseModel):
    compare_id: str
    results: list[ExecutionResponse]
    fastest_index: Optional[int] = None
    cheapest_index: Optional[int] = None


class SummariseRequest(BaseModel):
    text: str = Field(..., min_length=1)
    word_limit: int = Field(default=100, ge=25, le=500)
    provider: str = "auto:fastest"
    model: Optional[str] = None


class SummariseResponse(BaseModel):
    summary: str
    word_count: int
    target_words: int
    within_tolerance: bool
    passes_used: int
    provider_used: str
    model_used: str
    fallback_triggered: bool = False
    fallback_reason: Optional[str] = None
    metrics: MetricsInfo


class ChainRequest(BaseModel):
    audio_b64: Optional[str] = None
    audio_mime: Optional[str] = None
    text_fallback: Optional[str] = None
    word_limit: int = Field(default=50, ge=25, le=500)
    stt_provider: str = "auto:fastest"
    summary_provider: str = "auto:fastest"
    image_provider: str = "auto:fastest"
    video_provider: str = "auto:fastest"


class ChainStepResult(BaseModel):
    step: str
    provider_used: str
    model_used: str
    output_text: str = ""
    media_url: Optional[str] = None
    media_mime: Optional[str] = None
    word_count: int = 0
    metrics: MetricsInfo
    fallback_triggered: bool = False
    fallback_reason: Optional[str] = None


class ChainResponse(BaseModel):
    chain_id: str
    steps: list[ChainStepResult]
    total_latency_ms: int
    total_cost_usd: float


class HistoryItem(BaseModel):
    id: str
    created_at: str
    mode: str
    modality: str
    task: str
    prompt: str
    provider_used: str
    model_used: str
    output_text: str
    media_url: Optional[str] = None
    word_count: int
    latency_ms: int
    usage_units: float
    unit_type: str
    estimated_cost_usd: float
    fallback_triggered: bool
    fallback_reason: Optional[str] = None
    extra: Optional[dict[str, Any]] = None
