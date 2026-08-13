"""ICP fit scoring helpers."""

PRIORITY_THRESHOLD = 70


def parse_icp_score(raw) -> int:
    """Coerce the LLM's icp_fit_score into a clamped 0-100 int."""
    try:
        score = int(raw)
    except (TypeError, ValueError):
        return 0
    return max(0, min(100, score))


def is_priority(score: int, threshold: int = PRIORITY_THRESHOLD) -> bool:
    return score >= threshold
