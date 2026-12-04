"""Independent CLI: compare files, measure saved answers, or batch a manifest."""

import argparse
import csv
import io
import json
from pathlib import Path
import sys

from . import SCHEMA_VERSION
from .analyzer import Config, language_for
from .metrics import METRICS
from .report import InputError, compare_files, read_input, verify_receipts
from .saved import analyze_saved, load_tasks
from .statistics import aggregate


def _parser():
    parser = argparse.ArgumentParser(description="Offline objective maintainability metrics; no model calls or source execution.")
    commands = parser.add_subparsers(dest="command", required=True)
    compare = commands.add_parser("compare", help="Measure a complete before/after target-file pair")
    before = compare.add_mutually_exclusive_group(required=True)
    before.add_argument("--before", type=Path)
    before.add_argument("--before-absent", action="store_true")
    after = compare.add_mutually_exclusive_group(required=True)
    after.add_argument("--after", type=Path)
    after.add_argument("--after-absent", action="store_true")
    compare.add_argument("--filename", help="Original path/extension, required for .txt snapshots")
    compare.add_argument("--task-id")
    compare.add_argument("--model")
    compare.add_argument("--category")
    compare.add_argument("--test-returncode", type=int, help="Optional RECORDED original test exit code, not a new test")
    saved = commands.add_parser("saved", help="Read existing saved artifacts without rerunning any evaluation stage")
    saved.add_argument("--result-dir", required=True, type=Path)
    saved.add_argument("--task-file", type=Path)
    saved.add_argument("--tasks", type=Path, help="Optional data/tasks.jsonl for identities/categories/source paths")
    batch = commands.add_parser("batch", help="Write results.jsonl, metrics.csv and summary.json")
    inputs = batch.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--manifest", type=Path, help="JSONL: result_dir, or before/after/filename; paths relative to manifest")
    inputs.add_argument("--results-root", type=Path, help="Read directories containing result.json; no archive extraction")
    batch.add_argument("--tasks", type=Path)
    batch.add_argument("--output-dir", required=True, type=Path)
    batch.add_argument("--bootstrap-samples", type=int, default=1000)
    batch.add_argument("--seed", type=int, default=0)
    batch.add_argument("--group-by", nargs="+", choices=("model", "language", "category", "repo"), default=["model", "language"])
    for command in (compare, saved, batch):
        command.add_argument("--language", help="Explicit parser override; normally inferred from the original filename")
        command.add_argument("--cc-threshold", type=int, default=10)
        command.add_argument("--duplicate-min-tokens", type=int, default=50)
        command.add_argument("--max-source-bytes", type=int, default=10 * 1024 * 1024)
        command.add_argument("--max-churn-match-pairs", type=int, default=2_000_000)
    for command in (compare, saved):
        command.add_argument("--output", type=Path, help="New JSON file outside saved-result directories; default stdout")
    return parser


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"


def _guard_output(path, protected_files=(), protected_dirs=()):
    target = Path(path).resolve()
    if target in {Path(item).resolve() for item in protected_files}:
        raise InputError(f"Output would overwrite an input artifact: {target}")
    for directory in protected_dirs:
        if target.is_relative_to(Path(directory).resolve()):
            raise InputError(f"Outputs must be outside saved-result directories: {target}")
    if target.exists() or Path(path).is_symlink():
        raise InputError(f"Refusing to overwrite an existing output: {target}")
    return target


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="") as stream:
        stream.write(text)


def _one(args, config):
    tasks, receipts = load_tasks(args.tasks) if args.command == "saved" else ({}, {})
    if args.command == "compare":
        existing = args.after or args.before
        filename = args.filename or (existing.name if existing else None)
        report = compare_files(args.before, args.after, filename, language=args.language,
                               identity={"task_id": args.task_id, "model": args.model, "category": args.category},
                               test_returncode=args.test_returncode, config=config)
        protected_dirs = []
    else:
        report = analyze_saved(args.result_dir, tasks=tasks, task_file=args.task_file,
                               language=args.language, config=config)
        protected_dirs = [args.result_dir]
    verify_receipts(receipts)
    report["input_artifacts"].update(receipts)
    if args.output:
        path = _guard_output(args.output, report["input_artifacts"], protected_dirs)
        _write(path, _json(report))
        print(_json({"output": str(path), "status": report["status"]}), end="")
    else:
        print(_json(report), end="")
    return 0


def _resolve(base, value):
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise InputError("Input paths must be nonempty strings, or explicit null for an absent source side")
    return (base / value).resolve()


def _batch_items(args, receipts):
    if args.manifest:
        data = read_input(args.manifest, receipts, max_bytes=64 * 1024 * 1024)
        rows = []
        for number, line in enumerate(data.decode("utf-8").splitlines(), 1):
            if line.strip():
                try:
                    row = json.loads(line)
                except ValueError as exc:
                    row = {"_input_error": f"Invalid manifest JSON on line {number}: {exc}"}
                rows.append((number, row))
        return args.manifest.resolve().parent, rows
    root = args.results_root.resolve()
    if not root.is_dir():
        raise InputError(f"Missing results root: {root}")
    rows = [{"result_dir": str(path.parent)} for path in sorted(root.rglob("result.json"))]
    return root, list(enumerate(rows, 1))


