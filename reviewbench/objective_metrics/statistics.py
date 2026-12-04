"""Task-macro paired statistics with reproducible task-level bootstrap intervals."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
import random
from statistics import fmean, median

from .metrics import METRICS, percentile
from .report import InputError


def _interval(values, samples, seed):
    if len(values) < 2 or samples == 0:
        return None
    rng = random.Random(seed)
    means = [fmean(rng.choices(values, k=len(values))) for _ in range(samples)]
    return [percentile(means, .025), percentile(means, .975)]


CLOSURE_METRICS = {
    "cc_max": ("paths/function", "lower"),
    "function_nloc_max": ("lines/function", "lower"),
    "nloc_total": ("lines", "neutral"),
    "cc_total": ("paths", "neutral"),
}


def _closure_metric_summary(rows, name, samples, seed):
    tasks = defaultdict(list)
    for index, row in enumerate(rows):
        fc = row.get("file_closure")
        if not isinstance(fc, dict):
            continue
        b_val = (fc.get("before") or {}).get(name)
        a_val = (fc.get("after") or {}).get(name)
        d_val = (fc.get("delta") or {}).get(name)
        if row.get("comparable") and isinstance(d_val, (int, float)) and math.isfinite(d_val) and isinstance(b_val, (int, float)) and isinstance(a_val, (int, float)):
            task = row.get("identity", {}).get("task_id") or row.get("record_id") or f"unknown-{index}"
            tasks[task].append({"before": b_val, "after": a_val, "delta": d_val})
    means = [{field: fmean(item[field] for item in tasks[task]) for field in ("before", "after", "delta")} for task in sorted(tasks)]
    deltas = [item["delta"] for item in means]
    unit, direction = CLOSURE_METRICS[name]
    n_pairs = sum(len(items) for items in tasks.values())
    result = {
        "unit": unit,
        "direction": direction,
        "n_tasks": len(tasks),
        "n_pairs": n_pairs,
        "missing_pairs": len(rows) - n_pairs,
        "mean_before": fmean(item["before"] for item in means) if means else None,
        "mean_after": fmean(item["after"] for item in means) if means else None,
        "mean_delta": fmean(deltas) if deltas else None,
        "median_delta": median(deltas) if deltas else None,
        "mean_delta_ci95": _interval(deltas, samples, seed),
        "improved_rate": None,
        "unchanged_rate": None,
        "regressed_rate": None,
    }
    if deltas and direction != "neutral":
        signed = [delta if direction == "higher" else -delta for delta in deltas]
        result.update(
            improved_rate=sum(d > 1e-9 for d in signed) / len(signed),
            unchanged_rate=sum(abs(d) <= 1e-9 for d in signed) / len(signed),
            regressed_rate=sum(d < -1e-9 for d in signed) / len(signed),
        )
    return result


def _metric_summary(rows, name, samples, seed):
    tasks = defaultdict(list)
    for index, row in enumerate(rows):
        item = row.get("deltas", {}).get(name, {})
        delta = item.get("delta")
        if row.get("comparable") and isinstance(delta, (int, float)) and math.isfinite(delta):
            task = row.get("identity", {}).get("task_id") or row.get("record_id") or f"unknown-{index}"
            tasks[task].append(item)
    # Equal weight per task, not per function, line of code, or repeated attempt.
    means = [{field: fmean(item[field] for item in tasks[task])
              for field in ("before", "after", "delta")} for task in sorted(tasks)]
    deltas = [item["delta"] for item in means]
    direction = METRICS[name][1]
    n_pairs = sum(len(items) for items in tasks.values())
    result = {"unit": METRICS[name][0], "direction": direction, "n_tasks": len(tasks),
              "n_pairs": n_pairs, "missing_pairs": len(rows) - n_pairs,
              "mean_before": fmean(item["before"] for item in means) if means else None,
              "mean_after": fmean(item["after"] for item in means) if means else None,
              "mean_delta": fmean(deltas) if deltas else None,
              "median_delta": median(deltas) if deltas else None,
              "mean_delta_ci95": _interval(deltas, samples, seed),
              "improved_rate": None, "unchanged_rate": None, "regressed_rate": None}
    if deltas and direction != "neutral":
        signed = [delta if direction == "higher" else -delta for delta in deltas]
        result.update(improved_rate=sum(d > 1e-9 for d in signed) / len(signed),
                      unchanged_rate=sum(abs(d) <= 1e-9 for d in signed) / len(signed),
                      regressed_rate=sum(d < -1e-9 for d in signed) / len(signed))
    return result


def aggregate(reports, *, group_by=("model", "language"), bootstrap_samples=1000, seed=0, allow_mixed_versions=False):
    if type(bootstrap_samples) is not int or bootstrap_samples < 0:
        raise InputError("bootstrap_samples must be an integer >= 0")
    if not group_by or any(k not in {"model", "language", "category", "repo"} for k in group_by):
        raise InputError("Invalid or empty group_by")
    if not {"model", "language"} <= set(group_by) or len(set(group_by)) != len(group_by):
        raise InputError("group_by must include model and language once each; optionally add category/repo")
    contracts = {json.dumps({key: row.get(key) for key in
                 ("schema_version", "implementation_version", "implementation_sha256", "python_version", "analyzers", "config")}, sort_keys=True)
                 for row in reports if "deltas" in row}
    if len(contracts) > 1:
        if not allow_mixed_versions:
            raise InputError("Cannot aggregate different analyzer versions/configurations; stratify them separately")
        core_contracts = {
            json.dumps({key: row.get(key) for key in ("schema_version", "config")}, sort_keys=True)
            for row in reports if "deltas" in row
        }
        if len(core_contracts) > 1:
            raise InputError("Cannot aggregate incompatible metric schema_version/config")
    groups = defaultdict(list)
    for row in reports:
        identity = row.get("identity", {})
        key = tuple(str(identity.get(field) or "unknown") for field in group_by)
        groups[key].append(row)
    output = []
    for key, rows in sorted(groups.items()):
        task_counts = Counter(row.get("identity", {}).get("task_id") or row.get("record_id")
                              or f"unknown-{index}" for index, row in enumerate(rows))
        group = {"group": dict(zip(group_by, key)), "records": len(rows),
                 "unique_tasks": len(task_counts), "repeated_task_records": sum(n - 1 for n in task_counts.values()),
                 "status_counts": dict(sorted(Counter(row["status"] for row in rows).items())),
                 "cohorts": {}}
        cohorts = {"all": rows, "recorded_tests_passed": [row for row in rows
                   if row.get("correctness", {}).get("passed") is True and row.get("source_complete") is not False and row.get("scope_ok") is not False],
                   "verified_valid_edits": [row for row in rows
                   if row.get("correctness", {}).get("passed") is True and row.get("source_complete") is not False and row.get("source_changed") is True and row.get("scope_ok") is not False]}
        for cohort, selected in cohorts.items():
            metrics = {}
            for name in METRICS:
                entropy = json.dumps([seed, key, cohort, name], sort_keys=True).encode()
                local_seed = int.from_bytes(sha256(entropy).digest()[:8], "big")
                metrics[name] = _metric_summary(selected, name, bootstrap_samples, local_seed)
            closure_metrics = {}
            for cname in CLOSURE_METRICS:
                c_entropy = json.dumps([seed, key, cohort, "closure", cname], sort_keys=True).encode()
                c_seed = int.from_bytes(sha256(c_entropy).digest()[:8], "big")
                closure_metrics[cname] = _closure_metric_summary(selected, cname, bootstrap_samples, c_seed)
            group["cohorts"][cohort] = {"records": len(selected), "metrics": metrics, "file_closure_metrics": closure_metrics}
        output.append(group)
    return {"schema_version": "reviewbench-objective-summary/v1", "records": len(reports),
            "status_counts": dict(sorted(Counter(row["status"] for row in reports).items())),
            "measurement_contract": json.loads(sorted(contracts)[-1]) if contracts else None,
            **({"measurement_contracts": [json.loads(c) for c in sorted(contracts)]} if len(contracts) > 1 else {}),
            "group_by": list(group_by), "bootstrap_samples": bootstrap_samples, "seed": seed,
            "aggregation_unit": "task; arithmetic mean within repeated task attempts, then equal weight across tasks",
            "confidence_interval": "paired delta mean, task-level percentile bootstrap; null for n<2 or samples=0",
            "cohort_definition": "recorded_tests_passed uses saved returncode==0, excluding explicitly incomplete results; no tests rerun or judge gating",
            "warnings": ["Static proxies do not certify maintainability or behavior preservation.",
                         "Missing/unsupported measurements are excluded per metric and counted, never zero-filled.",
                         "Compare identical task sets for cross-model claims; these are within-model before/after summaries.",
                         "CI does not correct for multiple comparisons or dependencies between tasks from the same repository."],
            "groups": output}
