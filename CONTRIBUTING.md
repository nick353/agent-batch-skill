# Contributing to Agent Batch Skill

Contributions are welcome! To keep `agent-batch` portable across every AI coding agent and server environment, please follow these design principles:

1. **Zero external dependencies**: `agent_batch.py` uses only the Python 3.8+ standard library (`cmd_cap.pl` uses standard `/usr/bin/perl`).
2. **All-or-nothing safety**: Any file modification command must validate all targets in memory before touching disk, preserve original line endings (`CRLF` / `LF`) and permissions, and support automatic rollback on verification failure.
3. **Measure before & after**: Run the built-in 3-task benchmark (`python3 skills/agent-batch/scripts/agent_batch.py bench init /tmp/abatch-check`) including the heterogeneous anti-case (`task3_hetero`) and unit tests (`python3 -m unittest discover -s tests -v`) before opening a PR.
