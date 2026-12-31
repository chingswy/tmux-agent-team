# tmux-agent-team

[中文](README.zh.md)

**TL;DR** Manage multiple agents with tmux. Each Claude Code or Codex agent works in its own tmux window with its own context. Your main agent hands out tasks and collects reports, and you can watch, interrupt or guide any agent at any time. Everything runs on the official CLIs with your existing login and subscription.

## Why

Most multi-agent systems treat workers as hidden function calls: a task goes in, a summary comes out. You cannot see the work while it happens, a worker disappears once it returns, and the agents are usually rebuilt on top of a model API instead of running as the products they were trained to be.

tmux-agent-team is built around how large models actually work.

1. **Focused context.** Model quality degrades as the context fills with unrelated material. Each agent holds only its own task, so every context stays short and relevant.
2. **Hierarchical compression.** Workers turn long trajectories into short reports. The coordinator reasons over these summaries, so the system as a whole handles far more work than one context window.
3. **In-context learning persists.** A worker stays alive after its first task. The corrections, conventions and code it has seen remain in its context, so follow-up work builds on them instead of starting over.
4. **Ask instead of guess.** With missing information, a model tends to fill the gap with something plausible. Workers stop and ask; the coordinator answers from what it knows or gets the fact from the worker that has it.
5. **Stopping error accumulation.** In long autonomous runs, small mistakes compound step by step. Every agent is visible in a live window, so you or the coordinator can interrupt and correct a trajectory early.
6. **Operating windows like a person.** The coordinator drives each agent the way a person does: it reads the screen, types, and presses keys. Anything you can do in an agent's window, the coordinator can do too, and you can take over any window at any moment.

**Practically**: no API key, no per-token billing on top of your subscription, nothing to host. Agents live in tmux and survive a restart of the main session. The tool is about 650 lines of standard-library Python.

## Install

Requires tmux and Python 3.9+.

```bash
git clone https://github.com/chingswy/tmux-agent-team ~/.agents/skills/tmux-agent-team   # Codex
mkdir -p ~/.claude/skills && ln -s ~/.agents/skills/tmux-agent-team ~/.claude/skills/tmux-agent-team   # Claude Code
```

Then ask your agent, for example: "Use tmux-agent-team to have two codex agents build the parser and the CLI in parallel."

> [!WARNING]
> Agents start with permission prompts turned off (`--dangerously-skip-permissions` for Claude, `--sandbox danger-full-access --ask-for-approval never` for Codex, which also defaults to `-m gpt-6.3-astra -c model_reasoning_effort=high`), so they can run commands and edit files without asking. Use it only in directories and on machines where that is acceptable. To turn it off, remove those flags from `config.json`.

## Agents on a server

Add `--host user@server` (or `ssh://user@server:2222`) to any command to run the agent in tmux on that server, working directly on the code there. The server needs key-based ssh, tmux, Python 3.9+ and a logged-in agent CLI; the tool copies itself over. Watch it with `ssh -t user@server tmux -u attach -t ta-<run>`.

## License

MIT
