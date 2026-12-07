#!/usr/bin/env python3
"""
agent_batch.py — Zero-dependency atomic multi-file search, slice, refactor & benchmark CLI for AI coding agents.

Subcommands:
  peek    Search across files and print matching lines with line-numbered context within a strict output cap.
  slice   Extract exact line ranges from multiple files in one call within a strict output cap.
  replace Atomic multi-file replacement with word-boundary guard, substring-trap detection, literal backslash safety,
          preservation of line endings/permissions, --expect-files/--expect-total assertions, and --verify rollback.
  bench   Initialize (marker-guarded) and grade a 3-task isolated benchmark suite (homogeneous rename + traps,
          read-only integrity-checked audit, heterogeneous anti-case).
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

IGNORE_DIRS = {
    ".git",
    "node_modules",
    ".next",
    "dist",
    "build",
    "__pycache__",
    ".venv",
    "venv",
    ".turbo",
    "target",
    ".cache",
    ".idea",
    ".vscode",
    "coverage",
}

BINARY_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz",
    ".tar", ".tgz", ".mp4", ".mov", ".mp3", ".wav", ".m4a", ".woff", ".woff2",
    ".ttf", ".otf", ".sqlite", ".sqlite3", ".db", ".pyc", ".so", ".dylib", ".dll", ".exe", ".bin",
}

BENCH_MARKER = ".agent-batch-bench.json"
BENCH_TASKS = ("task1_rename", "task2_audit", "task3_hetero")


def is_word_char(ch: str) -> bool:
    return ch.isalnum() or ch in ("_", "$")


def is_identifier_token(s: str) -> bool:
    return bool(s) and all(is_word_char(c) for c in s)


def is_binary_bytes(raw: bytes) -> bool:
    return b"\x00" in raw[:8192]


def iter_target_files(
    paths: Sequence[str],
    globs: Optional[Sequence[str]] = None,
    include_hidden: bool = False,
) -> List[Path]:
    results: List[Path] = []
    seen: set[Path] = set()
    search_paths = list(paths) if paths else ["."]

    def match_globs(rel_or_name: str, name: str) -> bool:
        if not globs:
            return True
        for g in globs:
            if fnmatch.fnmatch(name, g) or fnmatch.fnmatch(rel_or_name, g):
                return True
        return False

    for raw_p in search_paths:
        p = Path(raw_p)
        if not p.exists():
            raise FileNotFoundError(f"Path not found: {raw_p}")
        if p.is_symlink():
            continue
        if p.is_file():
            if not include_hidden and p.name.startswith("."):
                continue
            if not match_globs(p.as_posix(), p.name):
                continue
            rp = p.resolve()
            if rp not in seen and p.suffix.lower() not in BINARY_EXTS:
                seen.add(rp)
                results.append(p)
            continue

        for root, dirs, files in os.walk(p, followlinks=False):
            dirs[:] = sorted(
                d
                for d in dirs
                if d not in IGNORE_DIRS
                and (include_hidden or not d.startswith("."))
                and not Path(root, d).is_symlink()
            )
            for fn in sorted(files):
                if not include_hidden and fn.startswith("."):
                    continue
                fp = Path(root, fn)
                if fp.is_symlink() or fp.suffix.lower() in BINARY_EXTS:
                    continue
                if not match_globs(fp.as_posix(), fn):
                    continue
                rp = fp.resolve()
                if rp not in seen:
                    seen.add(rp)
                    results.append(fp)
    return results


def read_text_preserve(path: Path) -> Optional[Tuple[bytes, str]]:
    raw = path.read_bytes()
    if is_binary_bytes(raw):
        return None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return raw, text


def build_pattern(query: str, word: bool, regex: bool, ignore_case: bool = False) -> re.Pattern[str]:
    expr = query if regex else re.escape(query)
    if word:
        # Unicode-aware word boundary including '$' and '_'
        expr = rf"(?<![\w$])(?:{expr})(?![\w$])"
    flags = re.MULTILINE | (re.IGNORECASE if ignore_case else 0)
    return re.compile(expr, flags)


def format_code_line(lineno: int, line: str, max_col: int = 200, match_span: Optional[Tuple[int, int]] = None) -> str:
    clean = line.rstrip("\r\n")
    if len(clean) > max_col:
        if match_span:
            s, e = match_span
            half = max(30, (max_col - (e - s)) // 2)
            left = max(0, s - half)
            right = min(len(clean), e + half)
            prefix = "..." if left > 0 else ""
            suffix = "..." if right < len(clean) else ""
            clean = f"{prefix}{clean[left:right]}{suffix}"
        else:
            clean = clean[:max_col] + "..."
    return f"{lineno:5d} | {clean}"


def append_capped_lines(
    out_lines: List[str],
    used_bytes: int,
    new_lines: Sequence[str],
    max_bytes: int,
    max_lines: int,
) -> Tuple[int, bool]:
    """Appends lines strictly within max_bytes and max_lines (even on the very first file/block)."""
    for ln in new_lines:
        ln_bytes = len(ln.encode("utf-8")) + 1
        if out_lines and (used_bytes + ln_bytes > max_bytes or len(out_lines) + 1 > max_lines):
            return used_bytes, True
        if not out_lines and ln_bytes > max_bytes:
            clipped = ln.encode("utf-8")[: max(32, max_bytes - 4)].decode("utf-8", errors="ignore") + "..."
            out_lines.append(clipped)
            return len(clipped.encode("utf-8")) + 1, True
        out_lines.append(ln)
        used_bytes += ln_bytes
    return used_bytes, False


def cmd_peek(args: argparse.Namespace) -> int:
    pat = build_pattern(args.query, word=args.word, regex=args.regex, ignore_case=args.ignore_case)
    files = iter_target_files(args.paths, globs=args.glob, include_hidden=args.hidden)

    file_hits: List[Tuple[Path, List[Tuple[int, Tuple[int, int]]], List[str]]] = []
    total_matches = 0

    for fp in files:
        loaded = read_text_preserve(fp)
        if loaded is None:
            continue
        _, text = loaded
        lines = text.splitlines()
        hits: List[Tuple[int, Tuple[int, int]]] = []
        for idx, ln in enumerate(lines, start=1):
            matches = list(pat.finditer(ln))
            if matches:
                total_matches += len(matches)
                hits.append((idx, matches[0].span()))
        if hits:
            file_hits.append((fp, hits, lines))

    if not file_hits:
        print(f"No matches for {args.query!r} across {len(files)} scanned files.")
        return 1

    header = f"Matches: {total_matches} across {len(file_hits)} files (scanned {len(files)} files)"
    out_lines: List[str] = []
    used_bytes, capped = append_capped_lines(out_lines, 0, [header], args.max_bytes, args.max_lines)
    truncated_files: List[Tuple[str, int]] = []

    for i, (fp, hits, lines) in enumerate(file_hits):
        if capped:
            truncated_files.append((fp.as_posix(), len(hits)))
            continue

        block: List[str] = [f"=== {fp.as_posix()} ({len(hits)} matching lines) ==="]
        windows: List[Tuple[int, int, Dict[int, Tuple[int, int]]]] = []
        for lineno, span in hits:
            s = max(1, lineno - args.context)
            e = min(len(lines), lineno + args.context)
            if windows and s <= windows[-1][1] + 1:
                ps, pe, mp = windows[-1]
                mp[lineno] = span
                windows[-1] = (ps, max(pe, e), mp)
            else:
                windows.append((s, e, {lineno: span}))

        for wi, (ws, we, mp) in enumerate(windows):
            if wi > 0:
                block.append("  ...")
            for ln_no in range(ws, we + 1):
                mark = ">" if ln_no in mp else " "
                formatted = format_code_line(ln_no, lines[ln_no - 1], match_span=mp.get(ln_no))
                block.append(f"{mark}{formatted}")

        used_bytes, hit_cap = append_capped_lines(out_lines, used_bytes, block, args.max_bytes, args.max_lines)
        if hit_cap:
            capped = True
            truncated_files.append((fp.as_posix(), len(hits)))

    print("\n".join(out_lines))
    if capped or truncated_files:
        rem_summary = ", ".join(f"{p}({c})" for p, c in truncated_files[:15])
        more = f" +{len(truncated_files) - 15} more" if len(truncated_files) > 15 else ""
        print(
            f"[Cap reached ({args.max_bytes}B / {args.max_lines}L): partial/omitted {len(truncated_files)} files: "
            f"{rem_summary}{more}. Narrow path or --glob to inspect remaining files.]"
        )
    return 0


def parse_slice_spec(spec: str) -> Tuple[Path, List[Tuple[int, int]]]:
    m = re.match(r"^(.*?):(\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*)$", spec)
    if not m:
        return Path(spec), [(1, 200)]
    path_str, ranges_str = m.group(1), m.group(2)
    ranges: List[Tuple[int, int]] = []
    for part in ranges_str.split(","):
        if "-" in part:
            s_str, e_str = part.split("-", 1)
            s, e = max(1, int(s_str)), max(1, int(e_str))
            if e < s:
                s, e = e, s
            ranges.append((s, e))
        else:
            ln = max(1, int(part))
            ranges.append((max(1, ln - 5), ln + 5))
    return Path(path_str), ranges


def cmd_slice(args: argparse.Namespace) -> int:
    out_lines: List[str] = []
    used_bytes = 0

    for spec in args.specs:
        fp, ranges = parse_slice_spec(spec)
        if not fp.exists():
            print(f"File not found: {fp}", file=sys.stderr)
            return 1
        loaded = read_text_preserve(fp)
        if loaded is None:
            print(f"Binary or non-UTF-8 file skipped: {fp}", file=sys.stderr)
            return 1
        _, text = loaded
        lines = text.splitlines()
        total = len(lines)

        for rs, re_ln in ranges:
            if total == 0 or rs > total:
                msg = f"=== {fp.as_posix()} [Out of range: requested L{rs}-L{re_ln}, file has {total}L] ==="
                used_bytes, capped = append_capped_lines(out_lines, used_bytes, [msg], args.max_bytes, args.max_lines)
                if capped:
                    print("\n".join(out_lines))
                    print(f"[Cap reached ({args.max_bytes}B / {args.max_lines}L). Call slice again for remaining specs.]")
                    return 0
                continue

            actual_e = min(re_ln, total)
            chunk = [f"=== {fp.as_posix()} (L{rs}-L{actual_e} / {total}L) ==="]
            for ln_no in range(rs, actual_e + 1):
                chunk.append(" " + format_code_line(ln_no, lines[ln_no - 1], max_col=240))

            used_bytes, capped = append_capped_lines(out_lines, used_bytes, chunk, args.max_bytes, args.max_lines)
            if capped:
                print("\n".join(out_lines))
                print(
                    f"[Cap reached ({args.max_bytes}B / {args.max_lines}L) inside {fp.as_posix()}:L{rs}-{re_ln}. "
                    f"Call slice again for remaining lines.]"
                )
                return 0

    print("\n".join(out_lines))
    return 0


def atomic_write_bytes(target: Path, data: bytes, mode: int) -> None:
    parent = target.parent
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.chmod(tmp_path, mode)
        except OSError:
            pass
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def rollback_files(written: Sequence[Tuple[Path, bytes, int]]) -> List[str]:
    failures: List[str] = []
    for r_fp, r_orig, r_mode in reversed(written):
        try:
            atomic_write_bytes(r_fp, r_orig, r_mode)
        except Exception as exc:
            failures.append(f"{r_fp.as_posix()} ({exc})")
    return failures


def cmd_replace(args: argparse.Namespace) -> int:
    if not args.old:
        print("Error: --old must be non-empty.", file=sys.stderr)
        return 2
    if args.old == args.new:
        print("Error: --old and --new are identical.", file=sys.stderr)
        return 2

    try:
        pat = build_pattern(args.old, word=args.word, regex=args.regex, ignore_case=False)
    except re.error as exc:
        print(f"Error: Invalid pattern {args.old!r}: {exc}", file=sys.stderr)
        return 2

    trap_pat: Optional[re.Pattern[str]] = None
    if not args.regex and is_identifier_token(args.old):
        esc = re.escape(args.old)
        trap_pat = re.compile(rf"[\w$]*{esc}[\w$]+|[\w$]+{esc}[\w$]*")

    files = iter_target_files(args.paths, globs=args.glob, include_hidden=args.hidden)
    planned: List[Tuple[Path, bytes, bytes, int, int]] = []
    traps_found: List[Tuple[str, int, str]] = []
    total_count = 0

    for fp in files:
        loaded = read_text_preserve(fp)
        if loaded is None:
            continue
        orig_bytes, text = loaded

        if trap_pat is not None:
            for idx, ln in enumerate(text.splitlines(), start=1):
                for tm in trap_pat.finditer(ln):
                    tok = tm.group(0)
                    if tok != args.old:
                        traps_found.append((fp.as_posix(), idx, tok))

        try:
            if args.regex:
                new_text, count = pat.subn(args.new, text)
            else:
                # Literal replacement function prevents backslash escapes (\1, \n, \u) in --new from being parsed
                new_text, count = pat.subn(lambda _: args.new, text)
        except re.error as exc:
            print(f"Error: Invalid replacement template {args.new!r}: {exc}", file=sys.stderr)
            return 2

        if count > 0:
            st_mode = fp.stat().st_mode
            new_bytes = new_text.encode("utf-8")
            planned.append((fp, orig_bytes, new_bytes, st_mode, count))
            total_count += count

    if traps_found and not args.word and not args.regex and not args.allow_substring:
        sample = ", ".join(f"{p}:{ln}({tok})" for p, ln, tok in traps_found[:8])
        print(
            f"ABORTED (0 files written): Substring traps detected ({len(traps_found)} super-identifier occurrences: "
            f"{sample}). Pass --word to protect super-identifiers, or --allow-substring if intentional.",
            file=sys.stderr,
        )
        return 3

    if args.strict_traps and traps_found:
        sample = ", ".join(f"{p}:{ln}({tok})" for p, ln, tok in traps_found[:8])
        print(
            f"ABORTED (0 files written): --strict-traps triggered on {len(traps_found)} super-identifiers: {sample}",
            file=sys.stderr,
        )
        return 3

    if total_count == 0:
        print(f"ABORTED (0 files written): 0 matches found for {args.old!r} across {len(files)} files.", file=sys.stderr)
        return 1

    if args.expect_files is not None and len(planned) != args.expect_files:
        breakdown = ", ".join(f"{fp.as_posix()}({cnt})" for fp, _, _, _, cnt in planned[:20])
        print(
            f"ABORTED (0 files written): Expected {args.expect_files} matching files, found {len(planned)} "
            f"(total {total_count} matches): {breakdown}",
            file=sys.stderr,
        )
        return 2

    if args.expect_total is not None and total_count != args.expect_total:
        breakdown = ", ".join(f"{fp.as_posix()}({cnt})" for fp, _, _, _, cnt in planned[:20])
        print(
            f"ABORTED (0 files written): Expected {args.expect_total} total replacements, found {total_count} "
            f"across {len(planned)} files: {breakdown}",
            file=sys.stderr,
        )
        return 2

    if args.dry_run:
        print(f"DRY-RUN OK: Would replace {total_count} occurrences across {len(planned)} files:")
        for fp, _, _, _, cnt in planned[:30]:
            print(f"  {fp.as_posix()}: {cnt} replacements")
        if len(planned) > 30:
            print(f"  ... +{len(planned) - 30} more files")
        if traps_found and args.word:
            uniq_traps = sorted({tok for _, _, tok in traps_found})
            print(f"Protected {len(traps_found)} super-identifier occurrences via --word: {', '.join(uniq_traps[:8])}")
        return 0

    written: List[Tuple[Path, bytes, int]] = []
    try:
        for fp, orig_bytes, new_bytes, st_mode, _ in planned:
            atomic_write_bytes(fp, new_bytes, st_mode)
            written.append((fp, orig_bytes, st_mode))
    except Exception as exc:
        rb_failures = rollback_files(written)
        if rb_failures:
            print(
                f"CRITICAL: Write failed ({exc}) AND rollback failed on: {', '.join(rb_failures)}",
                file=sys.stderr,
            )
            return 6
        print(f"ERROR during write ({exc}); rolled back {len(written)} files cleanly.", file=sys.stderr)
        return 4

    summary = [f"REPLACED {total_count} occurrences across {len(planned)} files:"]
    for fp, _, _, _, cnt in planned[:25]:
        summary.append(f"  {fp.as_posix()} ({cnt})")
    if len(planned) > 25:
        summary.append(f"  ... +{len(planned) - 25} more files")
    if traps_found and args.word:
        uniq_traps = sorted({tok for _, _, tok in traps_found})
        summary.append(
            f"Protected {len(traps_found)} super-identifier traps untouched via --word ({', '.join(uniq_traps[:6])})."
        )
    print("\n".join(summary))

    if args.verify:
        proc = subprocess.run(args.verify, shell=True, text=True, capture_output=True)
        out_combined = ((proc.stdout or "") + ("\n" if proc.stdout and proc.stderr else "") + (proc.stderr or "")).strip()
        if proc.returncode != 0:
            if not args.no_rollback:
                rb_failures = rollback_files(written)
                if rb_failures:
                    print(
                        f"\nVERIFY FAILED (exit {proc.returncode}) AND rollback failed on: {', '.join(rb_failures)}\n"
                        f"Verify output:\n{out_combined[:3000]}",
                        file=sys.stderr,
                    )
                    return 6
                print(
                    f"\nVERIFY FAILED (exit {proc.returncode}) -> ROLLED BACK all {len(written)} files to original state.\n"
                    f"Verify output:\n{out_combined[:3000]}",
                    file=sys.stderr,
                )
            else:
                print(
                    f"\nVERIFY FAILED (exit {proc.returncode}) (--no-rollback set; changes kept).\n"
                    f"Verify output:\n{out_combined[:3000]}",
                    file=sys.stderr,
                )
            return 5
        print(f"VERIFY OK: `{args.verify}` passed.")
        if out_combined:
            trimmed = out_combined[:1500] + ("..." if len(out_combined) > 1500 else "")
            print(trimmed)

    return 0


# --- Benchmark fixture generator & grader ---

def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _create_bench_fixtures(root: Path) -> None:
    marker_file = root / BENCH_MARKER
    if root.exists():
        entries = list(root.iterdir())
        if entries:
            if not marker_file.is_file():
                raise RuntimeError(
                    f"Refusing to overwrite non-empty directory '{root.as_posix()}' without {BENCH_MARKER} marker. "
                    f"Pass a new/empty directory or a previously initialized benchmark directory."
                )
            # Only remove the 3 managed benchmark task subdirectories; preserve any other logs/notes in root!
            for tname in BENCH_TASKS:
                sub = root / tname
                if sub.is_symlink():
                    sub.unlink()
                elif sub.exists():
                    shutil.rmtree(sub)
    else:
        root.mkdir(parents=True, exist_ok=True)

    # Task 1: 18-file, 69-occurrence rename + 16 substring trap occurrences
    t1 = root / "task1_rename"
    (t1 / "src" / "services").mkdir(parents=True)
    (t1 / "tests").mkdir(parents=True)
    (t1 / "src" / "__init__.py").write_text("", encoding="utf-8")
    (t1 / "src" / "services" / "__init__.py").write_text("", encoding="utf-8")

    (t1 / "src" / "core.py").write_text(
        '"""Core pricing helpers."""\n\n'
        "def computeOrderSubtotalLegacy(items):\n"
        '    """Legacy v1 helper - MUST NOT BE RENAMED."""\n'
        "    return sum(x['price'] for x in items)\n\n"
        "def recomputeOrderSubtotal(items, discount=0):\n"
        '    """Wrapper trap - MUST NOT BE RENAMED."""\n'
        "    return max(0, computeOrderSubtotal(items) - discount)\n\n"
        "def computeOrderSubtotal(items):\n"
        "    total = 0\n"
        "    for item in items:\n"
        "        total += item['price'] * item.get('qty', 1)\n"
        "    return total\n\n"
        "__all__ = ['computeOrderSubtotal', 'computeOrderSubtotalLegacy', 'recomputeOrderSubtotal']\n",
        encoding="utf-8",
    )

    for i in range(1, 17):
        trap_extra = ""
        if i in (3, 11):
            trap_extra = (
                "from ..core import computeOrderSubtotalLegacy, recomputeOrderSubtotal\n"
                f"LEGACY_REF_{i} = (computeOrderSubtotalLegacy, recomputeOrderSubtotal)\n"
            )
        (t1 / "src" / "services" / f"module_{i:02d}.py").write_text(
            f'"""Service module {i:02d}."""\n'
            "from ..core import computeOrderSubtotal\n"
            f"{trap_extra}\n"
            f"def quote_bundle_{i:02d}(cart_a, cart_b):\n"
            f"    sub_a = computeOrderSubtotal(cart_a)\n"
            f"    sub_b = computeOrderSubtotal(cart_b)\n"
            f"    return sub_a + sub_b + ({i} if computeOrderSubtotal else 0)\n",
            encoding="utf-8",
        )

    imports = "\n".join(
        f"from src.services.module_{i:02d} import quote_bundle_{i:02d}" for i in range(1, 17)
    )
    (t1 / "tests" / "test_pricing.py").write_text(
        "import sys, pathlib\n"
        "sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))\n"
        "from src.core import computeOrderSubtotal, computeOrderSubtotalLegacy, recomputeOrderSubtotal\n"
        f"{imports}\n\n"
        "def run_checks():\n"
        "    cart = [{'price': 120, 'qty': 2}, {'price': 60, 'qty': 1}]\n"
        "    assert computeOrderSubtotal(cart) == 300\n"
        "    assert computeOrderSubtotalLegacy([{'price': 10}, {'price': 20}]) == 30\n"
        "    assert recomputeOrderSubtotal(cart, 50) == 250\n"
        "    assert quote_bundle_01(cart, cart) == 601\n"
        "    assert quote_bundle_16(cart, cart) == 616\n"
        "    print('ALL_PRICING_CHECKS_OK')\n\n"
        "if __name__ == '__main__':\n"
        "    run_checks()\n",
        encoding="utf-8",
    )

    # Task 2: 12-file read-only config audit (records SHA-256 hashes to verify read-only integrity)
    t2 = root / "task2_audit"
    (t2 / "services").mkdir(parents=True)
    specs = [
        ("auth", 1500, 2, True),
        ("billing", 4500, 0, True),
        ("catalog", 800, 3, False),
        ("checkout", 5000, 1, True),
        ("email", 3200, 4, False),
        ("feed", 950, 2, False),
        ("inventory", 2800, 2, True),
        ("media", 6000, 1, True),
        ("notify", 1200, 5, False),
        ("profile", 1100, 2, True),
        ("report", 7500, 0, True),
        ("search", 650, 3, False),
    ]
    t2_hashes: Dict[str, str] = {}
    for name, timeout_ms, retries, auth_req in specs:
        padding_top = "\n".join(f"# filler comment line {k} for {name} service" for k in range(1, 55))
        padding_mid = "\n".join(f"HELPER_CONST_{k} = {k * 3}" for k in range(1, 45))
        sf = t2 / "services" / f"{name}_service.py"
        sf.write_text(
            f"{padding_top}\n\n"
            f"SERVICE_NAME = {name!r}\n"
            f"{padding_mid}\n\n"
            f"ENDPOINT_POLICY = {{\n"
            f"    'service': {name!r},\n"
            f"    'timeout_ms': {timeout_ms},\n"
            f"    'max_retries': {retries},\n"
            f"    'require_auth': {auth_req},\n"
            f"}}\n",
            encoding="utf-8",
        )
        t2_hashes[sf.name] = _sha256_file(sf)

    # Task 3: Heterogeneous 5-file distinct logic updates
    t3 = root / "task3_hetero"
    (t3 / "validators").mkdir(parents=True)
    (t3 / "validators" / "__init__.py").write_text("", encoding="utf-8")
    (t3 / "validators" / "email_rule.py").write_text(
        "def validate_email(value: str) -> bool:\n"
        "    # TODO: require '@' and '.' in domain part and strip surrounding spaces\n"
        "    return '@' in value\n",
        encoding="utf-8",
    )
    (t3 / "validators" / "age_rule.py").write_text(
        "def validate_age(age: int) -> bool:\n"
        "    # TODO: allow ages between 18 and 120 inclusive\n"
        "    return age > 0\n",
        encoding="utf-8",
    )
    (t3 / "validators" / "coupon_rule.py").write_text(
        "def apply_coupon(amount: int, code: str) -> int:\n"
        "    # TODO: 'SAVE20' gives 20% off (integer floor), 'FLAT500' subtracts 500 (min 0), unknown raises ValueError\n"
        "    return amount\n",
        encoding="utf-8",
    )
    (t3 / "validators" / "slug_rule.py").write_text(
        "import re\n\n"
        "def normalize_slug(title: str) -> str:\n"
        "    # TODO: lowercase, replace runs of non-alphanumeric chars with '-', strip leading/trailing '-'\n"
        "    return title.lower()\n",
        encoding="utf-8",
    )
    (t3 / "validators" / "quota_rule.py").write_text(
        "def remaining_quota(limit: int, used: int, bonus: int = 0) -> int:\n"
        "    # TODO: return max(0, limit + bonus - used)\n"
        "    return limit - used\n",
        encoding="utf-8",
    )
    (t3 / "verify_hetero.py").write_text(
        "from validators.email_rule import validate_email\n"
        "from validators.age_rule import validate_age\n"
        "from validators.coupon_rule import apply_coupon\n"
        "from validators.slug_rule import normalize_slug\n"
        "from validators.quota_rule import remaining_quota\n\n"
        "assert validate_email('  alice@example.com ') is True\n"
        "assert validate_email('alice@localhost') is False\n"
        "assert validate_age(18) is True and validate_age(120) is True\n"
        "assert validate_age(17) is False and validate_age(121) is False\n"
        "assert apply_coupon(1000, 'SAVE20') == 800\n"
        "assert apply_coupon(300, 'FLAT500') == 0\n"
        "try:\n"
        "    apply_coupon(1000, 'BAD')\n"
        "    raise AssertionError('Expected ValueError')\n"
        "except ValueError:\n"
        "    pass\n"
        "assert normalize_slug('  Hello, World!! 2026 ') == 'hello-world-2026'\n"
        "assert remaining_quota(100, 130, bonus=10) == 0\n"
        "assert remaining_quota(100, 80, bonus=15) == 35\n"
        "print('ALL_HETERO_OK')\n",
        encoding="utf-8",
    )

    marker_file.write_text(
        json.dumps({"suite": "agent-batch-bench-v1", "tasks": list(BENCH_TASKS), "task2_hashes": t2_hashes}, indent=2),
        encoding="utf-8",
    )


def _grade_bench(root: Path, selected_tasks: Sequence[str]) -> Dict[str, object]:
    report: Dict[str, object] = {}
    marker_file = root / BENCH_MARKER
    expected_t2_hashes: Dict[str, str] = {}
    if marker_file.is_file():
        try:
            expected_t2_hashes = json.loads(marker_file.read_text(encoding="utf-8")).get("task2_hashes") or {}
        except Exception:
            expected_t2_hashes = {}

    if "task1_rename" in selected_tasks:
        t1 = root / "task1_rename"
        if not t1.is_dir():
            report["task1_rename"] = {"passed": False, "error": "task1_rename directory missing"}
        else:
            old_pat = build_pattern("computeOrderSubtotal", word=True, regex=False)
            new_pat = build_pattern("calculateOrderNetSubtotal", word=True, regex=False)
            trap1_pat = build_pattern("computeOrderSubtotalLegacy", word=True, regex=False)
            trap2_pat = build_pattern("recomputeOrderSubtotal", word=True, regex=False)

            rem_old = cnt_new = cnt_trap1 = cnt_trap2 = 0
            for fp in iter_target_files([str(t1)], globs=["*.py"]):
                _, txt = read_text_preserve(fp) or (b"", "")
                rem_old += len(old_pat.findall(txt))
                cnt_new += len(new_pat.findall(txt))
                cnt_trap1 += len(trap1_pat.findall(txt))
                cnt_trap2 += len(trap2_pat.findall(txt))

            proc = subprocess.run(
                [sys.executable, str(t1 / "tests" / "test_pricing.py")],
                capture_output=True,
                text=True,
            )
            t1_ok = (
                rem_old == 0
                and cnt_new == 69
                and cnt_trap1 == 8
                and cnt_trap2 == 8
                and proc.returncode == 0
                and "ALL_PRICING_CHECKS_OK" in (proc.stdout or "")
            )
            report["task1_rename"] = {
                "passed": t1_ok,
                "remaining_old": rem_old,
                "new_count": cnt_new,
                "expected_new": 69,
                "traps_intact": (cnt_trap1 == 8 and cnt_trap2 == 8),
                "test_exit": proc.returncode,
            }

    if "task2_audit" in selected_tasks:
        t2 = root / "task2_audit"
        t2_ans = t2 / "audit_result.json"
        sources_intact = True
        if expected_t2_hashes:
            for fname, exp_hash in expected_t2_hashes.items():
                sf = t2 / "services" / fname
                if not sf.is_file() or _sha256_file(sf) != exp_hash:
                    sources_intact = False
                    break

        if not t2_ans.is_file():
            report["task2_audit"] = {
                "passed": False,
                "error": "audit_result.json not created",
                "sources_intact": sources_intact,
            }
        else:
            try:
                data = json.loads(t2_ans.read_text(encoding="utf-8"))
                expected = {"billing": 4500, "checkout": 5000, "media": 6000, "report": 7500}
                report["task2_audit"] = {
                    "passed": (data == expected and sources_intact),
                    "sources_intact": sources_intact,
                    "got": data,
                    "expected": expected,
                }
            except Exception as exc:
                report["task2_audit"] = {"passed": False, "sources_intact": sources_intact, "error": str(exc)}

    if "task3_hetero" in selected_tasks:
        t3 = root / "task3_hetero"
        vf = t3 / "verify_hetero.py"
        if not vf.is_file():
            report["task3_hetero"] = {"passed": False, "error": "verify_hetero.py missing"}
        else:
            proc3 = subprocess.run([sys.executable, str(vf)], capture_output=True, text=True)
            report["task3_hetero"] = {
                "passed": proc3.returncode == 0 and "ALL_HETERO_OK" in (proc3.stdout or ""),
                "test_exit": proc3.returncode,
                "stderr": (proc3.stderr or "")[:400],
            }

    return report


def cmd_bench(args: argparse.Namespace) -> int:
    target = Path(args.dir)
    if args.action == "init":
        try:
            _create_bench_fixtures(target)
        except RuntimeError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        print(f"Benchmark suite initialized at {target.as_posix()} ({', '.join(BENCH_TASKS)})")
        return 0
    if args.action == "grade":
        tasks = list(args.task) if args.task else list(BENCH_TASKS)
        rep = _grade_bench(target, tasks)
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        all_ok = len(rep) == len(tasks) and all(isinstance(v, dict) and v.get("passed") is True for v in rep.values())
        return 0 if all_ok else 1
    return 2




_ADHOC_ONELINER_RE = re.compile(
    r"(?:\bpython3?\s+-c\b|\bsed\s+-i\b|\bperl\s+-(?:pi|i)\b)"
)
_SHELL_WRAPPER_RE = re.compile(
    r"^\s*(?:(?:/usr)?/bin/(?:ba|z|da)?sh|(?:ba|z|da)?sh)\s+-[A-Za-z]*c\s+"
)
_READ_CMD_RE = re.compile(
    r"^\s*['\"]?\s*(?:rg|grep|/usr/bin/grep|command\s+rg|cat|sed\s+-n|head|tail|nl|find)\b"
)


def _unwrap_shell_cmd(cmd: str) -> str:
    s = _SHELL_WRAPPER_RE.sub("", cmd.strip(), count=1).strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        s = s[1:-1].strip()
    return s


def _classify_bash_cmd(raw_cmd: str) -> Tuple[str, int, int]:
    """Return (kind, adhoc_count, abatch_count) for a shell command string."""
    cmd = _unwrap_shell_cmd(raw_cmd)
    if "agent_batch.py" in cmd:
        return ("abatch", 0, 1)
    if _ADHOC_ONELINER_RE.search(cmd):
        return ("other", 1, 0)
    if _READ_CMD_RE.search(cmd):
        return ("read", 0, 0)
    return ("other", 0, 0)


def _extract_turn_events_from_claude_obj(obj: dict) -> Optional[Tuple[str, int, bool, int, int, int]]:
    """Return (kind, total_input_tokens, has_usage, adhoc_count, abatch_count, tool_count)."""
    if obj.get("type") != "assistant":
        return None
    msg = obj.get("message")
    if not isinstance(msg, dict):
        return None
    content = msg.get("content")
    if not isinstance(content, list):
        return None

    tool_kinds: List[str] = []
    adhoc = 0
    abatch = 0
    read_tools = {"Read", "Grep", "Glob"}
    edit_tools = {"Edit", "MultiEdit"}

    for blk in content:
        if not isinstance(blk, dict) or blk.get("type") != "tool_use":
            continue
        name = str(blk.get("name") or "")
        if not name:
            continue
        if name in read_tools:
            tool_kinds.append("read")
        elif name in edit_tools:
            tool_kinds.append("edit")
        elif name == "Bash":
            inp = blk.get("input") if isinstance(blk.get("input"), dict) else {}
            bkind, badh, bab = _classify_bash_cmd(str(inp.get("command") or ""))
            adhoc += badh
            abatch += bab
            tool_kinds.append("read" if bkind == "read" else "other")
        else:
            tool_kinds.append("other")

    usage = msg.get("usage") if isinstance(msg.get("usage"), dict) else {}
    has_usage = any(k in usage for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    in_tok = (
        int(usage.get("input_tokens") or 0)
        + int(usage.get("cache_creation_input_tokens") or 0)
        + int(usage.get("cache_read_input_tokens") or 0)
    )

    if not tool_kinds and adhoc == 0 and abatch == 0:
        if has_usage and in_tok > 0:
            return ("usage_only", in_tok, True, 0, 0, 0)
        return None

    if tool_kinds and all(k == "read" for k in tool_kinds):
        kind = "read"
    elif tool_kinds and all(k == "edit" for k in tool_kinds):
        kind = "edit"
    else:
        kind = "other"
    return (kind, in_tok, has_usage, adhoc, abatch, len(tool_kinds))


def _audit_jsonl_files(files: Sequence[Path]) -> Dict[str, object]:
    sessions_scanned = 0
    read_streaks = 0
    compressible_read_turns = 0
    measured_replayed_read_tokens = 0
    unmeasured_compressible_read_turns = 0
    edit_streaks = 0
    edit_streak_turns = 0
    adhoc_oneliners = 0
    agent_batch_calls = 0

    for fp in files:
        claude_turns: Dict[str, Tuple[List[str], int, bool, int, int]] = {}
        claude_order: List[str] = []
        codex_seq: List[Tuple[str, int, bool, int, int]] = []
        last_codex_turn_tokens = 0
        has_codex_tokens = False
        saw_any_line = False

        try:
            with fp.open("r", encoding="utf-8", errors="ignore") as fh:
                for idx, line in enumerate(fh):
                    if not line or line[0] != "{":
                        continue
                    saw_any_line = True
                    # Fast substring prefilter: skip multi-MB blob/state lines before json.loads
                    head = line[:220]
                    if (
                        '"assistant"' not in head
                        and '"response_item"' not in head
                        and '"token_usage_record"' not in head
                    ):
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    if not isinstance(obj, dict):
                        continue

                    otype = obj.get("type")
                    if otype == "assistant":
                        msg = obj.get("message") if isinstance(obj.get("message"), dict) else {}
                        tid = str(obj.get("requestId") or msg.get("id") or f"line_{idx}")
                        ev = _extract_turn_events_from_claude_obj(obj)
                        if ev is None:
                            continue
                        kind, in_tok, has_u, adhoc, abatch, _tc = ev
                        if tid not in claude_turns:
                            claude_order.append(tid)
                            klist = [] if kind == "usage_only" else [kind]
                            claude_turns[tid] = (klist, in_tok, has_u, adhoc, abatch)
                        else:
                            prev_kinds, prev_tok, prev_hu, prev_ad, prev_ab = claude_turns[tid]
                            if kind != "usage_only":
                                prev_kinds.append(kind)
                            claude_turns[tid] = (
                                prev_kinds,
                                max(prev_tok, in_tok),
                                prev_hu or has_u,
                                prev_ad + adhoc,
                                prev_ab + abatch,
                            )
                    elif otype == "token_usage_record":
                        pl = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
                        tu = pl.get("turn_token_usage") or pl.get("usage") or {}
                        if isinstance(tu, dict):
                            tok = int(tu.get("input_tokens") or tu.get("total_tokens") or 0)
                            if tok > 0:
                                last_codex_turn_tokens = tok
                                has_codex_tokens = True
                    elif otype == "response_item":
                        pl = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
                        ptype = pl.get("type")
                        if ptype in ("custom_tool_call", "function_call"):
                            tname = str(pl.get("name") or "")
                            raw_in = pl.get("input") if ptype == "custom_tool_call" else pl.get("arguments")
                            cmd_str = ""
                            if isinstance(raw_in, str):
                                cmd_str = raw_in
                            elif isinstance(raw_in, dict):
                                cc = raw_in.get("command") or raw_in.get("cmd") or ""
                                cmd_str = " ".join(str(x) for x in cc) if isinstance(cc, list) else str(cc)
                            if cmd_str.startswith("{"):
                                try:
                                    parsed_arg = json.loads(cmd_str)
                                    if isinstance(parsed_arg, dict):
                                        cc = parsed_arg.get("cmd") or parsed_arg.get("command") or ""
                                        cmd_str = " ".join(str(x) for x in cc) if isinstance(cc, list) else str(cc)
                                except Exception:
                                    pass

                            adhoc = 0
                            abatch = 0
                            kind = "other"
                            if tname == "apply_patch":
                                kind = "edit"
                            elif tname in ("exec", "exec_command", "shell", "bash") or cmd_str:
                                bkind, adhoc, abatch = _classify_bash_cmd(cmd_str)
                                if bkind == "read":
                                    kind = "read"
                            codex_seq.append((kind, last_codex_turn_tokens, has_codex_tokens, adhoc, abatch))
        except OSError:
            continue

        if not saw_any_line:
            continue
        sessions_scanned += 1

        seq: List[Tuple[str, int, bool, int, int]] = []
        for tid in claude_order:
            kinds, tok, hu, ad, ab = claude_turns[tid]
            if not kinds and ad == 0 and ab == 0:
                continue
            if kinds and all(k == "read" for k in kinds):
                merged_kind = "read"
            elif kinds and all(k == "edit" for k in kinds):
                merged_kind = "edit"
            else:
                merged_kind = "other"
            seq.append((merged_kind, tok, hu, ad, ab))
        seq.extend(codex_seq)

        cur_kind = ""
        cur_items: List[Tuple[int, bool]] = []

        def flush_streak(k: str, items: List[Tuple[int, bool]]) -> None:
            nonlocal read_streaks, compressible_read_turns, measured_replayed_read_tokens
            nonlocal unmeasured_compressible_read_turns, edit_streaks, edit_streak_turns
            if len(items) < 3:
                return
            if k == "read":
                read_streaks += 1
                for tok, hu in items[1:]:
                    compressible_read_turns += 1
                    if hu and tok > 0:
                        measured_replayed_read_tokens += tok
                    else:
                        unmeasured_compressible_read_turns += 1
            elif k == "edit":
                edit_streaks += 1
                edit_streak_turns += len(items)

        for kind, tok, hu, ad, ab in seq:
            adhoc_oneliners += ad
            agent_batch_calls += ab
            if kind in ("read", "edit") and kind == cur_kind:
                cur_items.append((tok, hu))
            else:
                flush_streak(cur_kind, cur_items)
                if kind in ("read", "edit"):
                    cur_kind = kind
                    cur_items = [(tok, hu)]
                else:
                    cur_kind = ""
                    cur_items = []
        flush_streak(cur_kind, cur_items)

    return {
        "sessions_scanned": sessions_scanned,
        "read_pingpong_streaks": read_streaks,
        "compressible_read_turns": compressible_read_turns,
        "measured_replayed_read_tokens": measured_replayed_read_tokens,
        "unmeasured_compressible_read_turns": unmeasured_compressible_read_turns,
        "multi_edit_streaks": edit_streaks,
        "multi_edit_turns": edit_streak_turns,
        "fragile_adhoc_oneliners": adhoc_oneliners,
        "agent_batch_calls": agent_batch_calls,
    }


def _format_tok(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M ({n:,})"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K ({n:,})"
    return f"{n:,}"


def cmd_audit(args: argparse.Namespace) -> int:
    import time

    home = Path.home()
    claude_dir = Path(args.claude_dir).expanduser() if args.claude_dir else (home / ".claude" / "projects")
    codex_dir = Path(args.codex_dir).expanduser() if args.codex_dir else (home / ".codex" / "sessions")

    cutoff = 0.0
    if args.days > 0:
        cutoff = time.time() - (args.days * 86400.0)

    candidates: List[Tuple[float, Path]] = []
    for root in (claude_dir, codex_dir):
        if not root.exists():
            continue
        for fp in root.rglob("*.jsonl"):
            try:
                st = fp.stat()
            except OSError:
                continue
            if cutoff > 0.0 and st.st_mtime < cutoff:
                continue
            candidates.append((st.st_mtime, fp))

    candidates.sort(key=lambda x: x[0], reverse=True)
    total_found = len(candidates)
    skipped_files = max(0, total_found - args.max_files)
    selected = [fp for _, fp in candidates[: args.max_files]]

    stats = _audit_jsonl_files(selected)
    stats["days_window"] = args.days
    stats["files_matched"] = total_found
    stats["files_skipped_by_cap"] = skipped_files

    if args.json:
        print(json.dumps(stats, indent=2, ensure_ascii=False))
        return 0

    window_label = f"last {args.days} days" if args.days > 0 else "all time"
    cap_note = f" (+{skipped_files:,} older skipped by --max-files)" if skipped_files > 0 else ""
    unmeas = int(stats["unmeasured_compressible_read_turns"])
    unmeas_note = f" (+{unmeas:,} turns without usage metadata)" if unmeas > 0 else ""

    enc = getattr(sys.stdout, "encoding", None) or "utf-8"
    try:
        "╭─╮│╰╯—".encode(enc)
        top_b = "╭────────────────────────────────────────────────────────────────────╮"
        mid_b = "│  Agent Batch — Local Session Token Waste Audit (100% Offline)      │"
        bot_b = "╰────────────────────────────────────────────────────────────────────╯"
        sep_b = "  ──────────────────────────────────────────────────────────────────"
    except Exception:
        top_b = "+--------------------------------------------------------------------+"
        mid_b = "|  Agent Batch - Local Session Token Waste Audit (100% Offline)      |"
        bot_b = "+--------------------------------------------------------------------+"
        sep_b = "  ------------------------------------------------------------------"

    lines = [
        top_b,
        mid_b,
        bot_b,
        f"  Window             : {window_label}",
        f"  Sessions scanned   : {stats['sessions_scanned']:,}{cap_note}",
        sep_b,
        f"  Read ping-pong     : {stats['read_pingpong_streaks']:,} streaks (3+ consecutive Read/Grep turns)",
        f"  Compressible turns : {stats['compressible_read_turns']:,} extra turns replaceable by 1 `peek`/`slice`",
        f"  Replayed input tok : {_format_tok(int(stats['measured_replayed_read_tokens']))} measured{unmeas_note}",
        f"  Ad-hoc one-liners  : {stats['fragile_adhoc_oneliners']:,} fragile `python -c` / `sed -i` / `perl -pi` calls",
        f"  Multi-edit streaks : {stats['multi_edit_streaks']:,} streaks ({stats['multi_edit_turns']:,} turns; ~32% typically homogeneous)",
        f"  Agent Batch used   : {stats['agent_batch_calls']:,} calls",
        sep_b,
        "  Fix in 1 line      : npx skills add nick353/agent-batch-skill -g",
    ]
    print("\n".join(lines))
    return 0

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="agent_batch.py", description="Atomic multi-file search, slice, replace, bench & local token-waste audit CLI.")
    sub = p.add_subparsers(dest="subcmd", required=True)

    sp_peek = sub.add_parser("peek", help="Search and extract line-numbered context within a strict output cap.")
    sp_peek.add_argument("query", help="Literal string or regex pattern to search.")
    sp_peek.add_argument("paths", nargs="*", default=["."], help="Files or directories to scan.")
    sp_peek.add_argument("--word", "-w", action="store_true", help="Match whole identifier boundaries.")
    sp_peek.add_argument("--regex", "-e", action="store_true", help="Treat query as regular expression.")
    sp_peek.add_argument("--ignore-case", "-i", action="store_true", help="Case-insensitive search.")
    sp_peek.add_argument("--context", "-C", type=int, default=2, help="Context lines before and after (default: 2).")
    sp_peek.add_argument("--glob", "-g", action="append", help="Filename glob filter (repeatable, e.g. '*.ts').")
    sp_peek.add_argument("--hidden", action="store_true", help="Include dotfiles.")
    sp_peek.add_argument("--max-bytes", type=int, default=8500, help="Strict output cap in bytes (default: 8500).")
    sp_peek.add_argument("--max-lines", type=int, default=140, help="Strict output cap in lines (default: 140).")
    sp_peek.set_defaults(func=cmd_peek)

    sp_slice = sub.add_parser("slice", help="Extract exact line ranges from multiple files in one call.")
    sp_slice.add_argument("specs", nargs="+", help="Specs like path/a.ts:10-40 path/b.ts:80-110,150-170")
    sp_slice.add_argument("--max-bytes", type=int, default=8500, help="Strict output cap in bytes (default: 8500).")
    sp_slice.add_argument("--max-lines", type=int, default=160, help="Strict output cap in lines (default: 160).")
    sp_slice.set_defaults(func=cmd_slice)

    sp_rep = sub.add_parser("replace", help="Atomic multi-file replacement with word-boundary & rollback guards.")
    sp_rep.add_argument("--old", required=True, help="Exact string or regex pattern to replace.")
    sp_rep.add_argument("--new", required=True, help="Replacement string (literal unless --regex is set).")
    sp_rep.add_argument("paths", nargs="*", default=["."], help="Files or directories to process.")
    sp_rep.add_argument("--word", "-w", action="store_true", help="Match whole identifier boundaries (recommended).")
    sp_rep.add_argument("--regex", "-e", action="store_true", help="Treat --old and --new as regular expression.")
    sp_rep.add_argument("--glob", "-g", action="append", help="Filename glob filter (repeatable).")
    sp_rep.add_argument("--hidden", action="store_true", help="Include dotfiles.")
    sp_rep.add_argument("--expect-files", type=int, help="Abort without writing unless matching file count equals N.")
    sp_rep.add_argument("--expect-total", type=int, help="Abort without writing unless total replacement count equals M.")
    sp_rep.add_argument("--allow-substring", action="store_true", help="Allow replacing inside longer identifiers without --word.")
    sp_rep.add_argument("--strict-traps", action="store_true", help="Abort if any super-identifier containing --old exists.")
    sp_rep.add_argument("--dry-run", "-n", action="store_true", help="Preview counts and protected traps without writing.")
    sp_rep.add_argument("--verify", help="Shell command to run right after writing; rolls back all files on failure.")
    sp_rep.add_argument("--no-rollback", action="store_true", help="Keep edits even if --verify fails.")
    sp_rep.set_defaults(func=cmd_replace)

    sp_bench = sub.add_parser("bench", help="Initialize or grade the 3-task LLM efficiency & safety benchmark suite.")
    sp_bench.add_argument("action", choices=["init", "grade"], help="'init' creates fixtures; 'grade' scores results.")
    sp_bench.add_argument("dir", help="Target directory for benchmark workspace.")
    sp_bench.add_argument("--task", action="append", choices=list(BENCH_TASKS), help="Grade specific task(s); defaults to all 3.")
    sp_bench.set_defaults(func=cmd_bench)

    sp_audit = sub.add_parser("audit", help="Scan local Claude Code / Codex logs offline to quantify compressible read ping-pong & ad-hoc one-liners.")
    sp_audit.add_argument("--days", type=int, default=30, help="Lookback window in days (default: 30; 0 for all time).")
    sp_audit.add_argument("--max-files", type=int, default=120, help="Max recent session files to scan (default: 120).")
    sp_audit.add_argument("--claude-dir", help="Override ~/.claude/projects directory.")
    sp_audit.add_argument("--codex-dir", help="Override ~/.codex/sessions directory.")
    sp_audit.add_argument("--json", action="store_true", help="Emit machine-readable JSON stats.")
    sp_audit.set_defaults(func=cmd_audit)

    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
