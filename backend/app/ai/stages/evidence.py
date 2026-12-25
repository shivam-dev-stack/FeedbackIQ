from __future__ import annotations

from collections import defaultdict
from typing import Literal
from uuid import UUID

from app.ai.types import EvidenceLinkDraft, RecommendationDraft, RecordAnalysisResult


def _compute_priority(
    negative_count: int, total_analyzed: int, avg_rating: float | None
) -> Literal["low", "medium", "high", "critical"]:
    share = negative_count / max(total_analyzed, 1)
    if (negative_count >= 5 and share >= 0.4) or (avg_rating is not None and avg_rating <= 2.0 and negative_count >= 3):
        return "critical"
    if negative_count >= 3 or share >= 0.25:
        return "high"
    if negative_count >= 2 or share >= 0.15:
        return "medium"
    return "low"


def _compute_grounded_confidence(
    supporting_count: int, avg_relevance: float
) -> float | None:
    """Transparent confidence grounded purely in supporting record count and relevance."""
    if supporting_count <= 0:
        return None
    support_factor = min(supporting_count, 10) / 10.0
    return round(min(1.0, support_factor * 0.6 + avg_relevance * 0.4), 4)


def build_grounded_recommendations(
    *,
    analyses: list[RecordAnalysisResult],
    ratings_by_id: dict[UUID, float | None],
    max_recommendations: int = 8,
) -> list[RecommendationDraft]:
    """Build recommendations strictly backed by real supporting feedback records.

    Never emits a recommendation without at least one supporting evidence link.
    Never fabricates dollar/percentage business impact figures.
    """
    total_analyzed = len(analyses)
    if total_analyzed == 0:
        return []

    by_topic_neg: dict[str, list[RecordAnalysisResult]] = defaultdict(list)
    by_topic_pos: dict[str, list[RecordAnalysisResult]] = defaultdict(list)

    for analysis in analyses:
        for topic in set(analysis.extraction.topics):
            if analysis.sentiment.sentiment in ("negative", "mixed"):
                by_topic_neg[topic].append(analysis)
            elif analysis.sentiment.sentiment == "positive":
                by_topic_pos[topic].append(analysis)

    drafts: list[RecommendationDraft] = []
    ranked_topics = sorted(
        by_topic_neg.items(),
        key=lambda kv: len(kv[1]),
        reverse=True,
    )

    for topic, neg_items in ranked_topics[:max_recommendations]:
        if not neg_items:
            continue

        evidence: list[EvidenceLinkDraft] = []
        relevance_scores: list[float] = []

        for item in neg_items:
            # Measure deterministic relevance from aspect match + negative polarity strength
            has_aspect = any(a.aspect == topic for a in item.extraction.aspects)
            polarity_strength = max(0.0, 1.0 - item.sentiment.score)
            relevance = round(min(1.0, (0.65 if has_aspect else 0.45) + 0.35 * polarity_strength), 4)
            relevance_scores.append(relevance)
            evidence.append(
                EvidenceLinkDraft(
                    feedback_record_id=item.feedback_record_id,
                    evidence_type="supporting",
                    relevance_score=relevance,
                    rationale=f"Flagged '{topic}' with {item.sentiment.sentiment} sentiment (score={item.sentiment.score:.2f}).",
                )
            )

        # Include contradicting positive evidence when present for transparency
        for pos_item in by_topic_pos.get(topic, [])[:3]:
            evidence.append(
                EvidenceLinkDraft(
                    feedback_record_id=pos_item.feedback_record_id,
                    evidence_type="contradicting",
                    relevance_score=round(min(1.0, pos_item.sentiment.score), 4),
                    rationale=f"Positive counter-signal on '{topic}' (score={pos_item.sentiment.score:.2f}).",
                )
            )

        supporting_count = len(neg_items)
        # Hard guard: never emit recommendation without supporting evidence
        if supporting_count == 0 or not any(e.evidence_type == "supporting" for e in evidence):
            continue

        topic_ratings = [
            float(ratings_by_id[item.feedback_record_id])
            for item in neg_items
            if ratings_by_id.get(item.feedback_record_id) is not None
        ]
        avg_rating = (
            round(sum(topic_ratings) / len(topic_ratings), 2) if topic_ratings else None
        )
        share_pct = round((supporting_count / total_analyzed) * 100.0, 1)
        avg_rel = sum(relevance_scores) / len(relevance_scores)

        impact_parts = [
            f"Observed in {supporting_count} of {total_analyzed} analyzed record(s) ({share_pct}%)"
        ]
        if avg_rating is not None:
            impact_parts.append(f"average rating {avg_rating}/5")
        if by_topic_pos.get(topic):
            impact_parts.append(f"{len(by_topic_pos[topic])} positive counter-example(s)")
        impact_estimation = "; ".join(impact_parts) + "."

        title_topic = topic.replace("_", " ").title()
        sample_improvements = [
            imp for item in neg_items for imp in item.extraction.improvements
        ][:2]
        detail_suffix = (
            f" Customer improvement mentions: {' | '.join(sample_improvements)}"
            if sample_improvements
            else " Review the linked feedback records to diagnose root causes."
        )

        drafts.append(
            RecommendationDraft(
                title=f"Address recurring {title_topic.lower()} issues",
                description=(
                    f"{supporting_count} customer feedback record(s) expressed negative or mixed "
                    f"sentiment regarding {title_topic.lower()}.{detail_suffix}"
                ),
                category=topic[:100],
                priority=_compute_priority(supporting_count, total_analyzed, avg_rating),
                impact_estimation=impact_estimation,
                confidence_score=_compute_grounded_confidence(supporting_count, avg_rel),
                evidence=evidence,
                is_model_generated=True,
            )
        )

    return drafts
