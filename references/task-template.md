# Task template

Write one file per worker. It holds only the task. Do not mention tmux, the coordinator tool or other workers' windows.

```markdown
# <task title>

## Goal
<what must be true when done, in one or two sentences>

## Inputs
- <files, references, data the worker reads>

## You may edit
- <files or directories owned by this worker only>

## Shared interfaces
- <file this worker publishes for others, or reads from others, with its format>

## Checks
- <commands or inspections that prove the result>

## When you stop
- If you need a decision, or something owned by another part of the job, stop and state exactly what you need and why. Do not poll or wait.
- When finished, write the report to <report path> and end your reply with the line `TASK DONE: <report path>`.
```
