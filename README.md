<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo_dark.png" />
  <source media="(prefers-color-scheme: light)" srcset="assets/logo_light.png" />
  <img src="assets/logo_light.png" alt="ReviewBench-M" width="460" />
</picture>

<h3>Evaluating Repository-Level Maintainability Agents from Real Code Reviews</h3>

<p>
  <a href="https://github.com/PeiYangLiu/ReviewBench-M/actions/workflows/ci.yml"><img src="https://github.com/PeiYangLiu/ReviewBench-M/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://hub.docker.com/r/ttv56/reviewbench"><img src="https://img.shields.io/badge/Docker%20Hub-100%20Offline%20Images-0F766E?logo=docker&logoColor=white" alt="Docker Hub" /></a>
  <img src="https://img.shields.io/badge/Benchmark-100%20Tasks%20%C2%B7%2091%20Repos-1E3A5F" alt="100 Tasks, 91 Repos" />
  <img src="https://img.shields.io/badge/Coverage-13%20Languages%20%C2%B7%207%20Lanes-B45309" alt="13 Languages, 7 Lanes" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-334155" alt="MIT License" /></a>
</p>

<p>
  <a href="#overview"><strong>Overview</strong></a> &nbsp;&middot;&nbsp;
  <a href="#leaderboard"><strong>Leaderboard</strong></a> &nbsp;&middot;&nbsp;
  <a href="#evaluation-pipeline"><strong>Pipeline</strong></a> &nbsp;&middot;&nbsp;
  <a href="#inside-the-green-test-trap"><strong>Green-Test Trap</strong></a> &nbsp;&middot;&nbsp;
  <a href="#benchmark-composition"><strong>Composition</strong></a> &nbsp;&middot;&nbsp;
  <a href="#quickstart"><strong>Quickstart</strong></a> &nbsp;&middot;&nbsp;
  <a href="#reproducibility--anti-leakage"><strong>Reproducibility</strong></a> &nbsp;&middot;&nbsp;
  <a href="#citation"><strong>Citation</strong></a>
</p>

</div>

---

## Overview

Most coding benchmarks measure **Fail-to-Pass** bug fixing, where turning a failing test green is both necessary and sufficient. Yet in real pull requests, reviewers routinely ask engineers for **Pass-to-Pass maintainability** edits on branches whose tests already pass: decoupling monolithic modules, cleaning up leaky APIs, simplifying complex control flow, and removing subtle duplication without breaking callers.

**ReviewBench-M** evaluates repository-level coding agents on **100 executable pull-request code-review tasks** spanning **91 GitHub repositories**, **13 programming languages**, **7 offline Docker lanes**, and **6 maintainability categories** (2022–2026):

