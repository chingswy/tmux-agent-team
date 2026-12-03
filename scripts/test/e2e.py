"""End to end: spawn one agent per profile, send a task, collect turn-end replies with wait, then kill the run.

Usage: python3 scripts/test/e2e.py [--agent claude --agent codex] [--cwd DIR]
Needs tmux and the agent CLIs logged in.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "tmux_agent_team.py"
RUN = "e2e"


def call(*args: str) -> list[dict]:
    output = subprocess.run([sys.executable, str(CLI), *args], check=True, stdout=subprocess.PIPE, text=True).stdout
    print(output, end="")
    return [json.loads(line) for line in output.splitlines() if line.startswith("{")]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", action="append", default=[])
    parser.add_argument("--cwd", default=str(Path(__file__).resolve().parents[2]))
    args = parser.parse_args()
    agents = args.agent or ["claude", "codex"]
    try:
        for kind in agents:
            record = call("spawn", f"{RUN}:{kind}", "--agent", kind, "--cwd", args.cwd)[0]
            assert record["session"], f"{kind} did not show a session id: {record}"
        for kind in agents:
            call("send", f"{RUN}:{kind}", "--text", f"Reply with exactly: PONG-{kind}")
        replies = {}
        while len(replies) < len(agents):
            for record in call("wait", RUN, "--timeout", "180"):
                replies[record["address"].split(":")[1]] = record["text"].strip()
        for kind in agents:
            assert replies[kind] == f"PONG-{kind}", f"{kind} replied {replies[kind]!r}"
        status = call("status", RUN)
        assert all(record["unread"] == 0 and record["turns"] == 1 for record in status), status
        print("E2E PASSED")
    finally:
        call("kill", RUN)


if __name__ == "__main__":
    main()
