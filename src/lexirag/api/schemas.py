"""Contrats de l'API LexiRAG."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, computed_field, model_validator


from lexirag.rag.disclaimer import WARNINGS


Language = Literal["fr", "ar"]
Seconds = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Similarity = Annotated[float, Field(ge=-1.000001, le=1.000001, allow_inf_nan=False)]


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    language: Literal["auto", "fr", "ar"] = "auto"


class Page(BaseModel):
    number: int = Field(ge=1)
    label: str
    url: HttpUrl


class Passage(BaseModel):
    title: str
    law: str
    article: str
    similarity: Similarity
    pages: list[Page]


class Citation(Passage):
    source: int = Field(ge=1)
    language: Language
    quote: str = Field(min_length=1)


class SourceNote(BaseModel):
    text: str
    url: HttpUrl


class Prediction(BaseModel):
    status: Literal["answered", "refused"]
    reason: Literal["below_threshold", "evidence_not_verified", "outside_jurisdiction", "translation_not_verified"] | None
    language: Language
    answer: str = Field(min_length=1)
    citations: list[Citation]
    notes: list[SourceNote]
    retrieved: list[Passage]
    best_similarity: Similarity | None
    retrieval_seconds: Seconds
    generation_seconds: Seconds
    total_seconds: Seconds
    model_version: str
    api_seconds: Seconds

    @computed_field
    @property
    def disclaimer(self) -> str:
        return WARNINGS[self.language]

    @model_validator(mode="after")
    def consistent_evidence(self):
        if self.status == "answered" and (not self.citations or self.reason is not None):
            raise ValueError("Une réponse exige une citation et aucun motif de refus.")
        if self.status == "refused" and (self.citations or self.reason is None):
            raise ValueError("Un refus exige un motif et aucune citation.")
        return self


class ModelInfo(BaseModel):
    name: str
    alias: Literal["champion"] = "champion"
    version: str
    generator: str
    embedding_model: str
    generator_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    embedding_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    corpus_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    threshold: Similarity
    top_k: int = Field(ge=1, le=8)


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    services: dict[str, Literal["up", "down"]]


class Readiness(BaseModel):
    status: Literal["ready"] = "ready"
    model_version: str


class ErrorBody(BaseModel):
    code: str
    message: str


class MetricsReport(BaseModel):
    uptime_seconds: Seconds
    requests_total: int
    requests_by_status: dict[str, int]
    predictions_total: int
    predictions_answered: int
    predictions_refused: int
    prediction_mean_seconds: Seconds
    prediction_max_seconds: Seconds
