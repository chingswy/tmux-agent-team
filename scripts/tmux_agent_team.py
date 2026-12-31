#!/usr/bin/env python3
"""Run coding agents (Claude Code, Codex, ...) in tmux windows and route their replies through one coordinator.

Addresses are `<run>:<name>`. Only the coordinator calls this tool; workers just see their task text.
With `--host`, the same command runs on another machine over ssh (see remote.py).
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

import config
import readers
import remote
import tmux_io as tx

SKILL_DIR = Path(__file__).resolve().parent.parent
# A session id stands alone; a UUID inside a path (a working directory shown on screen) is not one.
UUID = re.compile(r"(?<![/\w-])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?![/\w-])")


def emit(record: dict) -> None:
    print(json.dumps(record, ensure_ascii=False))


def profile_of(address: str) -> dict:
    return config.profile(tx.get_option(address, "agent"))


def session_id(address: str) -> str:
    """Session id shown in the status line, read once from the bottom of the screen and cached."""
    known = tx.get_option(address, "session")
    if known:
        return known
    bottom = [line for line in tx.plain(tx.screen(address)) if line.strip()][-4:]
    found = UUID.findall("\n".join(bottom))
    if found:
        tx.set_option(address, "session", found[-1])
        return found[-1]
    return ""


def events(address: str) -> list[dict]:
    sid = session_id(address)
    return readers.events(profile_of(address), sid) if sid else []


def finals(address: str) -> list[dict]:
    return [event for event in events(address) if event["final"]]


def addresses(run: str, names: list[str]) -> list[str]:
    existing = tx.names(run)
    missing = [name for name in names if name not in existing]
    if missing:
        raise SystemExit(f"run '{run}' has no agents {missing}, it has {existing}")
    return [f"{run}:{name}" for name in names or existing]


def clear_dialogs(address: str, profile: dict) -> None:
    """Answer a known startup dialog (folder trust, update notice) with the keys configured for it."""
    text = "\n".join(tx.plain(tx.screen(address)))
    for dialog in profile.get("dialogs", []):
        if dialog["match"] in text:
            tx.press(address, dialog["keys"], None)
            return


def launch_command(profile: dict, resume: str | None) -> str:
    """The profile's command; with `resume`, the profile's resume fragment goes right after the program name."""
    command = profile["command"].replace("{skill_dir}", str(SKILL_DIR))
    if not resume:
        return command
    if "resume" not in profile:
        raise SystemExit("this agent profile has no 'resume' entry in config.json, cannot resume")
    program, rest = command.split(" ", 1)
    return f"{program} {profile['resume'].replace('{session}', resume)} {rest}"


def ready(address: str, profile: dict) -> bool:
    """The agent's own screen is up. Until then the bottom lines are the shell, whose command line may hold a resume id."""
    return tx.state(address, profile) in ("idle", "working")


def spawn(address: str, kind: str, cwd: str, resume: str | None) -> None:
    """Start an agent in a new window. With `resume`, it reopens that earlier session with the current default flags,
    and the replies already in that session count as read."""
    profile = config.profile(kind)
    command = launch_command(profile, resume)
    run, name = tx.split(address)
    directory = str(Path(cwd).expanduser().resolve())
    if not Path(directory).is_dir():
        raise SystemExit(f"no directory {directory} on the machine the agent runs on (with --host, quote a path starting with ~)")
    tx.open_window(run, name, directory)
    tx.set_option(address, "agent", kind)
    tx.set_option(address, "read", "0")
    tx.tmux(["send-keys", "-t", tx.target(address), "-l", command])
    tx.tmux(["send-keys", "-t", tx.target(address), "Enter"])
    deadline = time.time() + profile["ready_timeout"]
    while time.time() < deadline and not (ready(address, profile) and session_id(address)):
        clear_dialogs(address, profile)
        time.sleep(2)
    sid = session_id(address) if ready(address, profile) else ""
    if resume and sid:
        tx.set_option(address, "read", str(len(finals(address))))
    record = {"address": address, "agent": kind, "cwd": directory, "session": sid, "command": command}
    if not sid:
        record["screen"] = [line for line in tx.plain(tx.screen(address)) if line.strip()][-15:]
        record["hint"] = "no session id on screen yet: clear any dialog with `keys`, then `send` the task"
    emit(record)


def send(address: str, text: str) -> None:
    profile = profile_of(address)
    left = tx.pending_input(tx.screen(address), profile["prompt_marks"])
    if left:
        raise SystemExit(f"{address} has unsubmitted input: {left!r}. Decide what to do with it before sending.")
    tx.paste(address, text)
    if not tx.pending_input(tx.screen(address), profile["prompt_marks"]):
        raise SystemExit(f"{address}: the paste did not reach the input box, nothing was submitted")
    tx.submit(address)
    left = tx.pending_input(tx.screen(address), profile["prompt_marks"])
    emit({"address": address, "submitted": not left, "state": tx.state(address, profile), "session": session_id(address)})
    if left:
        raise SystemExit(1)


def keys(address: str, names: list[str], literal: str | None, wait: float) -> None:
    tx.press(address, names, literal)
    time.sleep(wait)
    emit({"address": address, "keys": names, "state": tx.state(address, profile_of(address)),
          "screen": [line for line in tx.plain(tx.screen(address)) if line.strip()][-15:]})


def unread(address: str) -> tuple[list[dict], int]:
    """Turn-end replies not yet handed to the coordinator, and the total count to mark as read once handed over."""
    replies = finals(address)
    return replies[int(tx.get_option(address, "read") or 0):], len(replies)


def mark(read: dict[str, int]) -> None:
    """Record how many turn-end replies of each agent the coordinator has received."""
    for address, total in read.items():
        tx.set_option(address, "read", str(total))


