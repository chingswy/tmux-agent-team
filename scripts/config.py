"""Agent profiles from config.json in the skill directory."""
from __future__ import annotations

import json
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config.json"


def profile(kind: str) -> dict:
    agents = json.loads(CONFIG.read_text())["agents"]
    if kind not in agents:
        raise SystemExit(f"unknown agent '{kind}', configured in {CONFIG}: {sorted(agents)}")
    return agents[kind]
