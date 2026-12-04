"""Metric definitions shared by the analyzer, comparisons, and aggregation.

Directions are diagnostic tendencies, not acceptance criteria. In particular,
size, churn and function counts have no universally desirable direction.
"""

METRICS = {
    "physical_loc": ("lines", "neutral"),
    "source_bytes": ("bytes", "neutral"),
    "nloc": ("lines", "neutral"),
    "token_count": ("tokens", "neutral"),
    "function_count": ("functions", "neutral"),
    "cc_total": ("paths", "neutral"),
    "cc_mean": ("paths/function", "lower"),
    "cc_max": ("paths/function", "lower"),
    "cc_p90": ("paths/function", "lower"),
    "cc_above_threshold_ratio": ("fraction", "lower"),
    "function_nloc_mean": ("lines/function", "lower"),
    "function_nloc_max": ("lines/function", "lower"),
    "function_nloc_p90": ("lines/function", "lower"),
    "parameter_count_mean": ("parameters/function", "lower"),
    "parameter_count_max": ("parameters/function", "lower"),
    "duplicate_token_count": ("tokens", "neutral"),
    "duplicate_token_ratio": ("fraction", "lower"),
    "lexical_token_count": ("tokens", "neutral"),
    "python_sloc": ("lines", "neutral"),
    "python_lloc": ("logical lines", "neutral"),
    "python_comment_ratio": ("fraction", "neutral"),
    "python_nesting_max": ("levels", "lower"),
    "halstead_volume": ("bits", "lower"),
    "halstead_difficulty": ("index", "lower"),
    "halstead_effort": ("index", "lower"),
    "maintainability_index": ("0..100", "higher"),
}


def percentile(values, fraction):
    """Linear interpolation at (n - 1) * fraction; None for an empty sample."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def metric_delta(before, after, direction):
    if before is None or after is None:
        return {"before": before, "after": after, "delta": None,
                "relative_delta": None, "direction": direction, "improved": None}
    delta = after - before
    improved = None if direction == "neutral" else (
        delta < -1e-9 if direction == "lower" else delta > 1e-9
    )
    return {"before": before, "after": after, "delta": delta,
            "relative_delta": delta / abs(before) if before != 0 else None,
            "direction": direction, "improved": improved}
