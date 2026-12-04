"""Interactive network-isolated Docker container rollout via mini-swe-agent >= 2.0."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import time
from typing import Any
from uuid import uuid4

from .judges import default_max_output_tokens, default_max_reasoning_effort
from .tasks import BenchmarkTask, build_solver_prompt

SOLVER_SYSTEM_TEMPLATE = (
    "You are an experienced software engineer addressing pull-request maintainability "
    "reviews using a computer shell."
)

SOLVER_INSTANCE_TEMPLATE = """{{task}}

Working directory: {{cwd}}

INSTRUCTIONS:
1. Implement the requested maintainability refactoring cleanly while preserving existing runtime behavior.
2. Pre-review pull-request diff context (when available) is stored at `/tmp/pr-base-to-start.diff`.
3. Cross-file refactoring and new production helper modules are encouraged within the allowed production scope.
4. Do not modify standalone test files, test runners, or unrelated modules unless explicitly listed in permitted call-site sync files.
5. Build the project, run relevant existing tests inside `/workspace` to verify zero behavioral regressions, remove temporary files, and inspect `git status` / `git diff`.

To finish, execute `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT` in a standalone successful bash command. Do not commit your changes; uncommitted worktree edits in `/workspace` are collected automatically.
"""


def _docker_exec(cid: str, script: str, *, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "exec", "-u", "0", "-w", "/workspace", cid, "sh", "-c",
         'if [ -x /bin/bash ]; then exec /bin/bash -lc "$1"; else exec /bin/sh -c "$1"; fi', "rb-sh", script],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def ensure_image_present(image: str, *, pull: bool = True) -> None:
    chk = subprocess.run(["docker", "image", "inspect", image], capture_output=True, text=True)
    if chk.returncode == 0:
        return
    if not pull:
        raise RuntimeError(f"Docker image not present locally: {image}")
    subprocess.run(["docker", "pull", image], check=True)


def run_solver_rollout(
    task: BenchmarkTask,
    *,
    model_name: str,
    output_dir: Path,
    api_model: str | None = None,
    api_base: str | None = None,
    api_key: str | None = None,
    reasoning_effort: str | None = None,
    max_tokens: int | None = None,
    step_limit: int = 200,
    wall_timeout: int | None = None,
    cpus: str = "4",
    memory: str = "16g",
) -> dict[str, Any]:
    """Run mini-swe-agent >= 2.0 inside an offline container and export uncommitted patch."""
    from minisweagent.agents.default import DefaultAgent
    from minisweagent.environments.docker import DockerEnvironment
    from minisweagent.models.litellm_model import LitellmModel

    output_dir.mkdir(parents=True, exist_ok=True)
    ensure_image_present(task.docker_image, pull=True)
    prompt = build_solver_prompt(task)
    (output_dir / "prompt.txt").write_text(prompt, encoding="utf-8")

    t0 = time.time()
    wall_s = wall_timeout or int(task.evaluation.get("agent_wall_seconds") or 7200)
    eff = reasoning_effort or default_max_reasoning_effort(model_name)
    out_toks = int(max_tokens or default_max_output_tokens(model_name))

    env = DockerEnvironment(
        image=task.docker_image,
        cwd="/workspace",
        run_args=["--rm", "--network=none", f"--cpus={cpus}", f"--memory={memory}"],
        timeout=300,
        container_timeout=f"{wall_s + 600}s",
    )
    cid = getattr(env, "container_id", None)
    try:
        # Ensure clean offline isolation (strip any /opt/oracle or git remotes if present)
        isolate_cmd = (
            'rm -rf /opt/oracle && '
            'if [ -d /workspace/.git ]; then '
            'for r in $(git -C /workspace remote 2>/dev/null || true); do '
            'git -C /workspace remote remove "$r" 2>/dev/null || true; '
            'done; fi'
        )
        if cid:
            _docker_exec(cid, isolate_cmd, timeout=60)
        else:
            env.execute({"command": isolate_cmd})

        diff_file = task.task_dir / "pr-base-to-start.diff"
        if diff_file.is_file() and cid:
            subprocess.run(["docker", "cp", str(diff_file), f"{cid}:/tmp/pr-base-to-start.diff"], check=False, capture_output=True)

        full_pr_body = (task.enrichment.get("pr_body") or "").strip()
        if len(full_pr_body) > 4000 and cid:
            body_tmp = output_dir / ".pr-description-full.md"
            body_tmp.write_text(full_pr_body, encoding="utf-8")
            subprocess.run(["docker", "cp", str(body_tmp), f"{cid}:/tmp/pr-description-full.md"], check=False, capture_output=True)
            body_tmp.unlink(missing_ok=True)

        m_kwargs: dict[str, Any] = {"max_tokens": out_toks}
        if eff:
            m_kwargs["reasoning_effort"] = eff
        if api_base:
            m_kwargs["api_base"] = api_base
        if api_key:
            m_kwargs["api_key"] = api_key

        llm = LitellmModel(
            model_name=api_model or model_name,
            model_kwargs=m_kwargs,
            cost_tracking="ignore_errors",
        )
        agent = DefaultAgent(
            llm,
            env,
            system_template=SOLVER_SYSTEM_TEMPLATE,
            instance_template=SOLVER_INSTANCE_TEMPLATE,
            step_limit=step_limit,
            cost_limit=0.0,
            wall_time_limit_seconds=wall_s,
        )
        run_out = agent.run(prompt)
        if isinstance(run_out, dict):
            exit_status = str(run_out.get("exit_status") or "Unknown")
        elif isinstance(run_out, tuple) and run_out:
            exit_status = str(run_out[0])
        else:
            exit_status = str(run_out)

        assert cid, "DockerEnvironment did not expose container_id"
        patch_proc = _docker_exec(
            cid,
            "git -C /workspace add -N . >/dev/null 2>&1 || true; git -C /workspace diff --binary HEAD",
            timeout=120,
        )
        patch_text = patch_proc.stdout or ""
        (output_dir / "candidate.patch").write_text(patch_text, encoding="utf-8")

        traj_doc = {
            "model": model_name,
            "task_id": task.id,
            "exit_status": exit_status,
            "elapsed_seconds": round(time.time() - t0, 2),
            "messages": getattr(agent, "messages", []),
        }
        (output_dir / "trajectory.json").write_text(json.dumps(traj_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        gen_doc = {
            "model": model_name,
            "task_id": task.id,
            "exit_status": exit_status,
            "n_calls": getattr(agent, "n_calls", 0) or getattr(llm, "n_calls", 0),
            "elapsed_seconds": round(time.time() - t0, 2),
            "submission": patch_text,
        }
        (output_dir / "generation.json").write_text(json.dumps(gen_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return gen_doc
    finally:
        try:
            env.cleanup()
        except Exception:
            if cid:
                subprocess.run(["docker", "rm", "-f", cid], capture_output=True)
