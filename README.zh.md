# tmux-agent-team

[English](README.md)

**TL;DR** 用 tmux 管理多个 agent。每个 Claude Code 或 Codex agent 在独立的 tmux 窗口里工作，各自有独立上下文。主 agent 分发任务、收取汇报，你可以随时查看、中断或指导任何一个 agent。全部使用官方命令行工具和你现有的登录与订阅。

## 为什么

多数多 agent 系统把子 agent 当作看不见的函数调用：交进去一个任务，拿回一段总结。工作过程看不到，子 agent 返回后就消失，agent 本身通常也是在模型 API 上重新搭的，与模型训练时所处的产品环境不同。

tmux-agent-team 的设计依据是大模型的工作原理。

1. **上下文聚焦**。上下文里无关内容越多，模型表现越差。每个 agent 只装自己的任务，上下文保持短而相关。
2. **分层压缩**。子 agent 把冗长的执行过程压缩成简短汇报，主 agent 在这些摘要上推理，整个系统能处理的工作量远超单个上下文窗口。
3. **上下文学习得以延续**。子 agent 完成第一个任务后继续存在，它见过的纠正、约定和代码都留在上下文里，后续工作在此基础上进行，不必从头开始。
4. **提问而不猜测**。信息缺失时，模型倾向于用看似合理的内容填补空白。子 agent 遇到这种情况就停下来提问，主 agent 根据已知信息回答，或从掌握该信息的子 agent 那里取得。
5. **阻断误差累积**。长时间自主运行时，小错误会逐步放大。每个 agent 都有实时窗口，你或主 agent 可以随时中断，及早纠正轨迹。
6. **像人一样操作多个窗口**。主 agent 操作每个 agent 的方式与人相同：看屏幕、打字、按键。你能在窗口里做的事，主 agent 都能做；任何时候你也可以直接接管任何一个窗口。

**实际层面**：不需要 API key，订阅之外不额外按 token 付费，不需要部署服务。agent 运行在 tmux 里，主会话重启后仍然存在。工具本身约 650 行 Python 标准库代码。

## 安装

需要 tmux 和 Python 3.9 以上。

```bash
git clone https://github.com/chingswy/tmux-agent-team ~/.agents/skills/tmux-agent-team   # Codex
mkdir -p ~/.claude/skills && ln -s ~/.agents/skills/tmux-agent-team ~/.claude/skills/tmux-agent-team   # Claude Code
```

然后直接对 agent 说，例如：“用 tmux-agent-team 让两个 codex 并行实现解析器和命令行。”

> [!WARNING]
> agent 默认关闭权限确认（Claude 使用 `--dangerously-skip-permissions`，Codex 使用 `--sandbox danger-full-access --ask-for-approval never`，并默认 `-m gpt-6.3-astra -c model_reasoning_effort=high`），可以不经询问直接执行命令、修改文件。请只在可以接受这一点的目录和机器上使用。如需关闭，从 `config.json` 中删除这些参数。

## 在服务器上运行 agent

任何命令加上 `--host user@server`（或 `ssh://user@server:2222`），agent 就在那台服务器的 tmux 里运行，直接操作服务器上的代码。服务器需要密钥登录、tmux、Python 3.9 以上，以及已登录的 agent 命令行；工具会自动把自己传过去。查看窗口：`ssh -t user@server tmux -u attach -t ta-<run>`。

## 许可证

MIT
