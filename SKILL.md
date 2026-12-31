---
name: tmux-agent-team
description: Run several coding agents (Claude Code, Codex, or other CLI agents) in tmux windows, dispatch tasks to them, and collect their turn-end replies as the coordinator. Use when the user wants work done in parallel by multiple agents, delegated to codex or claude in tmux, or wants to check on or talk to agents already running in tmux. Also starts and drives agents in tmux on a remote server over ssh, so they work on the code there.
---

# tmux-agent-team

You coordinate. Each worker is an agent CLI in its own tmux window and only sees its task. You read its replies and answer or forward. Workers never message each other.

Run `python3 <skill_dir>/scripts/tmux_agent_team.py <command>`. Output is JSON lines. An address is `<run>:<name>`; a run is the tmux session `ta-<run>`.

## Workflow

1. Write one task file per worker from `references/task-template.md`. Spawn independent tasks at the same time. Parallel workers edit disjoint files, or each works in its own directory copy; never use git worktree.
2. `spawn <run>:<name> --agent codex|claude --cwd <dir>`. Name the run and each worker after what it does (`synth-fix:fridge-door`, not `zero:a`): the user reads the tmux windows directly. Use the same names for task directories and in reports. Known startup dialogs are answered from `dialogs` in `config.json`. If `session` still comes back empty, read the returned screen, clear it with `keys`, and add the dialog to `config.json`.
3. `send <run>:<name> --text "Read <task file> and do the task it describes."` For long or quoted text use `--file <path>` instead of `--text`.
4. Collect turn-end replies. Each reply is delivered once.
   - Claude Code: `wait <run> [--name <name>]... [--timeout <s>] [--interval <s>]` blocks until a worker ends a turn and prints all unread replies. Without `--name` it watches every worker in the run, including ones spawned after it started; killed workers are dropped. Run it with `run_in_background` and do your own work meanwhile; you are notified when it exits.
   - Codex: background commands do not wake you, so start `wait <run>` once as a long-running command and poll that same command session with short yields (under a minute) between your own work. It returns as soon as any worker ends a turn; then start the next `wait`. Do not restart `wait` with a short `--timeout` each round.
5. `TASK DONE: <report>` means review the report. Anything else is a question or blocker: decide and `send` back, or get the answer from the worker that owns it.
6. `kill <run>` after every report is reviewed.

## Other commands

- `keys <address> --key Down --key Enter`: dialogs and selection lists.
- `last <address>`: latest turn-end reply. `history <address>`: recent messages including intermediate ones.
- `peek <address>`: current screen. `status [<run>]`: one line per worker, with `latest`, its most recent message, intermediate or final.
- `kill <run>:<name>`: one worker.
- Restart a worker with its conversation: note `session` from `status`, `kill <run>:<name>`, then `spawn <run>:<name> --agent <kind> --cwd <dir> --resume <session>`. It reopens that session with the current `config.json` flags; replies already in it count as read.

## Agents on a server

Add `--host <ssh destination>` (`user@server`, `ssh://user@server:2222`, or a `~/.ssh/config` name) to any command and it runs on that machine: tmux, the agent and the code it edits are all there. The server needs key-based ssh, tmux, Python 3.9+ and the agent CLI logged in; this tool copies itself over.

- Pass the same `--host` to every command of that run. Addresses do not show the host. Use one `wait` per host.
- `--cwd` is a directory on the server. Quote it when it starts with `~`: `--cwd '~/repo'`.
- The worker cannot see local files. Dispatch with `send --file <local task file>`, which sends the contents, not with "Read <task file>". Your local instructions (AGENTS.md, CLAUDE.md, memory) are not there either: write the rules that matter into the task.
- The report path is on the server: read it with `ssh <host> cat <path>`.
- `wait` reconnects after a dropped connection. A reply may then arrive twice, never zero times.
- Tell the user how to watch: `ssh -t <host> tmux -u attach -t ta-<run>`.

## Rules

- Interact only through this tool; do not hand-roll `tmux send-keys`.
- `send` refuses when the input box holds unsubmitted text: ask the user about it.
- `send` to a working agent does not interrupt it. The agent takes the message in while it continues, and its answer arrives as a normal turn-end reply.
- Judge progress from replies, not from the screen.