def _from_item(item, base, args, tasks, config):
    if not isinstance(item, dict):
        raise InputError("Each manifest row must be a JSON object")
    if "_input_error" in item:
        raise InputError(item["_input_error"])
    if "result_dir" in item:
        if "before" in item or "after" in item:
            raise InputError("Use result_dir OR before/after in a manifest row, not both")
        result_dir = _resolve(base, item["result_dir"])
        if result_dir is None:
            raise InputError("result_dir cannot be null")
        report = analyze_saved(result_dir, tasks=tasks, task_file=_resolve(base, item.get("task_file")),
                               language=item.get("language") or args.language, config=config)
        for field in ("task_id", "model"):
            if field in item and item[field] != report["identity"].get(field):
                error = InputError(f"Manifest {field} differs from the saved result identity")
                error.measurement_identity = report["identity"]
                error.input_artifacts = report["input_artifacts"]
                raise error
        return report
    if "before" not in item or "after" not in item or not item.get("filename"):
        raise InputError("A source-pair row needs before, after and filename; use null for explicit absence")
    identity = {key: item.get(key) for key in ("task_id", "model", "category", "repo", "attempt_id")}
    for key, value in identity.items():
        if value is not None and not isinstance(value, str):
            raise InputError(f"{key} must be a string or null")
    return compare_files(_resolve(base, item["before"]), _resolve(base, item["after"]), item["filename"],
                         identity=identity, language=item.get("language") or args.language,
                         test_returncode=item.get("test_returncode"), scope_ok=item.get("scope_ok"),
                         source_complete=item.get("source_complete"), config=config)


def _csv(reports):
    output = io.StringIO(newline="")
    fields = ["input_index", "record_id", "task_id", "model", "language", "category", "status",
              "metric", "unit", "before", "after", "delta", "relative_delta", "direction", "improved",
              "test_returncode", "scope_ok", "unavailable", "error"]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for report in reports:
        common = {key: report.get(key) for key in ("input_index", "record_id", "status", "scope_ok")}
        common.update({key: report.get("identity", {}).get(key) for key in ("task_id", "model", "language", "category")})
        common["test_returncode"] = report.get("correctness", {}).get("returncode")
        if "deltas" not in report:
            writer.writerow({**common, "error": report.get("error", {}).get("message")})
        else:
            for name in METRICS:
                row = {**common, "metric": name, **report["deltas"][name]}
                row["unavailable"] = json.dumps(row["unavailable"], ensure_ascii=False, sort_keys=True)
                writer.writerow(row)
    return output.getvalue()


def _batch(args, config):
    tasks, receipts = load_tasks(args.tasks)
    base, items = _batch_items(args, receipts)
    if not items:
        raise InputError("No input records found; an empty run is not successful coverage")
    reports = []
    protected_dirs = [args.results_root] if args.results_root else []
    protected_files = list(receipts)
    for index, item in items:
        if isinstance(item, dict):
            for key in ("before", "after", "task_file"):
                if isinstance(item.get(key), str) and item[key]:
                    protected_files.append(base / item[key])
            if isinstance(item.get("result_dir"), str) and item["result_dir"]:
                protected_dirs.append(base / item["result_dir"])
        try:
            report = _from_item(item, base, args, tasks, config)
        except (OSError, ValueError, TypeError) as exc:
            identity = {key: item.get(key) for key in ("task_id", "model", "category", "language")
                        if isinstance(item.get(key), (str, type(None)))} if isinstance(item, dict) else {}
            if isinstance(item, dict) and isinstance(item.get("filename"), str) and not identity.get("language"):
                identity["language"] = language_for(item["filename"], args.language)
            identity.update(getattr(exc, "measurement_identity", {}))
            report = {"schema_version": SCHEMA_VERSION, "status": "error", "comparable": False,
                      "identity": identity, "input_artifacts": getattr(exc, "input_artifacts", {}),
                      "error": {"type": type(exc).__name__, "message": str(exc)}}
        report["input_index"] = index
        report["input_artifacts"] = {**report.get("input_artifacts", {}), **receipts}
        reports.append(report)
    verify_receipts(receipts)
    summary = aggregate(reports, group_by=args.group_by, bootstrap_samples=args.bootstrap_samples, seed=args.seed)
    directory = args.output_dir.resolve()
    outputs = {name: _guard_output(directory / name, protected_files, protected_dirs)
               for name in ("results.jsonl", "metrics.csv", "summary.json")}
    # Serialize before creating output files: non-finite values must never enter JSON.
    jsonl = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n" for row in reports)
    _write(outputs["results.jsonl"], jsonl)
    _write(outputs["metrics.csv"], _csv(reports))
    _write(outputs["summary.json"], _json(summary))
    print(_json({"outputs": {key: str(path) for key, path in outputs.items()},
                 "records": len(reports), "status_counts": summary["status_counts"]}), end="")
    return 1 if any(row["status"] == "error" for row in reports) else 0


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        config = Config(cc_threshold=args.cc_threshold, duplicate_min_tokens=args.duplicate_min_tokens,
                        max_source_bytes=args.max_source_bytes, max_churn_match_pairs=args.max_churn_match_pairs)
        return _batch(args, config) if args.command == "batch" else _one(args, config)
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        print(f"objective_metrics: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    except ImportError as exc:
        print("objective_metrics: Missing dependency. Install objective_metrics/requirements.txt in a separate venv. "
              + str(exc), file=sys.stderr)
        return 2
