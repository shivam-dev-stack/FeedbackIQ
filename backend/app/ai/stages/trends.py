from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.ai.types import RecordAnalysisResult, TrendItem


def detect_trends(
    *,
    analyses: list[RecordAnalysisResult],
    timestamps_by_id: dict[UUID, datetime | None],
    window_days: int = 14,
) -> list[TrendItem]:
    """Compare topic mention volume between the recent window and the preceding window."""
    if not analyses:
        return []

    dated_pairs: list[tuple[RecordAnalysisResult, datetime]] = []
    for a in analyses:
        ts = timestamps_by_id.get(a.feedback_record_id)
        if ts is not None:
            norm_ts = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
            dated_pairs.append((a, norm_ts))

    if not dated_pairs:
        return []

    window_end = max(ts for _, ts in dated_pairs)
    window_mid = window_end - timedelta(days=window_days)
    window_start = window_mid - timedelta(days=window_days)

    curr_counts: Counter[str] = Counter()
    prev_counts: Counter[str] = Counter()
    curr_neg: Counter[str] = Counter()
    topic_seen: set[str] = set()

    for a, ts in dated_pairs:
        for topic in set(a.extraction.topics):
            topic_seen.add(topic)
            if ts >= window_mid:
                curr_counts[topic] += 1
                if a.sentiment.sentiment == "negative":
                    curr_neg[topic] += 1
            elif ts >= window_start:
                prev_counts[topic] += 1

    trends: list[TrendItem] = []
    for topic in sorted(topic_seen):
        curr = curr_counts[topic]
        prev = prev_counts[topic]
        if curr == 0 and prev == 0:
            continue

        if prev == 0 and curr > 0:
            direction = "new"
            delta_ratio = None
        else:
            delta_ratio = round((curr - prev) / prev, 4)
            if delta_ratio >= 0.25:
                direction = "rising"
            elif delta_ratio <= -0.25:
                direction = "falling"
            else:
                direction = "stable"

        negative_share = round(curr_neg[topic] / curr, 4) if curr > 0 else None
        trends.append(
            TrendItem(
                topic=topic[:150],
                window_start=window_mid,
                window_end=window_end,
                current_count=curr,
                previous_count=prev,
                delta_ratio=delta_ratio,
                direction=direction,
                negative_share=negative_share,
            )
        )

    trends.sort(key=lambda t: (t.current_count, t.negative_share or 0.0), reverse=True)
    return trends
