"""Three-stage grading: Gate 1 Executable Oracle (C), Gate 2 Three-Family Judge Panel (J), Axis 3 Static Metrics (O)."""
from __future__ import annotations

import json
from pathlib import Path
import shlex
import subprocess
import time
from typing import Any
from uuid import uuid4

from . import evidence, judges, oracle_repairs, scoring
from .objective_metrics.report import compare_sources
from .runner import ensure_image_present
from .tasks import BenchmarkTask


def _docker_bash(
    cid: str,
    script: str,
    *,
    env: dict[str, str] | None = None,
    timeout: int = 1800,
) -> subprocess.CompletedProcess[str]:
    cmd = ["docker", "exec", "-u", "0", "-w", "/workspace"]
    for k, v in (env or {}).items():
        cmd.extend(["-e", f"{k}={v}"])
    cmd.extend([
        cid,
        "sh",
        "-c",
        'if [ -x /bin/bash ]; then exec /bin/bash -lc "$1"; else exec /bin/sh -c "$1"; fi',
        "rb-grade",
        script,
    ])
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _start_local_services(cid: str, services: list[dict[str, Any]], *, env: dict[str, str] | None = None) -> None:
    for svc in services:
        launcher = str(svc.get("launcher") or "").strip()
        ports = [int(p) for p in (svc.get("ready_tcp_ports") or [])]
        name = str(svc.get("name") or "svc")
        if not launcher:
            continue
        start_py = (
            f"nohup python3 -I -B {shlex.quote(launcher)} >/tmp/rb-svc-{shlex.quote(name)}.log 2>&1 &\n"
            "python3 - <<'RB_WAIT'\n"
            "import socket, time\n"
            f"for port in {ports!r}:\n"
            "    deadline = time.monotonic() + 60.0\n"
            "    ok = False\n"
            "    while time.monotonic() < deadline:\n"
            "        try:\n"
            "            with socket.create_connection(('127.0.0.1', port), timeout=1.0):\n"
            "                ok = True; break\n"
            "        except OSError:\n"
            "            time.sleep(0.25)\n"
            "    if not ok:\n"
            "        raise RuntimeError(f'Local service port {port} did not become ready')\n"
            "RB_WAIT\n"
        )
        proc = _docker_bash(cid, start_py, env=env, timeout=120)
        if proc.returncode != 0:
            raise RuntimeError(f"Failed starting local service {name}: {(proc.stderr or proc.stdout)[-800:]}")


def _load_grader_only_reference_patch(task_id: str, reference_patches_dir: Path | None) -> str | None:
    """Read an optional grader-only human reference patch strictly on the host grader side."""
    if not reference_patches_dir:
        return None
    p = reference_patches_dir / f"{task_id}.patch"
    if not p.is_file():
        return None
    txt = p.read_text(encoding="utf-8", errors="replace").strip()
    return txt or None


