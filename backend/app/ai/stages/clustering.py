from __future__ import annotations

import math
from collections import Counter
from uuid import UUID

from app.ai.types import ClusterResult, RecordAnalysisResult


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def cluster_feedback_embeddings(
    *,
    analyses: list[RecordAnalysisResult],
    embeddings_by_id: dict[UUID, list[float]],
    similarity_threshold: float = 0.45,
) -> list[ClusterResult]:
    """Deterministic greedy cosine-centroid clustering (no external ML runtime required)."""
    if not analyses:
        return []

    clusters: list[dict] = []

    for analysis in analyses:
        vec = embeddings_by_id.get(analysis.feedback_record_id)
        if not vec:
            continue

        best_idx = -1
        best_sim = -1.0
        for idx, cluster in enumerate(clusters):
            sim = cosine_similarity(vec, cluster["centroid"])
            if sim > best_sim:
                best_sim = sim
                best_idx = idx

        if best_idx >= 0 and best_sim >= similarity_threshold:
            target = clusters[best_idx]
            target["items"].append((analysis, vec, best_sim))
            # Update running centroid
            count = len(target["items"])
            dims = len(vec)
            target["centroid"] = [
                sum(item[1][d] for item in target["items"]) / count for d in range(dims)
            ]
        else:
            clusters.append(
                {
                    "centroid": list(vec),
                    "items": [(analysis, vec, 1.0)],
                }
            )

    results: list[ClusterResult] = []
    for cluster in clusters:
        items: list[tuple[RecordAnalysisResult, list[float], float]] = cluster["items"]
        member_analyses = [x[0] for x in items]
        topic_counts = Counter(t for a in member_analyses for t in a.extraction.topics)
        keywords = [t for t, _ in topic_counts.most_common(5)]

        sentiment_counts = dict(Counter(a.sentiment.sentiment for a in member_analyses))
        scores = [a.sentiment.score for a in member_analyses]
        avg_score = round(sum(scores) / len(scores), 4) if scores else None

        # Sort representatives by similarity to cluster centroid
        sorted_reps = sorted(items, key=lambda x: x[2], reverse=True)
        rep_ids = [x[0].feedback_record_id for x in sorted_reps[:3]]

        label = (
            ", ".join(k.replace("_", " ").title() for k in keywords[:2])
            if keywords
            else "General Feedback"
        )
        results.append(
            ClusterResult(
                label=label[:200],
                keywords=keywords,
                feedback_ids=[a.feedback_record_id for a in member_analyses],
                sentiment_counts=sentiment_counts,
                avg_sentiment_score=avg_score,
                representative_feedback_ids=rep_ids,
            )
        )

    results.sort(key=lambda c: len(c.feedback_ids), reverse=True)
    return results
