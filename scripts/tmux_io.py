"""tmux primitives: addressing, window options, screen capture and screen state.

An address is `<run>:<name>`. Each run is the tmux session `ta-<run>`, each agent a window named `<name>`.
Per-window state (agent kind, session id, read cursor) lives in tmux window options `@ta_*`.
"""
from __future__ import annotations

import os
import re
import subprocess
import time

PREFIX = "ta-"
SHELLS = {"bash", "zsh", "fish", "sh", "dash"}
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
LEADING = re.compile(r"((?:\x1b\[[0-9;]*m|\s)*)\S")
BORDER = re.compile(r"[\s─━═│┃╭╮╰╯┌┐└┘├┤┬┴┼]*")
DIM = "\x1b[2m"
# A placeholder whose first character sits under a drawn (inverse) cursor: only the text after it is dim.
CURSOR_ON_PLACEHOLDER = re.compile(r"(?:\x1b\[[0-9;]*m|\s)*\x1b\[7m\S(?:\x1b\[0m)?\x1b\[(?:0;)?2m")


def tmux(args: list[str], stdin: str | None = None) -> str:
    return subprocess.run(["tmux", *args], input=stdin, check=True, stdout=subprocess.PIPE, text=True).stdout


def split(address: str) -> tuple[str, str]:
    if address.count(":") != 1:
        raise SystemExit(f"expected <run>:<name>, got '{address}'")
    run, name = address.split(":")
    return run, name


def session(run: str) -> str:
    return PREFIX + run


def target(address: str) -> str:
    run, name = split(address)
    return f"{session(run)}:{name}"


def run_exists(run: str) -> bool:
    return subprocess.run(["tmux", "has-session", "-t", "=" + session(run)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def runs() -> list[str]:
    names = subprocess.run(["tmux", "list-sessions", "-F", "#{session_name}"],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout.split()
    return [name[len(PREFIX):] for name in names if name.startswith(PREFIX)]


def names(run: str) -> list[str]:
    if not run_exists(run):
        raise SystemExit(f"no run '{run}' (tmux session {session(run)})")
    return tmux(["list-windows", "-t", "=" + session(run), "-F", "#{window_name}"]).split()


def open_window(run: str, name: str, directory: str) -> None:
    """Open window <name> in the run, creating the run first if needed. Concurrent spawns into a new run are safe:
    only one new-session can win, the others fall through to new-window."""
    if run_exists(run) and name in names(run):
        raise SystemExit(f"{run}:{name} already exists")
    created = subprocess.run(["tmux", "new-session", "-d", "-s", session(run), "-n", name, "-c", directory,
                              "-x", "240", "-y", "60"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if created.returncode != 0:
        tmux(["new-window", "-d", "-t", "=" + session(run), "-n", name, "-c", directory])


def get_option(address: str, key: str) -> str:
    return tmux(["show-options", "-w", "-q", "-v", "-t", target(address), f"@ta_{key}"]).strip()


def set_option(address: str, key: str, value: str) -> None:
    tmux(["set-option", "-w", "-t", target(address), f"@ta_{key}", value])


def pane_command(address: str) -> str:
    return tmux(["display-message", "-p", "-t", target(address), "#{pane_current_command}"]).strip()


def screen(address: str) -> list[str]:
    return tmux(["capture-pane", "-p", "-e", "-t", target(address)]).splitlines()


def plain(raw: list[str]) -> list[str]:
    lines = [ANSI.sub("", line).rstrip() for line in raw]
    return [line for line in lines if not BORDER.fullmatch(line)]


def pending_input(raw: list[str], prompt_marks: list[str]) -> str:
    """Unsubmitted text in the input box: the last line starting with a prompt mark, ignoring dim placeholders."""
    for line in reversed(raw):
        text = ANSI.sub("", line).strip()
        mark = next((m for m in prompt_marks if text.startswith(m)), None)
        if mark is None:
            continue
        rest = line.split(mark, 1)[1]
        match = LEADING.match(rest)
        if not match:
            return ""
        codes = re.findall(r"\x1b\[[0-9;]*m", match.group(1))
        if (codes and codes[-1] == DIM) or CURSOR_ON_PLACEHOLDER.match(rest):
            return ""
        return ANSI.sub("", rest).strip()
    return ""


def state(address: str, profile: dict) -> str:
    """exited, pending (unsubmitted input), working, idle, or starting (no prompt visible yet)."""
    if pane_command(address) in SHELLS:
        return "exited"
    raw = screen(address)
    if pending_input(raw, profile["prompt_marks"]):
        return "pending"
    text = "\n".join(plain(raw))
    if any(mark in text for mark in profile["busy_marks"]):
        return "working"
    if any(line.strip().startswith(tuple(profile["prompt_marks"])) for line in plain(raw)):
        return "idle"
    return "starting"


def paste(address: str, text: str) -> None:
    """Paste as one bracketed block so newlines do not submit early. Each call uses its own buffer,
    so concurrent sends to different agents cannot swap or lose each other's text."""
    if text.startswith("/"):
        text = " " + text
    buffer = f"ta-send-{os.getpid()}"
    tmux(["load-buffer", "-b", buffer, "-"], stdin=text)
    tmux(["paste-buffer", "-p", "-d", "-b", buffer, "-t", target(address)])
    time.sleep(2)


def submit(address: str) -> None:
    tmux(["send-keys", "-t", target(address), "Enter"])
    time.sleep(3)


def press(address: str, keys: list[str], literal: str | None) -> None:
    for key in keys:
        tmux(["send-keys", "-t", target(address), key])
        time.sleep(0.3)
    if literal:
        tmux(["send-keys", "-l", "-t", target(address), literal])
