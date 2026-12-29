"""Helpers for interpreting ranked product revenue concentration."""

import math


def minimum_covering_count(cumulative_share, target=0.8):
    """Return the smallest ranked prefix that reaches the target share.

    cumulative_share must be in ascending order, as produced by the KPI
    notebook's cumulative sum of positive revenue shares.
    """
    if not math.isfinite(target) or not 0 < target <= 1:
        raise ValueError("Target share must be in (0, 1]")
    if cumulative_share.empty:
        raise ValueError("Cannot measure concentration without products")
    if cumulative_share.isna().any() or not cumulative_share.is_monotonic_increasing:
        raise ValueError("Cumulative shares must be nonmissing and increasing")
    index = int(cumulative_share.searchsorted(target, side="left"))
    if index == len(cumulative_share):
        raise ValueError("Cumulative shares do not reach the target")
    return index + 1
