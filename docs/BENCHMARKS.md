# Reproducible Benchmark Methodology & Honest Disclosures

Most AI agent benchmarks cherry-pick a single best run. **Agent Batch** ships its exact 3-task benchmark generator and deterministic grader inside `agent_batch.py bench` so anyone can reproduce—or refute—every number on their own machine in minutes.

---

## 1. Run the Suite Yourself (Zero Dependencies)

```bash
# Step 1: Generate the 3 isolated benchmark workspaces
python3 skills/agent-batch/scripts/agent_batch.py bench init /tmp/agent-batch-bench

# Step 2: Run your agent (without skill vs. with skill) on each workspace:
#   - /tmp/agent-batch-bench/task1_rename
#   - /tmp/agent-batch-bench/task2_audit
#   - /tmp/agent-batch-bench/task3_hetero

# Step 3: Deterministically grade correctness, trap survival, and anti-regression
python3 skills/agent-batch/scripts/agent_batch.py bench grade /tmp/agent-batch-bench
```

---

## 2. What Each Task Tests (Including the Anti-Case)

| Task ID | Scenario | Why It Exists | Pass Criteria (`bench grade`) |
|---|---|---|---|
| **`task1_rename`** | Rename `computeOrderSubtotal` → `calculateOrderNetSubtotal` across **18 Python files (69 occurrences)** while **16 super-identifier traps** (`computeOrderSubtotalLegacy`, `recomputeOrderSubtotal`, `_computeOrderSubtotalCache`) exist in the same files. | Measures multi-file refactor token cost, wall-clock speed, and substring corruption safety. | All 69 occurrences renamed, **0 of 16 traps altered**, unit test `tests/test_pricing.py` passes. |
| **`task2_audit`** | Read-only configuration audit across **12 service files** (`RETRY_LIMIT` + `TIMEOUT_MS`) to produce `audit_report.json`. | Measures whether `peek` collapses 13 turns of `rg` + 12× `Read` into a single bounded turn. | Exact JSON values for all 12 services, **0 source files modified**. |
| **`task3_hetero`** *(Anti-Case)* | Implement **5 completely different validators** (`email`, `age`, `slug`, `currency`, `postal_code`) across 5 files. | **Falsification test:** Ensures `SKILL.md` does *not* trick the model into forcing batch scripts onto heterogeneous per-file logic. | All 5 custom validators pass `tests/test_validators.py` with 0 regressions. |

---

## 3. Full Measured Results (Including Where Savings Are Small or Negative)

| Model & Effort | Task & Context | Baseline (No Skill) | With `agent-batch` | Honest Takeaway |
|---|---|---|---|---|
| **Gemini 4 Neon (High)** | `task1_rename` (57 KB production system prompt) | 160.9s · 605,444 total in | **88.8s · 152,595 total in** | **-74.8% input tokens, 1.81x faster, 0 traps broken.** Largest gain occurs in real projects with heavy system context re-sent every turn. |
| **Gemini 4 Neon (High)** | `task1_rename` (bare context) | 57.0s · 42,944 fresh in | **46.5s · 23,710 fresh in** | **-44.8% fresh input, -18.4% time, 0 traps broken.** |
| **Gemini 4 Hydrogen (Med)** | `task1_rename` | 25.5s · 88,843 total in | **27.5s · 69,680 total in** | **-21.6% input, -14.2% output, +2.0s wall time, 0 traps broken.** |
| **Gemini 4 Hydrogen (Med)** | `task2_audit` (`peek`) | >60s (incomplete within budget) | **31.0s · 11,448 fresh in** | **Completed in 1 `peek` turn with 100% accuracy.** |
| **OpenAI Codex (GPT-6.2 Sol)** | `task1_rename` | 53.3s · 527 out tokens | **46.9s · 427 out tokens** | **-12.0% wall time, -19.0% output tokens, 0 traps broken.** |
| **Claude Opus 5.5 (Med)** | `task1_rename` | 29.3s · 104,972 total in | **23.8s · 117,154 total in** | **-18.8% faster (1.23x), 0 traps broken, but +11.6% total input tokens** on 18 small files because `SKILL.md` loading + CLI verification exceeded Opus's parallel native read cost. Break-even shifts positive on larger repos (30+ files) or longer conversations. |
| **Anti-Case (`task3_hetero`)** | 5 distinct validator files | 45.5s · 100% Pass | **50.6s · 100% Pass** | **0 regressions.** Agent followed the boundary rule and used native per-file `Edit` tools instead of forcing batch scripts. |

---

## 4. Submit Your Own Measurements (Positive or Negative!)

Tested `agent-batch` on a newer model, Windows repo, or huge monorepo—or found a case where baseline beat `agent-batch`? Open a **[Benchmark Reproduction Report](https://github.com/nick353/agent-batch-skill/issues/new?template=benchmark_report.md)**. We publish losses as openly as wins.