def grade_candidate(
    task: BenchmarkTask,
    *,
    model_name: str,
    output_dir: Path,
    judge_models: tuple[str, ...] | list[str] = judges.DEFAULT_JUDGES,
    endpoints: dict[str, dict[str, Any]] | None = None,
    reference_patches_dir: Path | None = None,
    skip_judges: bool = False,
    cpus: str = "4",
    memory: str = "24g",
) -> dict[str, Any]:
    """Evaluate a saved candidate.patch + generation.json in a clean offline container."""
    output_dir.mkdir(parents=True, exist_ok=True)
    gen_path = output_dir / "generation.json"
    patch_path = output_dir / "candidate.patch"
    gen_doc = json.loads(gen_path.read_text()) if gen_path.is_file() else {"exit_status": "Submitted"}
    patch_bytes = patch_path.read_bytes() if patch_path.is_file() else b""
    patch_text = patch_bytes.decode("utf-8", errors="replace")

    exit_status = str(gen_doc.get("exit_status") or "other")
    sub_ok = exit_status == "Submitted"
    reviewed_path = str((task.locality or {}).get("path") or "")
    allowed_globs = list(dict.fromkeys([
        *(task.evaluation.get("allowed_files") or ["**"]),
        *(task.enrichment.get("extra_allowed_files") or []),
    ]))
    test_globs = list(task.evaluation.get("test_files") or [])
    sync_exempt = list(
        task.evaluation.get("allow_test_callsite_sync_files")
        or task.evaluation.get("call_site_sync_files")
        or task.enrichment.get("allow_test_callsite_sync_files")
        or []
    )
    grading_env = {str(k): str(v) for k, v in (task.evaluation.get("grading_env") or {}).items()}
    grading_symlinks = dict(task.evaluation.get("grading_symlinks") or {})
    local_services = list(task.evaluation.get("local_services") or [])

    ensure_image_present(task.docker_image, pull=True)
    cname = f"rb-grade-{uuid4().hex[:12]}"
    cid = subprocess.check_output(
        ["docker", "run", "-d", "--name", cname, "--network=none",
         f"--cpus={cpus}", f"--memory={memory}", "--entrypoint", "/bin/sh",
         task.docker_image, "-c", "sleep 7200"],
        text=True,
    ).strip()

    try:
        # Capture baseline reviewed file before applying patch
        before_proc = _docker_bash(cid, f'cat -- {json.dumps(reviewed_path)} 2>/dev/null || true', timeout=60)
        before_txt = before_proc.stdout or ""
        (output_dir / "before.txt").write_text(before_txt, encoding="utf-8")

        # Stage /opt/oracle inside grader container if present in task definition
        oracle_dir = task.task_dir / "oracle"
        if oracle_dir.is_dir():
            _docker_bash(cid, "mkdir -p /opt/oracle", timeout=30)
            subprocess.run(["docker", "cp", f"{oracle_dir}/.", f"{cid}:/opt/oracle/"], check=True, capture_output=True)

        # Create any declared grading path symlinks (e.g. /opt/oracle/cache -> /opt/deps)
        if grading_symlinks:
            link_cmds = []
            for link_path, target_path in grading_symlinks.items():
                parent = str(Path(link_path).parent)
                link_cmds.append(
                    f"mkdir -p {shlex.quote(parent)} && "
                    f"if [ ! -e {shlex.quote(link_path)} ] && [ -e {shlex.quote(target_path)} ]; then "
                    f"ln -s {shlex.quote(target_path)} {shlex.quote(link_path)}; fi"
                )
            _docker_bash(cid, " && ".join(link_cmds), timeout=30)

        # Apply candidate patch if non-empty
        apply_ok = True
        if patch_text.strip():
            subprocess.run(["docker", "cp", str(patch_path), f"{cid}:/tmp/candidate.patch"], check=True, capture_output=True)
            ap = _docker_bash(cid, "git -C /workspace apply --binary --whitespace=nowarn /tmp/candidate.patch && rm -f /tmp/candidate.patch", timeout=120)
            apply_ok = ap.returncode == 0

        # Restore non-exempt standalone tracked tests
        non_exempt_tests = [g for g in test_globs if not (sync_exempt and evidence.path_matches_any(g, sync_exempt))]
        if non_exempt_tests:
            quoted = " ".join(json.dumps(g) for g in non_exempt_tests)
            _docker_bash(cid, f"git -C /workspace checkout HEAD -- {quoted} >/dev/null 2>&1 || true", timeout=60)

        diff_proc = _docker_bash(cid, "git -C /workspace add -N . >/dev/null 2>&1 || true; git -C /workspace diff --name-only HEAD", timeout=60)
        changed_files = [ln.strip() for ln in (diff_proc.stdout or "").splitlines() if ln.strip()]
        (output_dir / "changed_files.json").write_text(json.dumps(changed_files, indent=2) + "\n", encoding="utf-8")

        src_diff_proc = _docker_bash(cid, "git -C /workspace diff HEAD", timeout=60)
        src_patch = src_diff_proc.stdout or ""
        (output_dir / "review-source.patch").write_text(src_patch, encoding="utf-8")

        after_proc = _docker_bash(cid, f'cat -- {json.dumps(reviewed_path)} 2>/dev/null || true', timeout=60)
        after_txt = after_proc.stdout or ""
        (output_dir / "after.txt").write_text(after_txt, encoding="utf-8")

        source_changed = bool(apply_ok and changed_files and src_patch.strip())
        excl_tests = list(dict.fromkeys([
            *(task.enrichment.get("exclude_test_files") or []),
            *sync_exempt,
        ]))

        def _is_forbidden_test(path_str: str) -> bool:
            if path_str == reviewed_path:
                return False
            if excl_tests and evidence.path_matches_any(path_str, excl_tests):
                return False
            return bool(test_globs and evidence.path_matches_any(path_str, test_globs))

        scope_ok = bool(
            apply_ok
            and changed_files
            and all(
                (not _is_forbidden_test(p))
                and (evidence.path_matches_any(p, allowed_globs) or (sync_exempt and evidence.path_matches_any(p, sync_exempt)))
                for p in changed_files
            )
        )
        touched_sync = sorted(p for p in changed_files if sync_exempt and evidence.path_matches_any(p, sync_exempt))

        # Apply task-level offline harness repairs prior to configure/test when configured
        exec_prefix = ["docker", "exec", "-u", "0", "-w", "/workspace", cid]
        if task.apply_oracle_repairs:
            oracle_repairs.apply_oracle_repairs(exec_prefix, task.id, output_dir, patch_bytes=patch_bytes)

        # Start container-local grading services (e.g., offline PostgreSQL shim) if declared
        if local_services:
            _start_local_services(cid, local_services, env=grading_env)

        test_timeout = int(task.evaluation.get("test_timeout_seconds") or 1800)

        # Execute optional setup_command / configure_command before test_command
        prep_rc = 0
        prep_out_parts: list[str] = []
        prep_err_parts: list[str] = []
        for prep_key in ("setup_command", "configure_command"):
            prep_cmd = str(task.evaluation.get(prep_key) or "").strip()
            if not prep_cmd:
                continue
            try:
                pp = _docker_bash(cid, f"set -e\nexport ORACLE_VARIANT=start\n{prep_cmd}", env=grading_env, timeout=test_timeout)
                prep_rc = pp.returncode
                if pp.stdout:
                    prep_out_parts.append(pp.stdout)
                if pp.stderr:
                    prep_err_parts.append(pp.stderr)
            except subprocess.TimeoutExpired as exc:
                prep_rc = 124
                if isinstance(exc.stdout, str) and exc.stdout:
                    prep_out_parts.append(exc.stdout)
                prep_err_parts.append(f"{prep_key}:TimeoutExpired")
            if prep_rc != 0:
                break

        test_cmd = task.evaluation.get("test_command") or "true"
        t_start = time.time()
        if prep_rc != 0:
            t_rc = prep_rc
            t_out = "\n".join(prep_out_parts)
            t_err = "\n".join(prep_err_parts)
        else:
            try:
                t_proc = _docker_bash(cid, test_cmd, env=grading_env, timeout=test_timeout)
                t_rc = t_proc.returncode
                t_out = "\n".join([*prep_out_parts, t_proc.stdout or ""]) if prep_out_parts else (t_proc.stdout or "")
                t_err = "\n".join([*prep_err_parts, t_proc.stderr or ""]) if prep_err_parts else (t_proc.stderr or "")
            except subprocess.TimeoutExpired as exc:
                t_rc = 124
                t_out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
                t_err = "TestTimeoutExpired"
        t_elapsed = round(time.time() - t_start, 2)

        (output_dir / "test-output.txt").write_text(t_out, encoding="utf-8")
        (output_dir / "test-stderr.txt").write_text(t_err, encoding="utf-8")

        min_exec = int(task.evaluation.get("min_executed_tests") or 0)
        observed_count = None
        if min_exec > 0 and hasattr(evidence, "extract_executed_test_count"):
            observed_count = evidence.extract_executed_test_count(t_out, t_err)
            if t_rc == 0 and (observed_count is None or observed_count < min_exec):
                t_rc = 87

        corr_doc = {
            "returncode": t_rc,
            "elapsed_seconds": t_elapsed,
            "executed_test_count": observed_count,
            "min_executed_tests": min_exec or None,
        }
        (output_dir / "correctness.json").write_text(json.dumps(corr_doc, indent=2) + "\n", encoding="utf-8")

        correctness_ok = (t_rc == 0)
        gates_ok = bool(sub_ok and source_changed and scope_ok and correctness_ok)

        # Axis 3: Deterministic Static Code Metrics (O)
        static_report = None
        if source_changed and reviewed_path and len(before_txt) <= 300_000 and len(after_txt) <= 300_000:
            try:
                static_report = compare_sources(
                    before_txt.encode("utf-8"),
                    after_txt.encode("utf-8"),
                    reviewed_path,
                    test_returncode=t_rc,
                    scope_ok=scope_ok,
                    source_complete=True,
                )
                (output_dir / "objective-metrics.json").write_text(json.dumps(static_report, indent=2) + "\n", encoding="utf-8")
            except Exception:
                static_report = None

        # Gate 2: Official Three-Family Unanimous Judge Panel (J)
        judge_votes: list[dict[str, Any]] = []
        if gates_ok and not skip_judges:
            gt_patch = _load_grader_only_reference_patch(task.id, reference_patches_dir)
            evidence_payload: dict[str, Any] = {
                "repo": task.repo,
                "category": task.category,
                "reviewed_file": reviewed_path,
                "review_comment": task.task_instruction,
                "changed_files": changed_files,
                "before_reviewed_file": before_txt[:60_000],
                "after_reviewed_file": after_txt[:60_000],
                "production_diff": src_patch[:120_000],
                "tests_passed": correctness_ok,
            }
            if gt_patch:
                evidence_payload["human_reference_patch"] = gt_patch
            (output_dir / "review-evidence.json").write_text(json.dumps(evidence_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            sys_prompt = judges.build_judge_system_prompt(
                task.category,
                has_human_reference=bool(gt_patch),
                sync_test_files=touched_sync or None,
                allow_dynamic_sync=False,
            )
            judge_votes = judges.run_judge_panel(
                evidence_payload,
                judges=judge_models,
                endpoints=endpoints,
                system_prompt=sys_prompt,
            )

        min_q = int(task.evaluation.get("minimum_quality_score") or 4)
        panel = scoring.evaluate_panel_verdict(
            judge_votes,
            gates_ok=gates_ok,
            model_name=model_name,
            required_judges=tuple(judge_models),
            min_quality=min_q,
        )

        result_doc = {
            "schema": "reviewbench-m-result/v1",
            "task_id": task.id,
            "repo": task.repo,
            "category": task.category,
            "lane": task.lane,
            "model": model_name,
            "complete": True,
            "generation": {
                "exit_status": exit_status,
                "n_calls": gen_doc.get("n_calls", 0),
            },
            "source_changed": source_changed,
            "scope_ok": scope_ok,
            "correctness_ok": correctness_ok,
            "gate_1_passed": gates_ok,
            "resolved": panel["resolved"],
            "passed": panel["resolved"],
            "green_test_trap": panel["green_test_trap"],
            "lofo_resolved": panel["lofo_resolved"],
            "passing_judge_count": panel["passing_judge_count"],
            "required_judges": panel["required_judges"],
            "judges": judge_votes,
            "objective_metrics": (static_report or {}).get("deltas"),
        }
        (output_dir / "result.json").write_text(json.dumps(result_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return result_doc
    finally:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True)
