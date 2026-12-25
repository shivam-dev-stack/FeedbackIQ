from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

from app.ai.stages.evidence import build_grounded_recommendations
from app.ai.types import (
    AspectSentiment,
    ClusterResult,
    ExtractionResult,
    InsightSummaryResult,
    RecordAnalysisResult,
    SentimentLabel,
    SentimentResult,
    TrendItem,
)

TOKEN_RE = re.compile(r"[a-z][a-z0-9'-]{1,}")

POSITIVE_WORDS = frozenset({
    "amazing", "awesome", "clean", "easy", "excellent", "fast", "friendly", "good",
    "great", "helpful", "intuitive", "love", "loved", "nice", "quick", "reliable",
    "responsive", "seamless", "simple", "smooth", "solid", "super", "wonderful",
    "impressive", "useful", "clear", "accurate", "efficient", "affordable", "best",
})

NEGATIVE_WORDS = frozenset({
    "bad", "broken", "bug", "bugs", "buggy", "confusing", "crash", "crashes", "crashing",
    "difficult", "disappointing", "error", "errors", "expensive", "fail", "failed",
    "failing", "frustrating", "hard", "hate", "horrible", "issue", "issues", "lag",
    "laggy", "missing", "poor", "problem", "problems", "slow", "stuck", "terrible",
    "timeout", "unable", "unusable", "worst", "wrong", "annoying", "outage",
})

NEGATIONS = frozenset({"not", "no", "never", "hardly", "barely", "without", "didn't", "don't", "doesn't", "can't", "cannot", "isn't", "aren't", "wasn't", "weren't"})

EMOTION_LEXICON: dict[str, frozenset[str]] = {
    "joy": frozenset({"love", "loved", "amazing", "awesome", "wonderful", "delighted", "happy", "great"}),
    "frustration": frozenset({"frustrating", "annoying", "stuck", "confusing", "slow", "crash", "broken", "bug", "laggy"}),
    "anger": frozenset({"hate", "horrible", "terrible", "worst", "unacceptable", "scam", "outraged"}),
    "trust": frozenset({"reliable", "helpful", "responsive", "accurate", "seamless", "solid"}),
    "urgency": frozenset({"urgent", "immediately", "asap", "blocker", "critical", "outage", "down"}),
}

ASPECT_KEYWORDS: dict[str, frozenset[str]] = {
    "pricing": frozenset({"price", "pricing", "expensive", "cost", "billing", "subscription", "refund", "plan", "invoice", "charge"}),
    "performance": frozenset({"slow", "fast", "speed", "lag", "laggy", "loading", "load", "latency", "timeout", "performance", "freeze"}),
    "reliability": frozenset({"bug", "bugs", "buggy", "crash", "crashes", "crashing", "error", "errors", "broken", "outage", "down", "fail", "failed"}),
    "usability": frozenset({"ui", "ux", "interface", "design", "layout", "confusing", "intuitive", "easy", "navigation", "clean", "workflow", "button"}),
    "support": frozenset({"support", "help", "response", "ticket", "agent", "service", "team", "staff", "reply"}),
    "onboarding": frozenset({"onboarding", "setup", "install", "getting", "started", "signup", "tutorial", "docs", "documentation", "guide"}),
    "features": frozenset({"feature", "features", "missing", "export", "import", "integration", "integrations", "dark", "mode", "api", "dashboard", "filter", "search", "report"}),
    "security": frozenset({"security", "privacy", "permission", "permissions", "role", "login", "auth", "sso", "password", "token"}),
    "mobile": frozenset({"mobile", "ios", "android", "phone", "app", "tablet"}),
}

STOPWORDS = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "have", "has", "had", "was", "were",
    "are", "but", "not", "you", "your", "our", "they", "them", "their", "its", "can", "will",
    "would", "could", "should", "very", "really", "just", "more", "some", "been", "being",
    "into", "than", "then", "when", "what", "which", "who", "how", "all", "any", "also",
    "about", "after", "before", "because", "there", "here", "does", "did", "get", "got",
    "like", "use", "using", "used", "need", "needs", "want", "please", "thank", "thanks",
})

IMPROVEMENT_MARKERS = ("should", "need to", "needs to", "would love", "please add", "wish", "could be", "missing", "add ")


def _tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def _split_clauses(text: str) -> list[str]:
    return [c.strip() for c in re.split(r"[.!?\n;]+", text) if c.strip()]


class LocalSentimentProvider:
    provider_name = "local"
    model_name = "lexicon-negation-v1"

    def analyze_sentiment(self, text: str, rating: float | None = None) -> SentimentResult:
        tokens = _tokenize(text)
        pos_hits = 0
        neg_hits = 0
        positives: list[str] = []
        negatives: list[str] = []

        for idx, tok in enumerate(tokens):
            negated = idx > 0 and tokens[idx - 1] in NEGATIONS
            if tok in POSITIVE_WORDS:
                if negated:
                    neg_hits += 1
                    negatives.append(f"not {tok}")
                else:
                    pos_hits += 1
                    positives.append(tok)
            elif tok in NEGATIVE_WORDS:
                if negated:
                    pos_hits += 1
                    positives.append(f"not {tok}")
                else:
                    neg_hits += 1
                    negatives.append(tok)

        total_hits = pos_hits + neg_hits
        if total_hits > 0:
            lex_score = (pos_hits + 0.5) / (total_hits + 1.0)
        else:
            lex_score = 0.5

        if rating is not None:
            rating_norm = max(0.0, min(1.0, float(rating) / 5.0))
            score = round(0.6 * lex_score + 0.4 * rating_norm if total_hits > 0 else rating_norm, 4)
        else:
            score = round(lex_score, 4)

        sentiment: SentimentLabel
        if pos_hits > 0 and neg_hits > 0 and abs(pos_hits - neg_hits) <= 1:
            sentiment = "mixed"
        elif score >= 0.62:
            sentiment = "positive"
        elif score <= 0.38:
            sentiment = "negative"
        else:
            sentiment = "neutral"

        token_set = set(tokens)
        emotions = sorted(
            emotion for emotion, words in EMOTION_LEXICON.items() if token_set & words
        )

        # Deduplicate while preserving order
        pos_phrases = list(dict.fromkeys(positives))[:6]
        neg_phrases = list(dict.fromkeys(negatives))[:6]

        return SentimentResult(
            sentiment=sentiment,
            score=score,
            emotions=emotions,
            positives=pos_phrases,
            negatives=neg_phrases,
        )


