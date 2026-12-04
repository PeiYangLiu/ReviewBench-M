"""Paired before/after measurements with explicit availability and provenance."""

from collections import Counter
import difflib
from hashlib import sha256
import json
from pathlib import Path

from .analyzer import Config, analyze_source, language_for, provenance
from .metrics import METRICS, metric_delta


class InputError(ValueError):
    """An input contract could not be established; never substitute an empty file."""


def read_input(path, receipts, *, max_bytes=10 * 1024 * 1024):
    path = Path(path).absolute()
    if path.is_symlink() or not path.is_file():
        raise InputError(f"Expected an ordinary input file, not missing/symlink: {path}")
    with path.open("rb") as stream:
        data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise InputError(f"Input exceeds {max_bytes} bytes; not truncated: {path}")
    receipts[str(path)] = {"sha256": sha256(data).hexdigest(), "bytes": len(data)}
    return data


def read_json(path, receipts):
    value = json.loads(read_input(path, receipts))
    if not isinstance(value, dict):
        raise InputError(f"Expected a JSON object: {path}")
    return value


def verify_receipts(receipts):
    for name, expected in receipts.items():
        path = Path(name)
        if path.is_symlink() or not path.is_file():
            raise InputError(f"Input disappeared or became a symlink during analysis: {path}")
        data = path.read_bytes()
        if len(data) != expected["bytes"] or sha256(data).hexdigest() != expected["sha256"]:
            raise InputError(f"Input changed during analysis: {path}")


def line_churn(before, after, *, max_match_pairs=2_000_000):
    try:
        old = (before or b"").decode("utf-8-sig").splitlines(keepends=True)
        new = (after or b"").decode("utf-8-sig").splitlines(keepends=True)
    except UnicodeDecodeError:
        return {"added_lines": None, "deleted_lines": None, "changed_lines": None, "churn_ratio": None,
                "unavailable": "non_utf8_source"}
    # Strip equal prefix/suffix before matching, including the common no-op case.
    start = 0
    while start < min(len(old), len(new)) and old[start] == new[start]:
        start += 1
    old_end, new_end = len(old), len(new)
    while old_end > start and new_end > start and old[old_end - 1] == new[new_end - 1]:
        old_end -= 1
        new_end -= 1
    old_middle, new_middle = old[start:old_end], new[start:new_end]
    left, right = Counter(old_middle), Counter(new_middle)
    match_pairs = sum(count * right[line] for line, count in left.items())
    if match_pairs > max_match_pairs:
        return {"added_lines": None, "deleted_lines": None, "changed_lines": None, "churn_ratio": None,
                "unavailable": "diff_match_pair_budget_exceeded; source not truncated",
                "match_pairs": match_pairs, "max_match_pairs": max_match_pairs}
    added = deleted = 0
    for tag, i, j, k, end in difflib.SequenceMatcher(None, old_middle, new_middle, autojunk=False).get_opcodes():
        if tag in {"insert", "replace"}:
            added += end - k
        if tag in {"delete", "replace"}:
            deleted += j - i
    return {"added_lines": added, "deleted_lines": deleted, "changed_lines": added + deleted,
            "churn_ratio": (added + deleted) / len(old) if old else None,
            "direction": "neutral", "definition": "line additions + deletions; denominator = baseline physical LOC"}


def compare_sources(before, after, filename, *, language=None, identity=None,
                    test_returncode=None, scope_ok=None, source_complete=None, config=None):
    if not isinstance(filename, str) or not filename:
        raise InputError("A nonempty original source filename is required")
    if test_returncode is not None and type(test_returncode) is not int:
        raise InputError("test_returncode must be an integer or null (not a boolean)")
    if scope_ok is not None and type(scope_ok) is not bool:
        raise InputError("scope_ok must be a boolean or null")
    if source_complete is not None and type(source_complete) is not bool:
        raise InputError("source_complete must be a boolean or null")
    if before is None and after is None:
        raise InputError("Both sides cannot be absent")
    config = config or Config()
    base = analyze_source(before, filename, language=language, config=config)
    modified = analyze_source(after, filename, language=language, config=config)
    deltas = {}
    for name, (unit, direction) in METRICS.items():
        delta = metric_delta(base["metrics"][name], modified["metrics"][name], direction)
        delta["unit"] = unit
        delta["unavailable"] = {side: row["unavailable"][name]
                                for side, row in (("before", base), ("after", modified))
                                if name in row["unavailable"]}
        deltas[name] = delta
    comparable = base["status"] == modified["status"] == "ok"
    identity = {**(identity or {}), "filename": filename, "language": base["language"]}
    report = {**provenance(config), "identity": identity, "status": "ok" if comparable else "partial",
              "comparable": comparable, "source_changed": before != after,
              "before": base, "after": modified, "deltas": deltas,
              "churn": line_churn(before, after, max_match_pairs=config.max_churn_match_pairs), "input_artifacts": {},
              "correctness": {"status": "recorded" if test_returncode is not None else "unknown",
                              "returncode": test_returncode,
                              "passed": test_returncode == 0 if test_returncode is not None else None,
                              "reexecuted": False},
              "scope_ok": scope_ok, "source_complete": source_complete,
              "interpretation": "Diagnostic metrics only; no composite maintainability score or replacement for original tests/judges."}
    key = {"identity": identity, "before": base["sha256"], "after": modified["sha256"],
           "config": report["config"]}
    report["record_id"] = sha256(json.dumps(key, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return report


def compare_files(before, after, filename, *, language=None, identity=None,
                  test_returncode=None, scope_ok=None, source_complete=None, config=None):
    config = config or Config()
    receipts = {}
    try:
        old = read_input(before, receipts, max_bytes=config.max_source_bytes) if before is not None else None
        new = read_input(after, receipts, max_bytes=config.max_source_bytes) if after is not None else None
        report = compare_sources(old, new, filename, language=language, identity=identity,
                                 test_returncode=test_returncode, scope_ok=scope_ok,
                                 source_complete=source_complete, config=config)
        verify_receipts(receipts)
        report["input_artifacts"] = receipts
        return report
    except (OSError, ValueError, TypeError) as exc:
        exc.measurement_identity = {**(identity or {}), "filename": filename,
                                    "language": language_for(filename or "", language)}
        exc.input_artifacts = receipts
        raise
