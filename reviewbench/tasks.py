"""Benchmark task loading, Docker Hub image resolution, and solver prompt builder."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"


@dataclass(frozen=True)
class BenchmarkTask:
    id: str
    repo: str
    start_sha: str
    locality: dict[str, Any]
    category: str
    task_instruction: str
    inferred_language: str
    lane: str
    docker_image: str
    docker_digest: str
    task_dir: Path
    evaluation: dict[str, Any]
    enrichment: dict[str, Any]
    comment_year: int | None = None
    apply_oracle_repairs: bool = False


def load_scope_ids(data_dir: Path = DATA_DIR) -> list[str]:
    return [ln.strip() for ln in (data_dir / "scope.ids").read_text().splitlines() if ln.strip()]


def load_tasks(data_dir: Path = DATA_DIR) -> dict[str, BenchmarkTask]:
    enr_path = data_dir / "prompt-enrichments.json"
    enrichments = json.loads(enr_path.read_text()).get("tasks", {}) if enr_path.is_file() else {}
    tasks: dict[str, BenchmarkTask] = {}
    for line in (data_dir / "tasks.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        tid = rec["id"]
        tdir = data_dir / "tasks" / tid
        eval_doc = json.loads((tdir / "evaluation.json").read_text())
        enr = enrichments.get(tid) or {}
        eff_cat = rec.get("category") or enr.get("category_override") or "modularity"
        raw_year = rec.get("comment_year") or enr.get("comment_year")
        comment_year = int(raw_year) if raw_year is not None else None
        apply_repairs = bool(eval_doc.get("apply_oracle_repairs", False))
        tasks[tid] = BenchmarkTask(
            id=tid,
            repo=rec["repo"],
            start_sha=rec["start_sha"],
            locality=rec["locality"],
            category=eff_cat,
            task_instruction=rec["task_instruction"],
            inferred_language=rec.get("inferred_language") or "Other",
            lane=rec["lane"],
            docker_image=rec["docker_image"],
            docker_digest=rec.get("docker_digest") or "",
            task_dir=tdir,
            evaluation=eval_doc,
            enrichment=enr,
            comment_year=comment_year,
            apply_oracle_repairs=apply_repairs,
        )
    return tasks


def build_solver_prompt(task: BenchmarkTask) -> str:
    """Construct the standardized reference-blind solver prompt (never includes human reference patches)."""
    loc = task.locality or {}
    path = loc.get("path", "")
    line = (
        loc.get("calibrated_line")
        or task.enrichment.get("calibrated_line")
        or loc.get("line")
        or loc.get("original_line")
        or 1
    )
    allowed = ", ".join(dict.fromkeys([*(task.evaluation.get("allowed_files") or ["**"]), *(task.enrichment.get("extra_allowed_files") or [])]))
    env_hint = task.evaluation.get("environment_hint") or "Repository checked out at /workspace."
    sync_files = list(
        task.evaluation.get("allow_test_callsite_sync_files")
        or task.evaluation.get("call_site_sync_files")
        or task.enrichment.get("allow_test_callsite_sync_files")
        or []
    )

    pr_title = (task.enrichment.get("pr_title") or "").strip()
    pr_body = (task.enrichment.get("pr_body") or "").strip()
    if len(pr_body) > 4000:
        pr_body = pr_body[:4000] + "\n...[full PR description at /tmp/pr-description-full.md]"
    diff_hunk = (task.enrichment.get("diff_hunk") or loc.get("diff_hunk") or "").strip()

    sections = [
        f"Repository: {task.repo}",
        f"Start commit: {task.start_sha}",
        f"Review category: {task.category}",
        f"Reviewed file: {path} (line {line})",
        f"Environment: {env_hint}",
    ]
    if pr_title:
        sections.append(f"Pull Request Title: {pr_title}")
    if pr_body:
        sections.append(f"Pull Request Context:\n{pr_body}")
    if (task.task_dir / "pr-base-to-start.diff").is_file():
        sections.append("Pre-review PR diff (base...start_sha): /tmp/pr-base-to-start.diff")
    if diff_hunk:
        sections.append(f"Reviewed Diff Hunk:\n```diff\n{diff_hunk}\n```")

    sections.append(f"Review Request:\n{task.task_instruction}")
    test_rule = (
        f"- Mechanical call-site/import/constructor synchronization is permitted ONLY in these existing test files: {', '.join(sync_files)} (do not delete tests or weaken assertions)."
        if sync_files
        else "- Do not modify unrelated files or standalone test files."
    )
    sections.append(
        "Instructions:\n"
        "- Implement the requested maintainability refactoring while preserving runtime behavior.\n"
        f"- Cross-file refactoring and new production helpers are allowed within: {allowed}.\n"
        f"{test_rule}\n"
        "- Verify compilation and relevant tests locally inside /workspace, then leave uncommitted edits in /workspace."
    )
    return "\n\n".join(sections) + "\n"
