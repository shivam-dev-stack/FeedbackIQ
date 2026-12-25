from typing import Protocol

from app.ai.types import (
    ClusterResult,
    ExtractionResult,
    InsightSummaryResult,
    RecordAnalysisResult,
    SentimentResult,
    TrendItem,
)


class SentimentProvider(Protocol):
    provider_name: str
    model_name: str

    def analyze_sentiment(self, text: str, rating: float | None = None) -> SentimentResult: ...


class ExtractionProvider(Protocol):
    provider_name: str
    model_name: str

    def extract(self, text: str, sentiment: SentimentResult) -> ExtractionResult: ...


class EmbeddingProvider(Protocol):
    provider_name: str
    model_name: str
    dimensions: int

    def embed_texts(self, texts: list[str]) -> list[list[float]]: ...


class InsightProvider(Protocol):
    provider_name: str
    model_name: str

    def generate_insights(
        self,
        *,
        analyses: list[RecordAnalysisResult],
        clusters: list[ClusterResult],
        trends: list[TrendItem],
        ratings_by_id: dict,
    ) -> InsightSummaryResult: ...
