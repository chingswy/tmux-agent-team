"""Run this tool's commands on another machine over ssh.

tmux, the session records and the agents all live on that machine, so the whole command runs there and only its output
comes back. Every call carries the scripts, config.json and the parsed arguments on stdin; the scripts are kept in
~/.cache/tmux-agent-team/<content hash>, so nothing is installed by hand and both sides run the same version.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import shlex
import subprocess
import sys
import time
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
OPTIONS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4"]
END = "@@ta-exit"
RETRY_PAUSES = (5, 10, 20, 40, 80)
BOOTSTRAP = """
import argparse, json, shutil, sys, tempfile
from pathlib import Path
job = json.load(sys.stdin)
home = Path.home() / ".cache" / "tmux-agent-team" / job["version"]
if not home.is_dir():
    home.parent.mkdir(parents=True, exist_ok=True)
    fresh = Path(tempfile.mkdtemp(dir=home.parent))
    for name, text in job["files"].items():
        (fresh / name).parent.mkdir(exist_ok=True)
        (fresh / name).write_text(text)
    try:
        fresh.rename(home)
    except OSError:  # a concurrent call put the same version there first
        shutil.rmtree(fresh)
sys.path.insert(0, str(home / "scripts"))
import tmux_agent_team
tmux_agent_team.run(argparse.Namespace(**job["args"]))
"""


def call(host: str, args: dict) -> tuple[int, list[str]]:
    """Exit code and output lines of one command run on `host`. ConnectionError if ssh ended before the command did."""
    paths = [SKILL_DIR / "config.json", *sorted((SKILL_DIR / "scripts").glob("*.py"))]
    files = {str(path.relative_to(SKILL_DIR)): path.read_text() for path in paths}
    version = hashlib.sha256(json.dumps(files).encode()).hexdigest()[:12]
    # UTF-8 so tmux keeps prompt marks and non-ASCII names; bash because the login shell may be anything.
    script = f"export LC_ALL=C.UTF-8; python3 -I -c {shlex.quote(BOOTSTRAP)}; echo \"{END} $?\""
    ssh = subprocess.Popen(["ssh", *OPTIONS, host, "bash -lc " + shlex.quote(script)],
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
    with contextlib.suppress(BrokenPipeError):
        ssh.stdin.write(json.dumps({"version": version, "files": files, "args": args}))
        ssh.stdin.close()
    lines = []
    for line in ssh.stdout:
        if line.startswith(END):
            # Some sshd keep the channel of a finished command open, so do not rely on ssh exiting by itself.
            try:
                ssh.wait(5)
            except subprocess.TimeoutExpired:
                ssh.kill()
            return int(line.split()[1]), lines
        lines.append(line.rstrip("\n"))
    raise ConnectionError(f"ssh to {host} ended (exit {ssh.wait()}) before the command finished")


def show(lines: list[str]) -> None:
    if lines:
        print("\n".join(lines), flush=True)


def wait(host: str, args: dict) -> int:
    """`wait` that survives a dropped connection. The remote side leaves replies unread and reports how far it got;
    they are marked read only after they were printed here, so a reply can arrive twice but never gets lost."""
    deadline = time.time() + args["timeout"]
    failures = 0
    while True:
        started = time.time()
        try:
            code, lines = call(host, {**args, "timeout": max(deadline - started, 0), "mark": False})
            break
        except ConnectionError as error:
            failures = 0 if time.time() - started > 60 else failures + 1
            if failures > len(RETRY_PAUSES):
                raise
            print(f"{error}, reconnecting", file=sys.stderr, flush=True)
            time.sleep(RETRY_PAUSES[max(failures - 1, 0)])
    if code != 0:
        show(lines)
        return code
    show(lines[:-1])
    try:
        call(host, {"command": "mark", "read": json.loads(lines[-1])["read"]})
    except ConnectionError as error:
        print(f"{error}: the replies above stay unread and will be delivered again", file=sys.stderr)
    return 0


def forward(host: str, args: dict) -> int:
    try:
        if args["command"] == "wait":
            return wait(host, args)
        code, lines = call(host, args)
    except ConnectionError as error:
        raise SystemExit(f"{error}. It may have taken effect: check `status --host {host}` before repeating it.")
    show(lines)
    return code
