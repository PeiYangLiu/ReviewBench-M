"""Read-only adapter for existing ReviewBench result directories.

No evaluator import: some existing helpers write projections or replay a stage.
This module consumes only saved artifacts and never executes prompt/source text.
"""

import json
from pathlib import Path, PurePosixPath
import re

from .analyzer import Config, language_for
from .report import InputError, compare_sources, read_input, read_json, verify_receipts


def load_tasks(path):
    if path is None:
        return {}, {}
    receipts = {}
    data = read_input(path, receipts, max_bytes=256 * 1024 * 1024)
    tasks = {}
    for number, line in enumerate(data.decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise InputError(f"Task index line {number} needs a string id")
        if row["id"] in tasks:
            raise InputError(f"Duplicate task id in task index: {row['id']}")
        tasks[row["id"]] = row
    return tasks, receipts


def _agree(values, field):
    known = [v for v in values if v is not None and v != ""]
    if any(not isinstance(value, str) for value in known):
        raise InputError(f"{field} must be a string")
    if len(set(known)) > 1:
        raise InputError(f"Conflicting saved {field}: {known}")
    return known[0] if known else None


def _snapshot(root, prefix, side, context, receipts, config):
    path = root / (prefix + side + ".txt")
    exists = context.get(side + "_exists")
    if exists is not None and type(exists) is not bool:
        raise InputError(f"{side}_exists must be a boolean or null")
    if exists is False:
        if path.exists() and read_input(path, receipts, max_bytes=config.max_source_bytes):
            raise InputError(f"Absent {side} has nonempty snapshot bytes: {path}")
        return None
    content = read_input(path, receipts, max_bytes=config.max_source_bytes)
    if exists is None and not content:
        raise InputError(f"Empty {side} snapshot has no explicit existence state: {path}")
    if exists is None and re.match(rb"(?:cat|fatal|error):[^\n]*(?:No such file|does not exist|not exist)", content):
        raise InputError(f"Unproven legacy shell-error source snapshot: {path}")
    return content


def _git_unquote_path(value):
    value = value.strip()
    if not value.startswith('"'):
        return value
    if not value.endswith('"'):
        raise InputError("Unterminated quoted Git diff path")
    data = bytearray()
    i = 1
    escapes = {"n": 10, "t": 9, "r": 13, "b": 8, "f": 12, "v": 11, "\\": 92, '"': 34, "a": 7}
    while i < len(value) - 1:
        ch = value[i]
        if ch != "\\":
            data.extend(ch.encode("utf-8"))
            i += 1
            continue
        i += 1
        if i >= len(value) - 1:
            raise InputError("Invalid escape in quoted Git diff path")
        if value[i] in "01234567":
            m = re.match(r"[0-7]{1,3}", value[i:])
            data.append(int(m.group(), 8))
            i += len(m.group())
        else:
            if value[i] not in escapes:
                raise InputError(f"Unknown Git path escape: \\{value[i]}")
            data.append(escapes[value[i]])
            i += 1
    return data.decode("utf-8", errors="replace")


def _parse_diff_header_path(raw_line, marker, strip_prefix):
    """Parse a `--- ` or `+++ ` file header outside hunks, supporting git C-quoted paths."""
    if not raw_line.startswith(marker):
        return None
    rest = raw_line[len(marker):].rstrip("\r\n")
    if not rest.startswith('"') and "\t" in rest:
        rest = rest.split("\t", 1)[0]
    unquoted = _git_unquote_path(rest)
    if unquoted == "/dev/null":
        return "/dev/null"
    if strip_prefix and unquoted.startswith(strip_prefix):
        unquoted = unquoted[len(strip_prefix):]
    p = PurePosixPath(unquoted)
    if not unquoted or p.is_absolute() or ".." in p.parts or "\x00" in unquoted:
        return None
    return unquoted


_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

def _extract_added_files_from_patch(patch_bytes):
    """Extract newly added UTF-8 text files (--- /dev/null -> +++ b/<path>) from a unified git patch."""
    try:
        text = patch_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        text = patch_bytes.decode("utf-8", errors="replace")
    added = {}
    cur_new = None
    is_new_file = False
    in_hunk = False
    last_op = None
    lines_acc = []
    for raw_ln in text.splitlines(keepends=True):
        if raw_ln.startswith("diff --git "):
            if is_new_file and cur_new:
                added[cur_new] = "".join(lines_acc).encode("utf-8")
            cur_new = None
            is_new_file = False
            in_hunk = False
            last_op = None
            lines_acc = []
        elif not in_hunk and raw_ln.startswith("--- "):
            if _parse_diff_header_path(raw_ln, "--- ", "a/") == "/dev/null":
                is_new_file = True
        elif not in_hunk and raw_ln.startswith("+++ ") and is_new_file:
            parsed_new = _parse_diff_header_path(raw_ln, "+++ ", "b/")
            if parsed_new and parsed_new != "/dev/null":
                cur_new = parsed_new
        elif _HUNK_HEADER_RE.match(raw_ln):
            in_hunk = True
            last_op = None
        elif in_hunk and is_new_file and cur_new is not None:
            if raw_ln.startswith("\\"):
                if last_op == "+" and lines_acc:
                    if lines_acc[-1].endswith("\r\n"):
                        lines_acc[-1] = lines_acc[-1][:-2]
                    elif lines_acc[-1].endswith("\n"):
                        lines_acc[-1] = lines_acc[-1][:-1]
            elif raw_ln.startswith("+"):
                if lines_acc and not lines_acc[-1].endswith("\n"):
                    lines_acc[-1] += "\n"
                lines_acc.append(raw_ln[1:])
                last_op = "+"
            elif raw_ln.startswith(("-", " ")):
                last_op = raw_ln[:1]
    if is_new_file and cur_new:
        added[cur_new] = "".join(lines_acc).encode("utf-8")
    return added


def _apply_file_patch_to_before_text(before_text, file_patch_text):
    """Reconstruct after-text for a modified sibling file from its before-text and unified diff.

    Returns None if the file was deleted (`+++ /dev/null`), or reconstructed UTF-8 bytes.
    """
    src_lines = before_text.splitlines(keepends=True)
    raw_lines = file_patch_text.splitlines(keepends=True)
    hunk_indices = [i for i, ln in enumerate(raw_lines) if _HUNK_HEADER_RE.match(ln)]
    header_end = hunk_indices[0] if hunk_indices else len(raw_lines)
    for ln in raw_lines[:header_end]:
        if ln.startswith("+++ ") and _parse_diff_header_path(ln, "+++ ", "b/") == "/dev/null":
            return None
    if not hunk_indices:
        return before_text.encode("utf-8")
    out = []
    src_pos = 0  # 0-based index into src_lines

    def _append_line(seg):
        if out and not out[-1].endswith("\n"):
            out[-1] += "\n"
        out.append(seg)

    for idx_pos, h_start in enumerate(hunk_indices):
        h_end = hunk_indices[idx_pos + 1] if idx_pos + 1 < len(hunk_indices) else len(raw_lines)
        m = _HUNK_HEADER_RE.match(raw_lines[h_start])
        old_start = int(m.group(1))
        old_count = int(m.group(2)) if m.group(2) is not None else 1
        target_idx = max(0, old_start - 1 if old_count > 0 else old_start)
        while src_pos < target_idx and src_pos < len(src_lines):
            _append_line(src_lines[src_pos])
            src_pos += 1
        last_op = None
        for body_ln in raw_lines[h_start + 1:h_end]:
            if body_ln.startswith("\\"):
                if last_op in ("+", " ") and out:
                    if out[-1].endswith("\r\n"):
                        out[-1] = out[-1][:-2]
                    elif out[-1].endswith("\n"):
                        out[-1] = out[-1][:-1]
                continue
            prefix = body_ln[:1]
            content = body_ln[1:]
            if prefix == " ":
                _append_line(src_lines[src_pos] if src_pos < len(src_lines) else content)
                src_pos += 1
                last_op = " "
            elif prefix == "-":
                src_pos += 1
                last_op = "-"
            elif prefix == "+":
                _append_line(content)
                last_op = "+"
    while src_pos < len(src_lines):
        _append_line(src_lines[src_pos])
        src_pos += 1
    return "".join(out).encode("utf-8")


def _extract_per_file_patches_and_renames(patch_bytes):
    try:
        text = patch_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        text = patch_bytes.decode("utf-8", errors="replace")
    by_path = {}
    renames = {}
    chunks = re.split(r"(?m)(?=^diff --git )", text)
    for ch in chunks:
        if not ch.startswith("diff --git "):
            continue
        old_path = None
        new_path = None
        rename_from = None
        rename_to = None
        for ln in ch.splitlines():
            if _HUNK_HEADER_RE.match(ln):
                break
            if ln.startswith("rename from "):
                cand = _git_unquote_path(ln[len("rename from "):].rstrip("\r\n"))
                p = PurePosixPath(cand)
                if cand and not p.is_absolute() and ".." not in p.parts and "\x00" not in cand:
                    rename_from = cand
            elif ln.startswith("rename to "):
                cand = _git_unquote_path(ln[len("rename to "):].rstrip("\r\n"))
                p = PurePosixPath(cand)
                if cand and not p.is_absolute() and ".." not in p.parts and "\x00" not in cand:
                    rename_to = cand
            elif ln.startswith("--- "):
                cand = _parse_diff_header_path(ln, "--- ", "a/")
                if cand:
                    old_path = cand
            elif ln.startswith("+++ "):
                cand = _parse_diff_header_path(ln, "+++ ", "b/")
                if cand:
                    new_path = cand
        src_p = rename_from or (old_path if old_path != "/dev/null" else None)
        dst_p = rename_to or (new_path if new_path != "/dev/null" else None)
        path = dst_p or src_p
        if path:
            by_path[path] = ch
        if src_p and dst_p and src_p != dst_p:
            renames[dst_p] = src_p
    return by_path, renames


def _extract_per_file_patches(patch_bytes):
    by_path, _ = _extract_per_file_patches_and_renames(patch_bytes)
    return by_path


def _compute_file_closure_metrics(root, filename, before, after, receipts, config, language):
    from .analyzer import analyze_source
    # Prefer `review-source.patch` (already stripped of generated build trees/binaries by review_evidence)
    if (root / "review-source.patch").is_file():
        patch_file = root / "review-source.patch"
    elif (root / "model.patch").is_file():
        patch_file = root / "model.patch"
    else:
        patch_file = root / "candidate.patch"
    raw_fallback_patch = (
        (root / "model.patch") if (root / "model.patch").is_file()
        else (root / "candidate.patch") if (root / "candidate.patch").is_file()
        else None
    )

    allowed_source_paths = None
    has_exact_ops = False
    if (root / "candidate-artifacts.json").is_file():
        try:
            art = json.loads(read_input(root / "candidate-artifacts.json", receipts, max_bytes=max(64 * 1024 * 1024, config.max_source_bytes)).decode("utf-8"))
            if isinstance(art, dict) and art.get("exact_operations"):
                has_exact_ops = True
            art_rows = art.get("files") if isinstance(art, dict) else (art if isinstance(art, list) else None)
            if isinstance(art_rows, list):
                allowed_source_paths = set()
                for r in art_rows:
                    if isinstance(r, dict) and r.get("disposition") == "source_change":
                        for pk in ("path", "new_path", "old_path"):
                            pv = r.get(pk)
                            if isinstance(pv, str) and pv:
                                allowed_source_paths.add(pv)
        except Exception:
            allowed_source_paths = None

    _build_dirs = {"CMakeFiles", "target", "node_modules", "__pycache__", ".gradle", ".pytest_cache", ".mypy_cache"}
    def _is_valid_closure_path(p: str) -> bool:
        if p == filename:
            return False
        if allowed_source_paths is not None and p not in allowed_source_paths:
            return False
        return not any(seg in _build_dirs for seg in p.split("/")[:-1])

    added_files = {}
    per_file_patches = {}
    rename_map = {}
    if patch_file.is_file():
        try:
            patch_bytes = read_input(patch_file, receipts, max_bytes=config.max_source_bytes * 8)
            added_files = {k: v for k, v in _extract_added_files_from_patch(patch_bytes).items() if _is_valid_closure_path(k)}
            per_file_patches, rename_map = _extract_per_file_patches_and_renames(patch_bytes)
        except Exception:
            added_files = {}
            per_file_patches = {}
            rename_map = {}
    if (
        raw_fallback_patch is not None
        and raw_fallback_patch != patch_file
        and (
            has_exact_ops
            or (
                allowed_source_paths is not None
                and any(
                    _is_valid_closure_path(ap) and ap not in per_file_patches and ap not in added_files
                    for ap in allowed_source_paths
                )
            )
        )
    ):
        try:
            fb_bytes = read_input(raw_fallback_patch, receipts, max_bytes=config.max_source_bytes * 8)
            fb_added = _extract_added_files_from_patch(fb_bytes)
            fb_patches, fb_renames = _extract_per_file_patches_and_renames(fb_bytes)
            for k, v in fb_added.items():
                if _is_valid_closure_path(k) and k not in added_files:
                    added_files[k] = v
            for k, v in fb_patches.items():
                if (_is_valid_closure_path(k) or k == filename) and k not in per_file_patches:
                    per_file_patches[k] = v
            for dst_k, src_k in fb_renames.items():
                if (_is_valid_closure_path(dst_k) or src_k == filename) and dst_k not in rename_map:
                    rename_map[dst_k] = src_k
        except Exception:
            pass

    before_closure = {}
    rbf_data = {}
    if before is not None:
        before_closure[filename] = analyze_source(before, filename, language=language, config=config)
    if (root / "related-before-files.json").is_file():
        rbf = json.loads(read_input(root / "related-before-files.json", receipts, max_bytes=max(64 * 1024 * 1024, config.max_source_bytes)).decode("utf-8"))
        for rp, rtxt in sorted(rbf.items()):
            if rp != filename and isinstance(rtxt, str) and _is_valid_closure_path(rp):
                try:
                    before_closure[rp] = analyze_source(rtxt.encode("utf-8"), rp, config=config)
                    rbf_data[rp] = rtxt
                except Exception:
                    pass
    elif (root / "review-evidence.json").is_file():
        try:
            ev_doc = json.loads(read_input(root / "review-evidence.json", receipts, max_bytes=max(64 * 1024 * 1024, config.max_source_bytes)).decode("utf-8"))
            rbf = ev_doc.get("related_before_files") if isinstance(ev_doc, dict) else None
            if isinstance(rbf, dict):
                for rp, rtxt in sorted(rbf.items()):
                    if rp != filename and isinstance(rtxt, str) and _is_valid_closure_path(rp):
                        try:
                            before_closure[rp] = analyze_source(rtxt.encode("utf-8"), rp, config=config)
                            rbf_data[rp] = rtxt
                        except Exception:
                            pass
        except Exception:
            pass

    after_closure = {}
    renamed_old_sources = set(rename_map.values())
    reconstructed_after = set()
    if after is not None:
        after_closure[filename] = analyze_source(after, filename, language=language, config=config)
    # Reconstruct git-renamed files (`--- a/old -> +++ b/new`) from full before text when available
    for new_p, old_p in sorted(rename_map.items()):
        if not _is_valid_closure_path(new_p):
            continue
        base_txt = None
        if old_p == filename and before is not None:
            base_txt = before.decode("utf-8", errors="replace")
        elif old_p in rbf_data:
            base_txt = rbf_data[old_p]
        if base_txt is not None:
            fpatch = per_file_patches.get(new_p)
            after_ren_bytes = _apply_file_patch_to_before_text(base_txt, fpatch) if fpatch else base_txt.encode("utf-8")
            if after_ren_bytes is not None:
                try:
                    after_closure[new_p] = analyze_source(after_ren_bytes, new_p, config=config)
                    reconstructed_after.add(new_p)
                except Exception:
                    pass
    for rp, rtxt in sorted(rbf_data.items()):
        if rp in renamed_old_sources and rp not in per_file_patches:
            continue
        fpatch = per_file_patches.get(rp)
        after_sib_bytes = _apply_file_patch_to_before_text(rtxt, fpatch) if fpatch else rtxt.encode("utf-8")
        if after_sib_bytes is not None:
            try:
                after_closure[rp] = analyze_source(after_sib_bytes, rp, config=config)
                reconstructed_after.add(rp)
            except Exception:
                pass
    incomplete_closure_files = []
    # Fallback when related-before-files.json was absent or hit budget: reconstruct modified sibling hunks symmetrically!
    for rp, fpatch in sorted(per_file_patches.items()):
        if rp == filename or rp in rbf_data or rp in reconstructed_after or rp in added_files or not _is_valid_closure_path(rp):
            continue
        b_hunk_lines, a_hunk_lines = [], []
        in_hunk = False
        for ln in (fpatch.decode("utf-8", "replace") if isinstance(fpatch, (bytes, bytearray)) else fpatch).splitlines():
            if _HUNK_HEADER_RE.match(ln):
                in_hunk = True
                continue
            if not in_hunk or ln.startswith("\\"):
                continue
            if ln.startswith("-"):
                b_hunk_lines.append(ln[1:])
            elif ln.startswith("+"):
                a_hunk_lines.append(ln[1:])
            elif ln.startswith(" "):
                b_hunk_lines.append(ln[1:])
                a_hunk_lines.append(ln[1:])
        if b_hunk_lines or a_hunk_lines:
            try:
                b_res = analyze_source(("\n".join(b_hunk_lines) + "\n").encode("utf-8"), rp, config=config)
                a_res = analyze_source(("\n".join(a_hunk_lines) + "\n").encode("utf-8"), rp, config=config)
                before_closure[rp] = b_res
                after_closure[rp] = a_res
                b_m = b_res.get("metrics") or {}
                a_m = a_res.get("metrics") or {}
                if (
                    (b_hunk_lines and b_res.get("status") != "ok")
                    or (a_hunk_lines and a_res.get("status") != "ok")
                    or ((b_m.get("nloc") or 0) > 0 and b_m.get("function_count") == 0)
                    or ((a_m.get("nloc") or 0) > 0 and a_m.get("function_count") == 0)
                ):
                    incomplete_closure_files.append(rp)
            except Exception:
                incomplete_closure_files.append(rp)
    for ap, abytes in sorted(added_files.items()):
        try:
            after_closure[ap] = analyze_source(abytes, ap, config=config)
        except Exception:
            pass

    def _agg(cmap):
        cc_max_vals, fn_nloc_max_vals, nloc_sum, cc_sum = [], [], 0, 0
        for m in cmap.values():
            metrics = m.get("metrics") or {}
            if isinstance(metrics.get("cc_max"), (int, float)):
                cc_max_vals.append(metrics["cc_max"])
            if isinstance(metrics.get("function_nloc_max"), (int, float)):
                fn_nloc_max_vals.append(metrics["function_nloc_max"])
            if isinstance(metrics.get("nloc"), (int, float)):
                nloc_sum += metrics["nloc"]
            if isinstance(metrics.get("cc_total"), (int, float)):
                cc_sum += metrics["cc_total"]
        return {
            "file_count": len(cmap),
            "files": sorted(cmap.keys()),
            "cc_max": max(cc_max_vals) if cc_max_vals else None,
            "function_nloc_max": max(fn_nloc_max_vals) if fn_nloc_max_vals else None,
            "nloc_total": nloc_sum,
            "cc_total": cc_sum,
        }

    b_agg = _agg(before_closure)
    a_agg = _agg(after_closure)
    closure_complete = not incomplete_closure_files
    if closure_complete:
        delta_obj = {
            "cc_max": (a_agg["cc_max"] - b_agg["cc_max"]) if (a_agg["cc_max"] is not None and b_agg["cc_max"] is not None) else None,
            "function_nloc_max": (a_agg["function_nloc_max"] - b_agg["function_nloc_max"]) if (a_agg["function_nloc_max"] is not None and b_agg["function_nloc_max"] is not None) else None,
            "nloc_total": a_agg["nloc_total"] - b_agg["nloc_total"],
            "cc_total": a_agg["cc_total"] - b_agg["cc_total"],
        }
    else:
        delta_obj = {
            "cc_max": None,
            "function_nloc_max": None,
            "nloc_total": None,
            "cc_total": None,
        }
    return {
        "schema": "reviewbench-touched-file-closure-metrics/v2",
        "complete": closure_complete,
        "incomplete_files": sorted(set(incomplete_closure_files)),
        "added_helper_files": sorted(added_files.keys()),
        "before": b_agg,
        "after": a_agg,
        "delta": delta_obj,
    }


def analyze_saved(result_dir, *, tasks=None, task_file=None, language=None, config=None):
    config = config or Config()
    root = Path(result_dir).resolve()
    if not root.is_dir():
        raise InputError(f"Missing result directory: {root}")
    receipts = {}
    run = read_json(root / "run.json", receipts) if (root / "run.json").exists() else {}
    result = read_json(root / "result.json", receipts) if (root / "result.json").exists() else {}
    task_id = _agree([run.get("task_id"), result.get("task_id")], "task_id")
    task = read_json(task_file, receipts) if task_file else (tasks or {}).get(task_id, {})
    task_id = _agree([task_id, task.get("id")], "task_id")
    model = _agree([run.get("model"), result.get("model")], "model")
    locality = task.get("locality", {})
    if not isinstance(locality, dict):
        raise InputError("task.locality must be an object")
    filename = _agree([run.get("reviewed_path"), result.get("reviewed_path"),
                       locality.get("path")], "reviewed_path")
    if filename is None and (root / "prompt.txt").exists():
        # Match the established data header; do not interpret the task/prompt body.
        prompt = read_input(root / "prompt.txt", receipts).decode("utf-8")
        paths = re.findall(r"^File: (.+)$", prompt, re.MULTILINE)
        filename = _agree(paths, "prompt File header")
    if filename is None:
        raise InputError("Missing reviewed_path / task.locality.path / prompt File header")
    identity = {"task_id": task_id, "model": model, "category": task.get("category"),
                "repo": _agree([run.get("repo"), result.get("repo"), task.get("repo")], "repo"),
                "start_sha": _agree([run.get("start_sha"), result.get("start_sha"), task.get("start_sha")], "start_sha"),
                "task_language": task.get("inferred_language"), "result_dir": str(root),
                "filename": filename, "language": language_for(filename, language)}
    try:
        derived = (root / "model-files.json").exists()
        prefix = "model-" if derived else ""
        if derived:
            files = json.loads(read_input(root / "model-files.json", receipts))
            if not isinstance(files, list) or any(not isinstance(path, str) for path in files):
                raise InputError("model-files.json must be a list of source paths")
        state_path = root / (prefix + "source-context.json")
        state = read_json(state_path, receipts) if state_path.exists() else {}
        before = _snapshot(root, prefix, "before", state, receipts, config)
        after = _snapshot(root, prefix, "after", state, receipts, config)
        correctness_path = root / "correctness.json"
        correctness = read_json(correctness_path, receipts) if correctness_path.exists() else {}
        report = compare_sources(before, after, filename, language=language, config=config,
                                 identity=identity, test_returncode=correctness.get("returncode"),
                                 scope_ok=result.get("scope_ok"), source_complete=result.get("complete"))
        report["file_closure"] = _compute_file_closure_metrics(
            root, filename, before, after, receipts, config, language
        )
        verify_receipts(receipts)
        report["input_artifacts"] = receipts
        report["snapshot_kind"] = "environment_normalized_model" if derived else "legacy_target_snapshots"
        report["snapshot_existence_evidence"] = "explicit_context" if state else "legacy_nonempty_files"
        report["correctness"]["source"] = str(correctness_path) if correctness else None
        report["warnings"] = []
        if not derived:
            report["warnings"].append("Legacy before/after snapshots; environment/model separation is not established.")
        if result.get("complete") is False:
            report["warnings"].append("Saved evaluation is incomplete; this report does not mark it complete.")
        return report
    except (OSError, ValueError, TypeError) as exc:
        # Retain known model/language for coverage denominators even on input failure.
        exc.measurement_identity = identity
        exc.input_artifacts = receipts
        raise
