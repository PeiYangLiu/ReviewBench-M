"""Leaderboard aggregation: Gate 1, unanimous 3-family Resolved (3/3), LOFO, bootstrap 95% CIs, and exact McNemar + Holm-Bonferroni."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
import numpy as np
from scipy import stats

from . import scoring
from .tasks import load_scope_ids


def exact_mcnemar_p(vec_a: np.ndarray, vec_b: np.ndarray) -> tuple[int, int, float]:
    """Two-sided exact McNemar test over paired binary outcomes."""
    wins_a = int(np.sum((vec_a == 1) & (vec_b == 0)))
    wins_b = int(np.sum((vec_a == 0) & (vec_b == 1)))
    n = wins_a + wins_b
    if n == 0:
        return wins_a, wins_b, 1.0
    pv = float(stats.binomtest(wins_a, n, 0.5, alternative="two-sided").pvalue)
    return wins_a, wins_b, pv


def compute_leaderboard(
    models_root: Path,
    *,
    scope_ids: list[str] | None = None,
    required_judges: tuple[str, ...] = scoring.OFFICIAL_JUDGES,
    n_boot: int = 10000,
    seed: int = 42,
) -> dict[str, Any]:
    s_ids = scope_ids or load_scope_ids()
    n_tasks = len(s_ids)
    model_dirs = sorted([d for d in models_root.iterdir() if d.is_dir() and not d.name.startswith(".")])
    rng = np.random.default_rng(seed)
    boot_idx = rng.integers(0, n_tasks, size=(n_boot, n_tasks)) if n_tasks > 0 else np.empty((0, 0), dtype=int)

    rows: list[dict[str, Any]] = []
    resolved_vecs: dict[str, np.ndarray] = {}

    for mdir in model_dirs:
        m = mdir.name
        completed_cnt = sub_cnt = scope_cnt = gate1_cnt = resolved_cnt = trap_cnt = lofo_cnt = 0
        res_vec = np.zeros(n_tasks, dtype=int)

        for idx, tid in enumerate(s_ids):
            rf = mdir / tid / "result.json"
            if not rf.is_file():
                continue
            completed_cnt += 1
            r = json.loads(rf.read_text())
            is_term = scoring.is_terminal_model_failure(r)
            sub_ok = (not is_term) and ((r.get("generation") or {}).get("exit_status") == "Submitted")
            src_ch = False if is_term else bool(r.get("source_changed"))
            sc_ok = False if is_term else bool(r.get("scope_ok"))
            t_ok = False if is_term else bool(r.get("correctness_ok"))
            g_ok = bool(sub_ok and src_ch and sc_ok and t_ok)

            if sub_ok:
                sub_cnt += 1
            if sub_ok and src_ch and sc_ok:
                scope_cnt += 1
            if g_ok:
                gate1_cnt += 1

            panel = scoring.evaluate_panel_verdict(
                r.get("judges") or [],
                gates_ok=g_ok,
                model_name=m,
                required_judges=required_judges,
            )
            if panel["resolved"]:
                resolved_cnt += 1
                res_vec[idx] = 1
            elif panel["green_test_trap"]:
                trap_cnt += 1
            if panel["lofo_resolved"]:
                lofo_cnt += 1

        resolved_vecs[m] = res_vec
        if n_tasks > 0:
            boot = res_vec[boot_idx].mean(axis=1) * 100.0
            lo, hi = np.percentile(boot, [2.5, 97.5])
            gate1_pct = round(gate1_cnt / n_tasks * 100.0, 2)
            res_pct = round(resolved_cnt / n_tasks * 100.0, 2)
            lofo_pct = round(lofo_cnt / n_tasks * 100.0, 2)
        else:
            lo = hi = gate1_pct = res_pct = lofo_pct = 0.0

        rows.append({
            "model": m,
            "n_tasks": n_tasks,
            "completed": completed_cnt,
            "submitted": sub_cnt,
            "in_scope": scope_cnt,
            "gate_1": gate1_cnt,
            "gate_1_pct": gate1_pct,
            "resolved": resolved_cnt,
            "resolved_pct": res_pct,
            "green_test_traps": trap_cnt,
            "ci95": [round(float(lo), 1), round(float(hi), 1)],
            "resolved_over_gate_1_pct": round((resolved_cnt / gate1_cnt * 100.0) if gate1_cnt else 0.0, 1),
            "lofo": lofo_cnt,
            "lofo_pct": lofo_pct,
        })

    rows.sort(key=lambda r: (-r["resolved"], -r["gate_1"], r["model"]))

    # Pairwise exact two-sided McNemar + Holm-Bonferroni correction
    m_names = [r["model"] for r in rows]
    raw_pairs: list[tuple[float, str, str, int, int]] = []
    for i in range(len(m_names)):
        for j in range(i + 1, len(m_names)):
            wa, wb, pv = exact_mcnemar_p(resolved_vecs[m_names[i]], resolved_vecs[m_names[j]])
            raw_pairs.append((pv, m_names[i], m_names[j], wa, wb))
    raw_pairs.sort(key=lambda x: x[0])

    holm_pairs = []
    running_max = 0.0
    m_total = len(raw_pairs)
    for k, (pv, ma, mb, wa, wb) in enumerate(raw_pairs):
        running_max = max(running_max, min(1.0, pv * (m_total - k)))
        holm_pairs.append({
            "model_a": ma,
            "model_b": mb,
            "wins_a": wa,
            "wins_b": wb,
            "p_raw": pv,
            "p_holm": round(running_max, 6),
        })

    return {
        "n_tasks": n_tasks,
        "required_judges": list(required_judges),
        "leaderboard": rows,
        "pairwise_mcnemar_holm": holm_pairs,
    }


def format_markdown_table(summary: dict[str, Any]) -> str:
    n_tasks = summary.get("n_tasks", 100)
    lines = [
        "| # | Model | Done | Gate 1 | Resolved (3/3) | 95% CI | Res. / Gate 1 | LOFO |",
        "|---:|:---|---:|---:|---:|:---:|---:|---:|",
    ]
    for idx, r in enumerate(summary["leaderboard"], 1):
        ci = f"[{r['ci95'][0]:.1f}, {r['ci95'][1]:.1f}]"
        lines.append(
            f"| {idx} | {r['model']} | {r['completed']}/{n_tasks} | "
            f"{r['gate_1']} ({r['gate_1_pct']:.1f}%) | "
            f"**{r['resolved']} ({r['resolved_pct']:.1f}%)** | {ci} | "
            f"{r['resolved_over_gate_1_pct']:.1f}% | {r['lofo']} |"
        )
    return "\n".join(lines) + "\n"
