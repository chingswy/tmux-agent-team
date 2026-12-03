"""Session readers: turn an agent's own session record into a uniform event list.

Each event is {"time", "text", "final"}. A final event is the reply that ended a turn,
the point where the agent stops and waits for input. Non-final events are intermediate assistant text.
A profile names a built-in reader ("claude", "codex") or gives "reader_command", an external program
that receives the session id and prints the same events as JSON lines.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
from pathlib import Path


def lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def codex_file(session_id: str) -> Path | None:
    home = Path(os.environ.get("CODEX_HOME", "~/.codex")).expanduser()
    found = sorted((home / "sessions").glob(f"*/*/*/rollout-*-{session_id}.jsonl"))
    return found[-1] if found else None


def codex_events(path: Path) -> list[dict]:
    events = []
    for entry in lines(path):
        payload = entry.get("payload")
        if not isinstance(payload, dict):
            continue
        if entry["type"] == "event_msg" and payload.get("type") == "task_complete":
            text = payload.get("last_agent_message") or ""
            if events and not events[-1]["final"] and events[-1]["text"] == text:
                events.pop()
            events.append({"time": entry["timestamp"], "text": text, "final": True})
        elif entry["type"] == "response_item" and payload.get("type") == "message" and payload.get("role") == "assistant":
            text = "\n".join(part.get("text", "") for part in payload.get("content", []) if part.get("type") == "output_text")
            if text:
                events.append({"time": entry["timestamp"], "text": text, "final": False})
    return events


def claude_file(session_id: str) -> Path | None:
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR", "~/.claude")).expanduser()
    found = sorted((home / "projects").glob(f"*/{session_id}.jsonl"))
    return found[-1] if found else None


def claude_events(path: Path) -> list[dict]:
    """Claude writes one entry per content block; blocks of one message share message.id."""
    events = []
    texts: dict[str, list[str]] = {}
    for entry in lines(path):
        message = entry.get("message")
        if entry.get("type") != "assistant" or not isinstance(message, dict):
            continue
        key = message.get("id", "")
        texts.setdefault(key, []).extend(block["text"] for block in message.get("content", [])
                                         if block.get("type") == "text")
        stop = message.get("stop_reason")
        if stop not in ("end_turn", "tool_use"):
            continue
        parts = texts.pop(key)
        if stop == "end_turn" or parts:
            events.append({"time": entry["timestamp"], "text": "\n".join(parts), "final": stop == "end_turn"})
    return events


BUILTIN = {"codex": (codex_file, codex_events), "claude": (claude_file, claude_events)}


def events(profile: dict, session_id: str) -> list[dict]:
    """All events of a session so far; empty when the record does not exist yet."""
    if "reader_command" in profile:
        command = profile["reader_command"].format(session_id=shlex.quote(session_id))
        output = subprocess.run(command, shell=True, check=True, stdout=subprocess.PIPE, text=True).stdout
        return [json.loads(line) for line in output.splitlines() if line.strip()]
    locate, parse = BUILTIN[profile["reader"]]
    path = locate(session_id)
    return parse(path) if path else []
