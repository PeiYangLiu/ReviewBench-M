"""Official ReviewBench-M 3-family unanimous scoring and Leave-One-Family-Out (LOFO) evaluation."""
from __future__ import annotations

from typing import Any

OFFICIAL_JUDGES: tuple[str, ...] = ("gpt-6-astra", "claude-fable-5.2", "gemini-4-carbon")

JUDGE_FAMILY: dict[str, str] = {
    "gpt-6-astra": "openai",
    "claude-fable-5.2": "anthropic",
    "gemini-4-carbon": "google",
}


def infer_model_family(model_name: str) -> str:
    """Map a candidate or judge model identifier to its vendor/model family for LOFO evaluation."""
    low = (model_name or "").strip().lower()
    if low.startswith(("gpt-", "o1-", "o3-", "o4-")) or low in {"o1", "o3", "o4"}:
        return "openai"
    if low.startswith("claude-"):
        return "anthropic"
    if low.startswith(("gemini-", "gemma-")):
        return "google"
    if low.startswith("grok-"):
        return "xai"
    if low.startswith("deepseek-"):
        return "deepseek"
    if low.startswith("kimi-"):
        return "kimi"
    if low.startswith("glm-"):
        return "glm"
    if low.startswith("qwen"):
        return "qwen"
    return low.split("-", 1)[0] if low else "unknown"


def is_terminal_model_failure(rec: dict[str, Any]) -> bool:
    """True for finalized non-retryable solver failures (e.g., context overflow or empty response)."""
    if not isinstance(rec, dict):
        return False
    if rec.get("terminal") is True and rec.get("finalized") is True and rec.get("stage") == "model_failed":
        return True
    failure = rec.get("failure")
    if (
        rec.get("terminal") is True
        and isinstance(failure, dict)
        and failure.get("retry_allowed") is False
        and (rec.get("stage") == "model_failed" or failure.get("kind") in {"context_length_exceeded", "model_failed"})
    ):
        return True
    return False


def single_vote_passes(vote: dict[str, Any] | None, *, min_quality: int = 4) -> bool:
    """Strict per-judge pass rule: decision='pass', all 4 booleans true, quality_score_1_to_5 >= min_quality."""
    if not isinstance(vote, dict) or vote.get("error"):
        return False
    verdict = vote.get("verdict")
    if not isinstance(verdict, dict):
        return False
    try:
        quality = int(verdict.get("quality_score_1_to_5") or 0)
    except (TypeError, ValueError):
        return False
    return (
        str(verdict.get("decision") or "").strip().lower() == "pass"
        and bool(verdict.get("fulfills_review")) is True
        and bool(verdict.get("behavior_preserved")) is True
        and bool(verdict.get("substantive_improvement")) is True
        and bool(verdict.get("no_regression")) is True
        and quality >= min_quality
    )


def index_panel_votes(
    votes: list[dict[str, Any]] | None,
    *,
    required_judges: tuple[str, ...] | list[str] = OFFICIAL_JUDGES,
) -> tuple[dict[str, dict[str, Any]], bool]:
    """Select votes strictly by required judge identity.

    Extra non-panel votes are ignored. Missing, duplicated, or errored required-judge votes
    mark the panel as incomplete.
    """
    required = list(required_judges)
    required_set = set(required)
    selected: dict[str, dict[str, Any]] = {}
    duplicate_seen = False

    for vote in votes or []:
        if not isinstance(vote, dict):
            continue
        jm = str(vote.get("model") or "").strip()
        if jm not in required_set:
            continue
        if jm in selected:
            duplicate_seen = True
            continue
        selected[jm] = vote

    complete = (
        bool(required)
        and not duplicate_seen
        and len(selected) == len(required)
        and all(
            not selected[jm].get("error") and isinstance(selected[jm].get("verdict"), dict)
            for jm in required
        )
    )
    return selected, complete


def evaluate_panel_verdict(
    votes: list[dict[str, Any]] | None,
    *,
    gates_ok: bool,
    model_name: str = "",
    required_judges: tuple[str, ...] | list[str] = OFFICIAL_JUDGES,
    min_quality: int = 4,
) -> dict[str, Any]:
    """Evaluate unanimous panel resolution, Green-Test Trap status, and LOFO agreement."""
    required = list(required_judges)
    selected, panel_complete = index_panel_votes(votes, required_judges=required)
    per_judge_pass = {
        jm: (jm in selected and single_vote_passes(selected[jm], min_quality=min_quality))
        for jm in required
    }
    passing_count = sum(1 for ok in per_judge_pass.values() if ok)
    resolved = bool(gates_ok and panel_complete and passing_count == len(required))

    cand_family = infer_model_family(model_name)
    lofo_judges = [
        jm for jm in required
        if JUDGE_FAMILY.get(jm, infer_model_family(jm)) != cand_family
    ]
    _, lofo_complete = index_panel_votes(votes, required_judges=lofo_judges) if lofo_judges else ({}, False)
    lofo_resolved = bool(
        gates_ok
        and lofo_complete
        and bool(lofo_judges)
        and all(per_judge_pass.get(jm, False) for jm in lofo_judges)
    )

    return {
        "required_judges": required,
        "panel_complete": panel_complete,
        "per_judge_pass": per_judge_pass,
        "passing_judge_count": passing_count,
        "resolved": resolved,
        "green_test_trap": bool(gates_ok and not resolved),
        "lofo_judges": lofo_judges,
        "lofo_resolved": lofo_resolved,
    }
