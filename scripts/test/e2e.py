"""End to end: spawn one agent per profile and send each a task, both concurrently, collect turn-end replies with wait,
then kill the run. Concurrency checks that parallel spawns and sends never collide or swap messages.

Usage: python3 scripts/test/e2e.py [--agent claude --agent codex] [--cwd DIR] [--host user@server --cwd REMOTE_DIR]
Needs tmux and the agent CLIs logged in, on the server when --host is given.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "tmux_agent_team.py"
RUN = "e2e"
HOST: list[str] = []


def call(*args: str) -> list[dict]:
    output = subprocess.run([sys.executable, str(CLI), *args, *HOST], check=True, stdout=subprocess.PIPE, text=True).stdout
    print(output, end="")
    return [json.loads(line) for line in output.splitlines() if line.startswith("{")]


def call_all(commands: list[tuple[str, ...]]) -> list[list[dict]]:
    with ThreadPoolExecutor(len(commands)) as pool:
        return list(pool.map(lambda args: call(*args), commands))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", action="append", default=[])
    parser.add_argument("--cwd", default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument("--host")
    args = parser.parse_args()
    if args.host:
        HOST.extend(["--host", args.host])
    agents = args.agent or ["claude", "codex"]
    try:
        spawned = call_all([("spawn", f"{RUN}:{kind}", "--agent", kind, "--cwd", args.cwd) for kind in agents])
        for kind, records in zip(agents, spawned):
            assert records[0]["session"], f"{kind} did not show a session id: {records[0]}"
        tasks = Path(tempfile.mkdtemp())
        for kind in agents:
            (tasks / kind).write_text(f"Reply with exactly: PONG-{kind}")
        call_all([("send", f"{RUN}:{kind}", "--file", str(tasks / kind)) for kind in agents])
        replies = {}
        while len(replies) < len(agents):
            for record in call("wait", RUN, "--timeout", "180"):
                replies[record["address"].split(":")[1]] = record["text"].strip()
        for kind in agents:
            assert replies[kind] == f"PONG-{kind}", f"{kind} replied {replies[kind]!r}"
        status = call("status", RUN)
        assert all(record["unread"] == 0 and record["turns"] == 1 and record["latest"]["final"] for record in status), status
        print("E2E PASSED")
    finally:
        call("kill", RUN)


if __name__ == "__main__":
    main()
