from dataclasses import dataclass

from app.ai.providers.base import (
    EmbeddingProvider,
    ExtractionProvider,
    InsightProvider,
    SentimentProvider,
)
from app.ai.providers.gemini import (
    GeminiEmbeddingProvider,
    GeminiExtractionProvider,
    GeminiInsightProvider,
)
from app.ai.providers.local import (
    LocalEmbeddingProvider,
    LocalExtractionProvider,
    LocalInsightProvider,
    LocalSentimentProvider,
)
from app.ai.types import AIPolicyConfig
from app.core.config import settings


@dataclass(frozen=True)
class ProviderBundle:
    sentiment: SentimentProvider
    extraction: ExtractionProvider
    embedding: EmbeddingProvider
    insight: InsightProvider
    external_ai_used: bool


def build_provider_bundle(
    policy: AIPolicyConfig,
    *,
    prefer_external: bool = False,
) -> ProviderBundle:
    """Resolve AI providers strictly respecting the organization's data-processing policy.

    External providers are NEVER selected unless:
      1. policy.allow_external_ai is explicitly True
      2. the provider name is explicitly listed in policy.allowed_providers
      3. the API key is configured in runtime settings
    """
    gemini_allowed = (
        policy.allow_external_ai
        and "gemini" in policy.allowed_providers
        and bool(settings.GEMINI_API_KEY)
    )

    if prefer_external and gemini_allowed and settings.GEMINI_API_KEY:
        return ProviderBundle(
            sentiment=LocalSentimentProvider(),
            extraction=GeminiExtractionProvider(settings.GEMINI_API_KEY, settings.GEMINI_MODEL),
            embedding=GeminiEmbeddingProvider(
                settings.GEMINI_API_KEY, settings.GEMINI_EMBEDDING_MODEL
            ),
            insight=GeminiInsightProvider(settings.GEMINI_API_KEY, settings.GEMINI_MODEL),
            external_ai_used=True,
        )

    return ProviderBundle(
        sentiment=LocalSentimentProvider(),
        extraction=LocalExtractionProvider(),
        embedding=LocalEmbeddingProvider(settings.LOCAL_EMBEDDING_DIMENSIONS),
        insight=LocalInsightProvider(),
        external_ai_used=False,
    )
