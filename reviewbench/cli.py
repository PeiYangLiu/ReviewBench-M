"""Unified CLI for ReviewBench-M (`reviewbench`)."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import subprocess

from .tasks import load_tasks


def _load_endpoints(config_path: str | None) -> dict:
    if not config_path:
        return {}
    import yaml
    doc = yaml.safe_load(Path(config_path).read_text()) or {}
    return doc.get("endpoints") or doc


def cmd_list_tasks(args: argparse.Namespace) -> int:
    tasks = load_tasks()
    selected = [
        t for t in tasks.values()
        if (not args.lane or t.lane == args.lane) and (not args.category or t.category == args.category)
    ]
    for t in selected:
        print(f"{t.id}\t{t.lane}\t{t.category}\t{t.inferred_language}\t{t.docker_image}")
    print(f"Total selected tasks: {len(selected)}", flush=True)
    return 0


def cmd_pull_images(args: argparse.Namespace) -> int:
    tasks = load_tasks()
    ids = [args.task_id] if args.task_id else [t.id for t in tasks.values() if (not args.lane or t.lane == args.lane)]

    def _pull_one(tid: str) -> str:
        img = tasks[tid].docker_image
        subprocess.run(["docker", "pull", img], check=True)
        return img

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(_pull_one, tid): tid for tid in ids}
        for i, fut in enumerate(as_completed(futs), 1):
            img = fut.result()
            print(f"[{i}/{len(ids)}] Pulled {img}", flush=True)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from .grader import grade_candidate
    from .runner import run_solver_rollout
    tasks = load_tasks()
    endpoints = _load_endpoints(args.endpoints_config)
    m_cfg = endpoints.get(args.model) or {}
    tids = [args.task_id] if args.task_id else [t.id for t in tasks.values() if (not args.lane or t.lane == args.lane)]
    out_root = Path(args.output_dir) / "models" / args.model

    def _process(tid: str) -> tuple[str, dict]:
        task = tasks[tid]
        t_out = out_root / tid
        if not args.grade_only:
            run_solver_rollout(
                task,
                model_name=args.model,
                output_dir=t_out,
                api_model=args.api_model or m_cfg.get("api_model"),
                api_base=args.api_base or m_cfg.get("base_url"),
                api_key=args.api_key or m_cfg.get("api_key"),
                reasoning_effort=m_cfg.get("reasoning_effort"),
                max_tokens=m_cfg.get("max_tokens"),
                step_limit=args.step_limit,
            )
        if args.solve_only:
            return tid, {"solve_only": True}
        judge_list = [x.strip() for x in args.judges.split(",") if x.strip()] if args.judges else None
        ref_dir = Path(args.reference_patches_dir) if args.reference_patches_dir else None
        res = grade_candidate(
            task,
            model_name=args.model,
            output_dir=t_out,
            judge_models=judge_list or ("gpt-6-astra", "claude-fable-5.2", "gemini-4-carbon"),
            endpoints=endpoints,
            reference_patches_dir=ref_dir,
            skip_judges=args.skip_judges,
        )
        return tid, res

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(_process, tid): tid for tid in tids}
        for idx, fut in enumerate(as_completed(futs), 1):
            tid, res = fut.result()
            if res.get("solve_only"):
                print(f"[{idx}/{len(tids)}] {tid}: solve_only=True", flush=True)
            else:
                print(
                    f"[{idx}/{len(tids)}] {tid}: Gate1={res.get('gate_1_passed')} "
                    f"Resolved={res.get('resolved')} ({res.get('passing_judge_count')}/{len(res.get('required_judges') or ())})",
                    flush=True,
                )
    return 0


def cmd_leaderboard(args: argparse.Namespace) -> int:
    from .leaderboard import compute_leaderboard, format_markdown_table
    models_root = Path(args.models_dir)
    if (models_root / "models").is_dir():
        models_root = models_root / "models"
    summary = compute_leaderboard(models_root)
    print(format_markdown_table(summary))
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(summary, indent=2) + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="reviewbench", description="ReviewBench-M Benchmark Harness")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ls = sub.add_parser("list-tasks", help="List benchmark tasks")
    p_ls.add_argument("--lane", default=None)
    p_ls.add_argument("--category", default=None)
    p_ls.set_defaults(func=cmd_list_tasks)

    p_pull = sub.add_parser("pull-images", help="Pull offline task images from Docker Hub (ttv56/reviewbench)")
    p_pull.add_argument("--task-id", default=None)
    p_pull.add_argument("--lane", default=None)
    p_pull.add_argument("--workers", type=int, default=4)
    p_pull.set_defaults(func=cmd_pull_images)

    p_run = sub.add_parser("run", help="Run container rollouts and/or three-stage grading")
    p_run.add_argument("--model", required=True, help="Candidate model identifier")
    p_run.add_argument("--api-model", default=None, help="LiteLLM / OpenAI model string if different from --model")
    p_run.add_argument("--api-base", default=None, help="OpenAI-compatible base URL")
    p_run.add_argument("--api-key", default=None, help="API key")
    p_run.add_argument("--endpoints-config", default=None, help="YAML file with model & judge endpoints")
    p_run.add_argument("--task-id", default=None, help="Single task ID (omit to run full benchmark)")
    p_run.add_argument("--lane", default=None, help="Filter by container execution lane")
    p_run.add_argument("--output-dir", default="runs/default", help="Output campaign directory")
    p_run.add_argument("--step-limit", type=int, default=200)
    p_run.add_argument("--workers", type=int, default=4)
    p_run.add_argument("--solve-only", action="store_true")
    p_run.add_argument("--grade-only", action="store_true")
    p_run.add_argument("--skip-judges", action="store_true")
    p_run.add_argument("--judges", default="", help="Comma-separated judge models (default: gpt-6-astra,claude-fable-5.2,gemini-4-carbon)")
    p_run.add_argument("--reference-patches-dir", default="", help="Optional host-only directory of grader reference <task_id>.patch files for reference-guided judging")
    p_run.set_defaults(func=cmd_run)

    p_lb = sub.add_parser("leaderboard", help="Compute Gate 1, Resolved (3/3), LOFO, bootstrap 95%% CIs, and exact McNemar-Holm tests")
    p_lb.add_argument("--models-dir", required=True, help="Path to campaign directory or models/ subdirectory")
    p_lb.add_argument("--json-out", default=None, help="Optional path to save full JSON leaderboard report")
    p_lb.set_defaults(func=cmd_leaderboard)

    args = parser.parse_args(argv)
    return args.func(args)
