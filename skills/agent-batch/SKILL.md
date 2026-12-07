---
name: agent-batch
description: "Atomic, zero-dependency multi-file search-with-context (peek), multi-range extraction (slice), word-boundary guarded batch refactoring with auto-rollback (replace), and isolated A/B verification (bench). Use when searching across many files, reading >=3 file ranges, or performing >=3-file homogeneous renames without ad-hoc one-liner syntax errors or substring corruption."
---

# Agent Batch (`agent-batch`)

Run multi-file search+preview, multi-file line slicing, and atomic word-boundary refactoring in **one turn** with **zero ad-hoc script syntax errors** and **zero partial-write corruption** (Python 3 standard library only; macOS / Linux / Windows).

- CLI path: `scripts/agent_batch.py` inside this skill folder.

## 1. When to Use vs. When NOT to Use (Anti-Regression Rules)

| Scenario | Tool to Use | Why |
| --- | --- | --- |
| **Search + inspect surrounding code across files** | `agent_batch.py peek` | Collapses `rg` + N `Read` calls into 1 turn within a safe 8.5 KB / 140-line cap |
| **Read specific line ranges across >= 3 files** | `agent_batch.py slice` | Eliminates sequential file-by-file paging with exact line numbers |
| **Homogeneous rename / replacement across >= 3 files** | `agent_batch.py replace --word` | Prevents ad-hoc `python3 -c` quoting errors, mid-loop crashes, and substring traps |
| **1-2 file edits or heterogeneous per-file logic changes** | **Native `Edit` / `edit_file` / `apply_patch`** | **Do NOT batch** distinct logic edits; native edit tools are safer and faster |
| **Same identifier name with different semantic meanings** | **Native `Edit` / `edit_file` / `apply_patch`** | Use `peek` to locate, then edit each call site individually |

> **Never write ad-hoc multi-line `python3 -c` or heredoc replacement loops** when `agent_batch.py replace` applies: ad-hoc scripts risk shell-escaping `SyntaxError`, partial disk writes on mid-loop `AssertionError`, and accidental substring corruption.

## 2. Core Commands (1-Turn Execution)

Replace `<SCRIPT>` below with the path to `scripts/agent_batch.py` next to this `SKILL.md`.

### 1) Search + Line-Numbered Context in One Call (Read-Only)
```bash
python3 <SCRIPT> peek "targetSymbol" src/ --word --context 2
```
- Automatically caps output at 8.5 KB / 140 lines and appends a per-file match summary for any remaining files.

### 2) Multi-File Exact Line-Range Extraction (Read-Only)
```bash
python3 <SCRIPT> slice src/a.ts:15-45 src/b.ts:80-115,160-180 src/c.ts:1-30
```

### 3) Atomic Multi-File Replace + Verify + Auto-Rollback
```bash
# Optional preview: inspect exact counts and protected super-identifier traps (0 writes)
python3 <SCRIPT> replace --old "oldFuncName" --new "newFuncName" --word --dry-run src/ tests/

# Atomic replace + verification in one turn (auto-restores all files if --verify fails)
python3 <SCRIPT> replace --old "oldFuncName" --new "newFuncName" --word \
  --expect-files 18 --expect-total 69 \
  --verify "pytest -q" src/ tests/
```
- **5 Built-in Safety Guards**:
  1. `--word` matches whole identifier boundaries (`A-Za-z0-9_$`), leaving super-identifiers (`oldFuncNameLegacy`, `my_oldFuncName`) untouched.
  2. Even if `--word` is omitted, detected super-identifiers abort with `0 files written` unless `--allow-substring` is explicit.
  3. `--expect-files` / `--expect-total` mismatches abort before touching disk (`0 files written`).
  4. Preserves original line endings (`CRLF` / `LF`) and file permissions (`chmod`) via temporary file + `os.replace()`.
  5. If `--verify "<test-cmd>"` exits non-zero, **all modified files are automatically rolled back** to their original bytes (reporting exit 6 on OS I/O errors).

## 3. Isolated A/B & Anti-Regression Benchmark (`bench`)

Before rolling out prompt/tool optimizations to a new model, measure both positive tasks and heterogeneous anti-cases:

```bash
python3 <SCRIPT> bench init /tmp/agent-batch-bench
python3 <SCRIPT> bench grade /tmp/agent-batch-bench
```

- **Rollback rule**: Withdraw from any model/workflow if heterogeneous tasks (`task3_hetero`) regress or if even **1** substring trap is corrupted.
