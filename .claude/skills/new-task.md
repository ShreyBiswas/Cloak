Start a new task by creating a worktree branched off `shrey`.

Usage: /new-task <task-name>

Steps:
1. Ensure `shrey` branch is up to date: `git fetch origin && git checkout shrey && git pull`
2. Create branch and worktree:
   ```bash
   git worktree add ../Cloak-<task-name> shrey/<task-name>
   ```
3. Confirm the worktree is ready and state which directory you're working in
4. Proceed with the task in that worktree directory

Do this proactively at the start of any non-trivial task without waiting to be asked.