def wait(run: str, names: list[str], timeout: float, interval: float, mark_read: bool) -> None:
    """Block until any listed agent has unread turn-end replies; print them and mark them read.
    Without `mark_read` they stay unread and the last line says what to pass to `mark` once they have arrived."""
    addresses(run, names)  # named agents must exist at the start
    deadline = time.time() + timeout
    while True:
        received = {}
        # The run changes while we wait: agents spawned later are watched too, killed ones are dropped.
        existing = tx.names(run)
        for address in [f"{run}:{name}" for name in (names or existing) if name in existing]:
            new, total = unread(address)
            for event in new:
                emit({"address": address, "time": event["time"], "text": event["text"]})
            if new:
                received[address] = total
        if received:
            if mark_read:
                mark(received)
            else:
                emit({"read": received})
            return
        if time.time() > deadline:
            raise SystemExit(f"timeout after {timeout:.0f}s with no new replies")
        time.sleep(interval)


def last(address: str) -> None:
    replies = finals(address)
    if not replies:
        raise SystemExit(f"{address} has not finished a turn yet")
    emit({"address": address, "time": replies[-1]["time"], "text": replies[-1]["text"]})


def history(address: str, limit: int) -> None:
    sid = session_id(address)
    if not sid:
        raise SystemExit(f"{address} has no session id yet")
    for event in readers.events(profile_of(address), sid)[-limit:]:
        emit({"address": address, **event})


def peek(address: str) -> None:
    print(f"=== {address} | {tx.state(address, profile_of(address))}")
    print("\n".join(tx.plain(tx.screen(address))))


def status(runs: list[str]) -> None:
    for run in runs or tx.runs():
        for address in addresses(run, []):
            log = events(address)
            replies = [event for event in log if event["final"]]
            read = int(tx.get_option(address, "read") or 0)
            latest = {**log[-1], "text": log[-1]["text"][:200]} if log else None
            emit({"address": address, "agent": tx.get_option(address, "agent"),
                  "state": tx.state(address, profile_of(address)), "session": session_id(address),
                  "turns": len(replies), "unread": len(replies) - read,
                  "last_reply": replies[-1]["time"] if replies else None, "latest": latest})


def kill(target: str) -> None:
    if ":" in target:
        tx.tmux(["kill-window", "-t", tx.target(target)])
    else:
        tx.tmux(["kill-session", "-t", "=" + tx.session(target)])
    emit({"killed": target})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("spawn", help="start an agent in a new window and wait for its session id")
    p.add_argument("address")
    p.add_argument("--agent", required=True, help="profile name in config.json, e.g. claude or codex")
    p.add_argument("--cwd", required=True)
    p.add_argument("--resume", metavar="SESSION_ID", help="reopen this earlier session (the id `status` shows) instead of starting fresh")
    p = commands.add_parser("send", help="paste a message and submit it")
    p.add_argument("address")
    message = p.add_mutually_exclusive_group(required=True)
    message.add_argument("--text")
    message.add_argument("--file", type=Path, help="send the contents of this file, no shell quoting needed")
    p = commands.add_parser("keys", help="press keys for dialogs and selection lists")
    p.add_argument("address")
    p.add_argument("--key", action="append", default=[], help="tmux key name: Enter, Escape, Down, 1, C-c ...")
    p.add_argument("--text", default=None, help="type this literally afterwards, without submitting")
    p.add_argument("--wait", type=float, default=2.0)
    p = commands.add_parser("wait", help="block until an agent finishes a turn, print unread replies")
    p.add_argument("run")
    p.add_argument("--name", action="append", default=[], help="limit to these agents, repeatable")
    p.add_argument("--timeout", type=float, default=3600)
    p.add_argument("--interval", type=float, default=5)
    p.set_defaults(mark=True)
    p = commands.add_parser("last", help="print the latest turn-end reply")
    p.add_argument("address")
    p = commands.add_parser("history", help="print recent assistant messages, intermediate and final")
    p.add_argument("address")
    p.add_argument("--limit", type=int, default=10)
    p = commands.add_parser("peek", help="print the current screen and state")
    p.add_argument("address")
    p = commands.add_parser("status", help="one line per agent")
    p.add_argument("run", nargs="*")
    p = commands.add_parser("kill", help="close an agent window (<run>:<name>) or a whole run (<run>)")
    p.add_argument("target")
    for p in commands.choices.values():
        p.add_argument("--host", help="run this command on another machine: an ssh destination, e.g. user@server or ssh://user@server:2222")
    args = parser.parse_args()
    if args.command == "keys" and not args.key and not args.text:
        parser.error("keys needs --key or --text")
    if args.command == "send" and args.file:
        args.text = args.file.read_text()
        args.file = None
    if args.host:
        raise SystemExit(remote.forward(args.host, vars(args)))
    run(args)


def run(args: argparse.Namespace) -> None:
    """Execute one parsed command on this machine."""
    if args.command == "spawn":
        spawn(args.address, args.agent, args.cwd, args.resume)
    elif args.command == "send":
        send(args.address, args.text)
    elif args.command == "keys":
        keys(args.address, args.key, args.text, args.wait)
    elif args.command == "wait":
        wait(args.run, args.name, args.timeout, args.interval, args.mark)
    elif args.command == "mark":  # only sent by remote.wait
        mark(args.read)
    elif args.command == "last":
        last(args.address)
    elif args.command == "history":
        history(args.address, args.limit)
    elif args.command == "peek":
        peek(args.address)
    elif args.command == "status":
        status(args.run)
    else:
        kill(args.target)


if __name__ == "__main__":
    main()