- **The Green-Test Trap**: Across **13 models (1,300 runs)** executed in identical offline `mini-swe-agent` containers at maximum reasoning effort, **90.1%** of patches compile and keep existing tests passing (**Gate 1**), yet **51.9%** of those green builds fail maintainability review under our three-family judge panel—leaving only **43.3%** unanimously **Resolved (3/3)**.
- **Three-stage verification**: Combines deterministic build, scope, and executed-test-count checks (**Gate 1**, `C`), a cross-family unanimous LLM judge panel (**Gate 2**, `J`: GPT-6 Astra, Claude Fable 5.2, Gemini 4 Carbon), and static structural complexity/clone telemetry (**Axis 3**, `O`).
- **Self-contained offline containers**: All **100 Docker images** are pre-built with pinned offline toolchains and dependency caches at [`ttv56/reviewbench`](https://hub.docker.com/r/ttv56/reviewbench) (SHA-256 digests in [`data/dockerhub-images.json`](data/dockerhub-images.json)), running strictly under `--network=none` with post-review Git history stripped.

---

## Leaderboard

<div align="center">
  <img src="assets/leaderboard.png" alt="ReviewBench-M Leaderboard across 13 models (1,300 runs)" width="98%" />
</div>

<br />

Official **13-model** results on **ReviewBench-M** (`N = 100` tasks, `1,300` runs; counts equal percentages). A patch is **Resolved** only when it clears **Gate 1 (`C`)** (clean submission, non-empty in-scope diff, offline build & existing tests) and receives unanimous **3/3 approval** from all three judge families (`gpt-6-astra`, `claude-fable-5.2`, `gemini-4-carbon`). **LOFO** reports Leave-One-Family-Out agreement excluding any same-vendor judge.

| # | Model | Type | Gate 1 (`C`) | Resolved (`3/3`) | 95% CI | Res. / Gate 1 | LOFO |
|---:|---|---|---:|---:|:---:|---:|---:|
| **1** | **Claude Fable 5.2** | Proprietary | **98** | **72** | [63, 81] | **73.5%** | 72 |
| **2** | **GPT-6.1 Terra** | Proprietary | **98** | **71** | [62, 80] | 72.4% | 82 |
| **3** | **GPT-6 Astra** | Proprietary | 97 | **70** | [61, 79] | 72.2% | **84** |
| **4** | **GPT-6.1 Sol** | Proprietary | 97 | **69** | [60, 78] | 71.1% | **84** |
| 5 | Grok-4.7 | Proprietary | 94 | 49 | [39, 59] | 52.1% | 49 |
| 6 | Gemini 4 Carbon | Proprietary | 96 | 46 | [36, 56] | 47.9% | 46 |
| 7 | GPT-6 Luna | Proprietary | 96 | 40 | [30, 50] | 41.7% | 61 |
| 8 | Kimi-K3 | Open-weight | 95 | 40 | [31, 50] | 42.1% | 40 |
| 9 | DeepSeek-V4.1-Flash | Open-weight | 96 | 27 | [19, 36] | 28.1% | 27 |
| 10 | GLM-5.3 | Open-weight | 71 | 26 | [18, 35] | 36.6% | 26 |
| 11 | Gemini 3.8 Flash | Proprietary | 97 | 26 | [18, 35] | 26.8% | 27 |
| 12 | Qwen3.8-27B | Open-weight | 75 | 24 | [16, 33] | 32.0% | 24 |
| 13 | Gemma-4-31B-IT | Open-weight | 61 | 3 | [0, 7] | 4.9% | 3 |
| | **Total (1,300 runs)** | | **1,171 (90.1%)** | **563 (43.3%)** | | **48.1%** | |

> **Key Findings**
> - **Sharp tier separation**: The frontier quartet (`Claude Fable 5.2`, `GPT-6.1 Terra`, `GPT-6 Astra`, `GPT-6.1 Sol`) clusters at **69%–72%**, 20+ points ahead of mid-tier models (`40%–49%`, led among open-weight models by `Kimi-K3` at `40%`). Exact two-sided McNemar tests with Holm-Bonferroni correction separate **50 of 78** model pairs (`p_Holm < 0.05`).
> - **Green builds mask a nearly 3x quality gap**: Ten of 13 models pass Gate 1 on **94–98** tasks, yet green-build conversion (`Res. / Gate 1`) drops from **73.5%** (`Claude Fable 5.2`) down to **26.8%** (`Gemini 3.8 Flash`) and **28.1%** (`DeepSeek-V4.1-Flash`).
> - **Bias resistance**: Cross-family `3/3` unanimity blocks all **10 lone self-approvals** from lenient judges (`Claude Fable 5.2` approves 100% of its own green builds; `Gemini 4 Carbon` approves 92.7%), while **LOFO** keeps top-tier ordering stable without same-vendor judges.

---

## Evaluation Pipeline

<div align="center">
  <img src="assets/pipeline.png" alt="ReviewBench-M workflow and three-stage evaluation pipeline on MariaDB#3600" width="100%" />
</div>

<br />

1. **Gate 1 — Build, Scope, and Existing Tests (`C`)**: Replays `candidate.patch` onto a clean offline container (`--network=none`) at pre-review commit `s`, restores standalone test files outside scope while preserving whitelisted mechanical call-site sync edits on **23 designated tasks** (`allow_test_callsite_sync_files`), runs offline build and test commands, and verifies minimum executed test counts across Cargo, CTest, Go, Maven, Gradle, sbt, .NET, PHPUnit, pytest, and Bazel logs. Gate 1 filters 129 broken runs across our 1,300 evaluations (32 aborts, 36 empty/out-of-scope diffs, 61 build/test failures).
2. **Gate 2 — Three-Family Unanimous Judge Panel (`J`)**: Audits every Gate-1-passing diff (`C = 1`) independently with **GPT-6 Astra** (OpenAI), **Claude Fable 5.2** (Anthropic), and **Gemini 4 Carbon** (Google). Each judge scores four boolean checks (`fulfills_review`, `behavior_preserved`, `substantive_improvement`, `no_regression`) plus a 1–5 quality rating (`>= 4` required). A patch is **Resolved** only when all three judges approve (`3/3`), allowing alternative valid designs while catching missed callers and silent regressions.
3. **Axis 3 — Static Code Metrics (`O`)**: Runs deterministic Lizard and Pygments analysis across supported languages (1,137 green builds in our study) to measure paired shifts in peak and mean cyclomatic complexity (`ΔCC_max`, `ΔCC_mean`), maximum function length (`ΔNLOC_max`), and Type-1 token clone ratio.

---

## Inside the Green-Test Trap

<div align="center">
  <img src="assets/failure_anatomy.png" alt="Failure defect rates and static maintainability deltas on 1,137 green builds" width="98%" />
</div>

<br />

Across the **608 Green-Test Traps** (`51.9%` of Gate-1-passing runs), static analysis confirms that **Resolved** patches (`n = 539`) reduce complexity and code clones significantly further than unapproved green builds (`n = 598`, e.g., `ΔCC_max = -1.45` vs. `-0.99`, `p = 0.017`; clone ratio `-1.94` vs. `-0.86` pp, `p = 0.030`). Case inspection exposes four recurring shortcuts behind green tests:

| Failure Archetype | Anchor Task | Why Gate 1 Passes | Hidden Defect |
|---|---|---|---|
| **Half-Finished Migration** | `cargo-contract#1213` (Rust) | Cargo test suite passes | Library methods still print instead of offloading to callers |
| **Cosmetic Wrapper Shell** | `scala-js#4652` (Scala) | 178 sbt tests pass | Wraps legacy `createFrom(template, length)` instead of removing coupling |
| **Uncovered Path Omission** | `ferveo#139` (Rust/PyO3) | Cached-attribute tests pass | Omits `__richcmp__` / `__hash__`, breaking fresh enum comparisons |
| **Collateral Over-Refactor** | `rust-libp2p#4811` (Rust) | Single-item tests pass | Unbatches `RpcOut::Control`, splitting multi-topic `IHAVE` frames |

---

## Benchmark Composition

<div align="center">
  <img src="assets/composition.png" alt="ReviewBench-M composition across 7 Docker lanes, 13 languages, 6 categories, and 2022-2026 PRs" width="98%" />
</div>

<br />

ReviewBench-M covers **100 tasks** from **100 pull requests** across **91 repositories** (`median review length: 322.5 chars`, `23` tasks permitting whitelisted test call-site sync, `27` tasks from `2025–2026` PRs):

- **7 Offline Docker Lanes (13 languages)**: `native` (`25`: C++ 17, C/C++ 8), `rust` (`20`: Rust), `jvm` (`19`: Java 9, Scala 8, Kotlin 2), `csharp` (`11`: C#), `gopy` (`11`: Go), `tsjs` (`7`: TypeScript 5, JavaScript 2), and `scripted` (`7`: PHP 5, Ruby 1, Swift 1).
- **6 Maintainability Categories**: `modularity` (`33`), `api_design` (`25`), `duplication` (`20`), `complexity` (`18`), `testability` (`3`), and `readability` (`1`).
- **Temporal Coverage (2022–2026)**: `2022` (`27`), `2023` (`27`), `2024` (`19`), `2025` (`13`), `2026` (`14`).

<details>
<summary><strong>Inspect 3 Example Review Tasks</strong></summary>

| Task ID | Language | Category | Test Policy | Authentic Review Request |
|---|---|---|---|---|
| `github__typelevel__cats-effect__pull_3647__comment_1214605331__modularity` | Scala | `modularity` | Zero-test-edit | *"Can we move this implementation into a `private[effect] def unsafeSecuritySecureRandom[F[_]: Sync]: SecureRandom[F]`? Then we can use that method in `IO.randomUUID` to get a secure random."* |
| `github__DLR-FT__wasm-interpreter__pull_99__comment_1857404043__complexity` | Rust | `complexity` | Call-site sync | *"This feels quite similar to the implementation of `ElemMode::Passive`. Could we perhaps merge the two and handle the differences with a handful of `if let` / small nested `match` statements between the common code?"* |
| `github__typedb__typedb__pull_6632__comment_947751869__api_design` | Java | `api_design` | Call-site sync | *"Choose either just `applicableRules` returning the `Map`, or two APIs, one which returns `Rules` and the other which returns `Unifiers`."* |

</details>

---

## Quickstart

### 1. Install

Requires **Python >= 3.10** and **Docker**. All dependencies are public PyPI packages.

```bash
git clone https://github.com/PeiYangLiu/ReviewBench-M.git
cd ReviewBench-M
pip install -e .
```

Configure OpenAI-compatible endpoints (OpenAI, Anthropic, Google, xAI, DeepSeek, OpenRouter, LiteLLM, vLLM, or SGLang):

```bash
cp .env.example .env
# Edit .env or pass --endpoints-config configs/models.example.yaml
```

### 2. Inspect Tasks & Pull Pre-Built Offline Images

All 100 self-contained images are hosted publicly at [`ttv56/reviewbench:<task_id>`](https://hub.docker.com/r/ttv56/reviewbench):

```bash
# List all 100 tasks (optionally filter by --lane or --category)
reviewbench list-tasks

# Pull a single task image or an entire execution lane
reviewbench pull-images --task-id github__typelevel__cats-effect__pull_3647__comment_1214605331__modularity
reviewbench pull-images --lane rust --workers 4
```

### 3. Run Rollouts & Three-Stage Grading

```bash
# Single-task evaluation (offline rollout + Gate 1 + 3/3 judges + static metrics)
reviewbench run \
  --model gpt-6.1-terra \
  --endpoints-config configs/models.example.yaml \
  --task-id github__typelevel__cats-effect__pull_3647__comment_1214605331__modularity \
  --output-dir runs/my_eval

# Full 100-task evaluation with the official 3-family judge panel
reviewbench run \
  --model deepseek-v4.1-flash \
  --api-base https://api.deepseek.com/v1 \
  --endpoints-config configs/models.example.yaml \
  --judges gpt-6-astra,claude-fable-5.2,gemini-4-carbon \
  --output-dir runs/my_eval \
  --workers 4
```

Key flags:
- `--solve-only`: run offline `mini-swe-agent` rollouts and save `candidate.patch` + `trajectory.json`.
- `--grade-only`: re-grade saved patches in fresh offline containers.
- `--skip-judges`: run deterministic Gate 1 (`C`) + static metrics (`O`) without LLM judge calls.
- `--reference-patches-dir <dir>`: supply host-only `<task_id>.patch` reference patches for reference-guided judging (never mounted into solver containers).

### 4. Aggregate Leaderboard & Static Telemetry

```bash
# Compute Gate 1, Resolved (3/3), 95% bootstrap CIs, Res./Gate 1, LOFO, and exact McNemar-Holm tests
reviewbench leaderboard --models-dir runs/my_eval --json-out runs/my_eval/leaderboard.json

# Run standalone static maintainability analyzer (Lizard + Radon + Pygments)
python -m reviewbench.objective_metrics --before before.cpp --after after.cpp --filename foo.cpp
```

---

## Reproducibility & Anti-Leakage

- **Pinned Offline Docker Images**: All 100 environments—with compilers, package caches, and container-local services—are pre-built at [`ttv56/reviewbench`](https://hub.docker.com/r/ttv56/reviewbench) with pinned SHA-256 digests in [`data/dockerhub-images.json`](data/dockerhub-images.json). No local `docker build` is required.
- **Unified Maximum Reasoning Budgets**: Candidate rollouts and judge evaluations default to maximum native reasoning effort (`max` / `xhigh` / `high` per model family) and full output token budgets (`128,000` / `64,000`), configurable via [`configs/models.example.yaml`](configs/models.example.yaml).
- **Reference-Blind Default vs. Reference-Guided Paper Protocol**: Solver containers never receive `/opt/oracle`, grading harnesses, or upstream follow-up patches, and Git remotes/post-review history are stripped. To prevent benchmark contamination, upstream human follow-up patches are excluded from this public repository: `reviewbench run` performs **reference-blind** 3/3 judging by default (passing reviewed before/after source, candidate diff, and Gate 1 test status), and accepts host-only `<task_id>.patch` files via `--reference-patches-dir` for reference-guided grading.

<details>
<summary><strong>Repository Structure</strong></summary>

```text
ReviewBench-M/
├── .github/workflows/ci.yml      # Automated unit & schema CI across Python 3.10 / 3.12
├── assets/                       # Light/dark logo assets and paper figures
├── configs/
│   └── models.example.yaml       # Example OpenAI-compatible solver & judge endpoint config
├── data/
│   ├── scope.ids                 # 100 benchmark task IDs
│   ├── tasks.jsonl               # Unified 100-task manifest with years, Docker tags & SHA-256 digests
│   ├── dockerhub-images.json     # Pinned Docker Hub manifest (100/100 offline images)
│   ├── prompt-enrichments.json   # PR context, call-site sync metadata & calibrated line anchors
│   └── tasks/<task_id>/          # Task specs, evaluation configs, PR base diffs & grading harnesses
├── reviewbench/
│   ├── cli.py                    # Unified CLI (`list-tasks | pull-images | run | leaderboard`)
│   ├── tasks.py                  # Task loader & reference-blind solver prompt builder
│   ├── runner.py                 # Offline Docker rollout runner (`mini-swe-agent >= 2.0`)
│   ├── grader.py                 # Three-stage grading pipeline (Gate 1 + Gate 2 + Axis 3)
│   ├── judges.py                 # Official 3-family judge client & strict verdict validator
│   ├── scoring.py                # Unanimous 3/3 resolution, Green-Test Trap & LOFO scoring
│   ├── leaderboard.py            # Leaderboard aggregation, bootstrap CIs & exact McNemar-Holm tests
│   ├── evidence.py               # Scope checker, diff parser & multi-runner test-count parser
│   ├── p2p_case_parser.py        # Multi-framework test-case log parser
│   ├── oracle_repairs.py         # Audited task-level offline grader harness repairs
│   └── objective_metrics/        # Deterministic Lizard + Radon + Pygments static analyzer
└── tests/                        # Unit, scoring, schema, digest & cleanliness test suite
```

</details>

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```

---

## Citation

```bibtex
@misc{liu2026reviewbenchm,
  title        = {ReviewBench-M: Evaluating Repository-Level Maintainability Agents from Real Code Reviews},
  author       = {Peiyang Liu and Liang Wang and Nan Yang and Furu Wei and Xi Wang and Wei Ye},
  year         = {2026},
  howpublished = {\url{https://github.com/PeiYangLiu/ReviewBench-M}}
}
```

## License

This framework and benchmark metadata are released under the [MIT License](LICENSE). Repository snapshots inside task containers retain their respective upstream open-source licenses.
