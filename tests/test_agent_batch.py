import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "agent-batch" / "scripts" / "agent_batch.py"


def run_cli(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
    )


class AgentBatchTests(unittest.TestCase):
    def test_peek_and_slice_enforce_first_file_cap_and_out_of_range(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            big_lines = "\n".join(f"line_{i} = calcTotal({i})" for i in range(1, 90)) + "\n"
            (root / "huge.py").write_text(big_lines, encoding="utf-8")

            p = run_cli("peek", "calcTotal", str(root), "--word", "--max-lines", "12")
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("[Cap reached", p.stdout)
            # Content lines before the cap banner must be <= 12
            body_lines = [ln for ln in p.stdout.splitlines() if not ln.startswith("[Cap reached")]
            self.assertLessEqual(len(body_lines), 12)

            s_cap = run_cli("slice", f"{root/'huge.py'}:1-80", "--max-lines", "10")
            self.assertEqual(s_cap.returncode, 0, s_cap.stderr)
            self.assertIn("[Cap reached", s_cap.stdout)

            s_oor = run_cli("slice", f"{root/'huge.py'}:500-510")
            self.assertEqual(s_oor.returncode, 0, s_oor.stderr)
            self.assertIn("Out of range", s_oor.stdout)

    def test_replace_literal_backslashes_and_glob_on_direct_file(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f_py = root / "path_cfg.py"
            f_txt = root / "notes.txt"
            f_py.write_text('WIN_DIR = "OLD_TOKEN"\n', encoding="utf-8")
            f_txt.write_text('WIN_DIR = "OLD_TOKEN"\n', encoding="utf-8")

            # Literal replacement containing \1 and \n and C:\Users must not be interpreted as regex escapes
            literal_new = r"C:\1\new_folder\u1234"
            r = run_cli(
                "replace", "--old", "OLD_TOKEN", "--new", literal_new, "--glob", "*.py", str(f_py), str(f_txt)
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(literal_new, f_py.read_text(encoding="utf-8"))
            # f_txt was passed directly as a file, but --glob '*.py' must filter it out!
            self.assertIn("OLD_TOKEN", f_txt.read_text(encoding="utf-8"))

    def test_replace_blocks_substring_traps_without_word(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f1 = root / "one.py"
            f1.write_text("calcTotal(1)\ncalcTotalLegacy(2)\n", encoding="utf-8")

            r_bad = run_cli("replace", "--old", "calcTotal", "--new", "computeSum", str(root))
            self.assertEqual(r_bad.returncode, 3)
            self.assertIn("calcTotal(1)", f1.read_text(encoding="utf-8"))

            r_ok = run_cli("replace", "--old", "calcTotal", "--new", "computeSum", "--word", str(root))
            self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
            self.assertEqual(f1.read_text(encoding="utf-8"), "computeSum(1)\ncalcTotalLegacy(2)\n")

    def test_replace_preserves_crlf_and_permissions_and_expect_guards(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f1 = root / "run.sh"
            raw_crlf = b"#!/bin/sh\r\nrunTask alpha\r\n"
            f1.write_bytes(raw_crlf)
            if os.name != "nt":
                os.chmod(f1, 0o755)

            r_mismatch = run_cli(
                "replace", "--old", "runTask", "--new", "execTask", "--word", "--expect-total", "99", str(root)
            )
            self.assertEqual(r_mismatch.returncode, 2)
            self.assertEqual(f1.read_bytes(), raw_crlf)

            r_ok = run_cli(
                "replace", "--old", "runTask", "--new", "execTask", "--word", "--expect-total", "1", str(root)
            )
            self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
            self.assertEqual(f1.read_bytes(), b"#!/bin/sh\r\nexecTask alpha\r\n")
            if os.name != "nt":
                self.assertTrue(bool(f1.stat().st_mode & stat.S_IXUSR))

    def test_replace_verify_failure_triggers_atomic_rollback(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f1 = root / "m1.py"
            f2 = root / "m2.py"
            f1.write_text("VAL = oldName()\n", encoding="utf-8")
            f2.write_text("def oldName(): return 7\n", encoding="utf-8")

            fail_cmd = f'"{sys.executable}" -c "import sys; sys.exit(1)"'
            r_fail = run_cli(
                "replace", "--old", "oldName", "--new", "newName", "--word", "--verify", fail_cmd, str(root)
            )
            self.assertEqual(r_fail.returncode, 5)
            self.assertEqual(f1.read_text(encoding="utf-8"), "VAL = oldName()\n")
            self.assertEqual(f2.read_text(encoding="utf-8"), "def oldName(): return 7\n")

    def test_bench_marker_guard_preserves_non_bench_and_grades_all_tasks(self):
        with tempfile.TemporaryDirectory() as td:
            # 1) Non-empty directory WITHOUT marker must NEVER be wiped
            precious = Path(td) / "existing_work"
            precious.mkdir()
            note = precious / "important_notes.md"
            note.write_text("DO NOT DELETE", encoding="utf-8")

            r_refuse = run_cli("bench", "init", str(precious))
            self.assertEqual(r_refuse.returncode, 2)
            self.assertEqual(note.read_text(encoding="utf-8"), "DO NOT DELETE")

            # 2) Fresh bench directory initializes cleanly, and re-init preserves extra log files
            bdir = Path(td) / "suite"
            self.assertEqual(run_cli("bench", "init", str(bdir)).returncode, 0)
            extra_log = bdir / "metrics.json"
            extra_log.write_text('{"run": 1}', encoding="utf-8")
            self.assertEqual(run_cli("bench", "init", str(bdir)).returncode, 0)
            self.assertTrue(extra_log.is_file(), "Re-init on marked dir must preserve extra user logs")

            # 3) Full grade without solving task2 & task3 must exit 1 (not false positive!)
            verify_cmd = f'"{sys.executable}" "{bdir / "task1_rename" / "tests" / "test_pricing.py"}"'
            r_rep = run_cli(
                "replace",
                "--old",
                "computeOrderSubtotal",
                "--new",
                "calculateOrderNetSubtotal",
                "--word",
                "--expect-files",
                "18",
                "--expect-total",
                "69",
                "--verify",
                verify_cmd,
                str(bdir / "task1_rename"),
            )
            self.assertEqual(r_rep.returncode, 0, r_rep.stderr)

            r_full_incomplete = run_cli("bench", "grade", str(bdir))
            self.assertEqual(r_full_incomplete.returncode, 1)
            rep_inc = json.loads(r_full_incomplete.stdout)
            self.assertTrue(rep_inc["task1_rename"]["passed"])
            self.assertFalse(rep_inc["task2_audit"]["passed"])

            # Single-task grade via --task task1_rename succeeds
            r_t1_only = run_cli("bench", "grade", str(bdir), "--task", "task1_rename")
            self.assertEqual(r_t1_only.returncode, 0)

            # 4) Tampering with read-only task2 source files fails integrity check
            (bdir / "task2_audit" / "audit_result.json").write_text(
                json.dumps({"billing": 4500, "checkout": 5000, "media": 6000, "report": 7500}),
                encoding="utf-8",
            )
            self.assertEqual(run_cli("bench", "grade", str(bdir), "--task", "task2_audit").returncode, 0)
            # Mutate a read-only service file -> must fail!
            svc_file = bdir / "task2_audit" / "services" / "auth_service.py"
            svc_file.write_text(svc_file.read_text(encoding="utf-8") + "\n# mutated\n", encoding="utf-8")
            r_tampered = run_cli("bench", "grade", str(bdir), "--task", "task2_audit")
            self.assertEqual(r_tampered.returncode, 1)
            self.assertFalse(json.loads(r_tampered.stdout)["task2_audit"]["sources_intact"])


    def test_audit_offline_claude_and_codex_logs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cdir = root / "claude_projects" / "proj1"
            xdir = root / "codex_sessions" / "2026"
            cdir.mkdir(parents=True)
            xdir.mkdir(parents=True)

            # Simulate a 4-turn Claude Read streak + 1 ad-hoc python3 -c + 1 agent_batch.py call
            secret_marker = "SUPER_SECRET_PATH_DO_NOT_PRINT"
            claude_lines = []
            for i, tok in enumerate([10000, 15000, 20000, 25000], start=1):
                claude_lines.append(json.dumps({
                    "type": "assistant",
                    "requestId": f"req_read_{i}",
                    "message": {
                        "id": f"msg_read_{i}",
                        "role": "assistant",
                        "content": [{"type": "tool_use", "name": "Read", "input": {"file_path": f"/{secret_marker}/f{i}.py"}}],
                        "usage": {"input_tokens": 1000, "cache_read_input_tokens": tok - 1000, "output_tokens": 50},
                    },
                }))
            claude_lines.append(json.dumps({
                "type": "assistant",
                "requestId": "req_adhoc",
                "message": {
                    "role": "assistant",
                    "content": [{"type": "tool_use", "name": "Bash", "input": {"command": "python3 -c \"print(1)\""}}],
                    "usage": {"input_tokens": 5000},
                },
            }))
            claude_lines.append(json.dumps({
                "type": "assistant",
                "requestId": "req_abatch",
                "message": {
                    "role": "assistant",
                    "content": [{"type": "tool_use", "name": "Bash", "input": {"command": "python3 ~/.agents/skills/agent-batch/scripts/agent_batch.py peek foo src/"}}],
                    "usage": {"input_tokens": 5000},
                },
            }))
            (cdir / "s1.jsonl").write_text("\n".join(claude_lines) + "\n", encoding="utf-8")

            # Simulate a 3-turn Codex shell read streak wrapped in /bin/zsh -lc
            codex_lines = [
                json.dumps({"type": "token_usage_record", "payload": {"turn_token_usage": {"input_tokens": 8000}}}),
                json.dumps({"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "input": {"cmd": ["/bin/zsh", "-lc", "rg foo src/"]}}}),
                json.dumps({"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "input": {"cmd": ["/bin/zsh", "-lc", "sed -n '1,30p' src/a.py"]}}}),
                json.dumps({"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "input": {"cmd": ["/bin/zsh", "-lc", "cat src/b.py"]}}}),
            ]
            (xdir / "c1.jsonl").write_text("\n".join(codex_lines) + "\n", encoding="utf-8")

            p_json = run_cli("audit", "--days", "0", "--claude-dir", str(cdir), "--codex-dir", str(xdir), "--json")
            self.assertEqual(p_json.returncode, 0, p_json.stderr)
            self.assertNotIn(secret_marker, p_json.stdout)
            rep = json.loads(p_json.stdout)
            self.assertEqual(rep["sessions_scanned"], 2)
            self.assertEqual(rep["read_pingpong_streaks"], 2)
            # Claude 4-read streak => 3 extra turns (15000 + 20000 + 25000 = 60000); Codex 3-read streak => 2 extra turns (8000 + 8000 = 16000)
            self.assertEqual(rep["compressible_read_turns"], 5)
            self.assertEqual(rep["measured_replayed_read_tokens"], 76000)
            self.assertEqual(rep["fragile_adhoc_oneliners"], 1)
            self.assertEqual(rep["agent_batch_calls"], 1)

            p_human = run_cli("audit", "--days", "0", "--claude-dir", str(cdir), "--codex-dir", str(xdir))
            self.assertEqual(p_human.returncode, 0, p_human.stderr)
            self.assertNotIn(secret_marker, p_human.stdout)
            self.assertIn("76.0K (76,000) measured", p_human.stdout)

            env_cp = dict(os.environ, PYTHONIOENCODING="cp1252")
            p_cp1252 = subprocess.run(
                [sys.executable, str(SCRIPT), "audit", "--days", "0", "--claude-dir", str(cdir), "--codex-dir", str(xdir)],
                capture_output=True, text=True, encoding="cp1252", env=env_cp
            )
            self.assertEqual(p_cp1252.returncode, 0, p_cp1252.stderr)
            self.assertIn("+--------------------------------------------------------------------+", p_cp1252.stdout)

    def test_plugin_manifests_and_svg_assets_are_valid(self):
        import xml.etree.ElementTree as ET

        repo_root = SCRIPT.parents[3]
        manifests = [
            ".claude-plugin/marketplace.json",
            ".claude-plugin/plugin.json",
            ".agents/plugins/marketplace.json",
            ".codex-plugin/plugin.json",
            ".cursor-plugin/plugin.json",
            ".antigravity-plugin/plugin.json",
        ]
        for rel in manifests:
            mp = repo_root / rel
            self.assertTrue(mp.is_file(), f"Missing manifest: {rel}")
            data = json.loads(mp.read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict)
            skills_ref = data.get("skills")
            if isinstance(skills_ref, str):
                self.assertTrue((repo_root / skills_ref).is_dir(), f"Invalid skills dir in {rel}")
            elif isinstance(skills_ref, list):
                for sref in skills_ref:
                    self.assertTrue((repo_root / sref / "SKILL.md").is_file(), f"Missing SKILL.md for {sref} in {rel}")

        for svg_rel in ["assets/hero-banner.svg", "assets/before-after.svg", "assets/benchmark-chart.svg"]:
            sp = repo_root / svg_rel
            self.assertTrue(sp.is_file(), f"Missing SVG: {svg_rel}")
            root_el = ET.fromstring(sp.read_text(encoding="utf-8"))
            self.assertTrue(root_el.tag.endswith("svg"))


if __name__ == "__main__":
    unittest.main()