class LocalExtractionProvider:
    provider_name = "local"
    model_name = "aspect-topic-rules-v1"

    def extract(self, text: str, sentiment: SentimentResult) -> ExtractionResult:
        clauses = _split_clauses(text)
        tokens = _tokenize(text)
        token_set = set(tokens)

        topics: list[str] = []
        aspects: list[AspectSentiment] = []

        for aspect, keywords in ASPECT_KEYWORDS.items():
            if token_set & keywords:
                topics.append(aspect)
                matching_clause = next(
                    (c for c in clauses if set(_tokenize(c)) & keywords),
                    text,
                )
                clause_sent = LocalSentimentProvider().analyze_sentiment(matching_clause)
                aspects.append(
                    AspectSentiment(
                        aspect=aspect,
                        sentiment=clause_sent.sentiment,
                        evidence_snippet=matching_clause[:240],
                    )
                )

        if not topics:
            freq = Counter(t for t in tokens if len(t) >= 4 and t not in STOPWORDS)
            topics = [word for word, _ in freq.most_common(3)]

        lower_clauses = [(c, c.lower()) for c in clauses]
        improvements = [
            c[:240]
            for c, lc in lower_clauses
            if any(marker in lc for marker in IMPROVEMENT_MARKERS)
        ][:5]
        suggestions = [
            c[:240]
            for c, lc in lower_clauses
            if any(k in lc for k in ("suggest", "recommend", "would love", "please add", "wish"))
        ][:5]

        summary_prefix = f"{sentiment.sentiment.capitalize()} feedback"
        topic_str = f" regarding {', '.join(topics[:3])}" if topics else ""
        first_sentence = clauses[0][:160] if clauses else text[:160]
        summary = f"{summary_prefix}{topic_str}: {first_sentence}"

        return ExtractionResult(
            topics=topics[:6],
            aspects=aspects[:6],
            improvements=improvements,
            suggestions=suggestions,
            summary=summary,
            raw_output={"method": "local_deterministic_rules", "topics_detected": topics[:6]},
        )


class LocalEmbeddingProvider:
    """Deterministic L2-normalized feature-hashing embeddings (zero external calls, works offline)."""

    provider_name = "local"

    def __init__(self, dimensions: int = 64) -> None:
        self.dimensions = dimensions
        self.model_name = f"hashed-ngram-v1-{dimensions}d"

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dimensions
            tokens = [t for t in _tokenize(text) if t not in STOPWORDS]
            features = list(tokens) + [
                f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)
            ]
            for feat in features:
                digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
                idx = int.from_bytes(digest[:4], "little") % self.dimensions
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign

            norm = math.sqrt(sum(v * v for v in vec))
            if norm > 0:
                vec = [round(v / norm, 6) for v in vec]
            vectors.append(vec)
        return vectors


class LocalInsightProvider:
    provider_name = "local"
    model_name = "evidence-grounded-rules-v1"

    def generate_insights(
        self,
        *,
        analyses: list[RecordAnalysisResult],
        clusters: list[ClusterResult],
        trends: list[TrendItem],
        ratings_by_id: dict,
    ) -> InsightSummaryResult:
        total = len(analyses)
        if total == 0:
            return InsightSummaryResult(
                executive_summary="No feedback records were available for analysis in this run.",
                recommendations=[],
                raw_output={"total_analyzed": 0},
            )

        counts = Counter(a.sentiment.sentiment for a in analyses)
        topic_counts = Counter(t for a in analyses for t in a.extraction.topics)
        top_topics = [t for t, _ in topic_counts.most_common(3)]
        rising = [tr.topic for tr in trends if tr.direction in ("rising", "new")][:3]

        parts = [
            f"Analyzed {total} feedback record{'s' if total != 1 else ''}: "
            f"{counts['positive']} positive, {counts['neutral']} neutral, "
            f"{counts['negative']} negative, and {counts['mixed']} mixed."
        ]
        if top_topics:
            parts.append(f"Most discussed topics: {', '.join(top_topics)}.")
        if rising:
            parts.append(f"Emerging or rising topics: {', '.join(rising)}.")

        recommendations = build_grounded_recommendations(
            analyses=analyses,
            ratings_by_id=ratings_by_id,
        )

        return InsightSummaryResult(
            executive_summary=" ".join(parts),
            recommendations=recommendations,
            raw_output={
                "total_analyzed": total,
                "sentiment_counts": dict(counts),
                "top_topics": top_topics,
                "rising_topics": rising,
            },
        )
