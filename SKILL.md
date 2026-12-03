---
name: tmux-agent-team
description: Run several coding agents (Claude Code, Codex, or other CLI agents) in tmux windows, dispatch tasks to them, and collect their turn-end replies as the coordinator. Use when the user wants work done in parallel by multiple agents, delegated to codex or claude in tmux, or wants to check on or talk to agents already running in tmux.
---

# tmux-agent-team

You coordinate. Each worker is an agent CLI in its own tmux window and only sees its task. You read its replies and answer or forward. Workers never message each other.

Run `python3 <skill_dir>/scripts/tmux_agent_team.py <command>`. Output is JSON lines. An address is `<run>:<name>`; a run is the tmux session `ta-<run>`.

## Workflow

1. Write one task file per worker from `references/task-template.md`. Parallel workers edit disjoint files.
2. `spawn <run>:<name> --agent codex|claude --cwd <dir>`. Known startup dialogs are answered from `dialogs` in `config.json`. If `session` still comes back empty, read the returned screen, clear it with `keys`, and add the dialog to `config.json`.
3. `send <run>:<name> --text "Read <task file> and do the task it describes."`
4. `wait <run>` blocks until a worker ends a turn and prints all unread replies. Keep it in the background and do your own work meanwhile.
5. `TASK DONE: <report>` means review the report. Anything else is a question or blocker: decide and `send` back, or get the answer from the worker that owns it.
6. `kill <run>` after every report is reviewed.

## Other commands

- `keys <address> --key Down --key Enter`: dialogs and selection lists.
- `last <address>`: latest turn-end reply. `history <address>`: recent messages including intermediate ones.
- `peek <address>`: current screen. `status [<run>]`: one line per worker.
- `kill <run>:<name>`: one worker.

## Rules

- Interact only through this tool; do not hand-roll `tmux send-keys`.
- `send` refuses when the input box holds unsubmitted text: ask the user about it.
- Judge progress from replies, not from the screen.
