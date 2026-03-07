Finish a task by merging its worktree branch back into `shrey` and cleaning up.

Usage: /finish-task <task-name>

Steps:
1. Run tests in the worktree: `cd ../Cloak-<task-name> && pytest tests/ -v`
2. If tests pass, merge into `shrey`:
   ```bash
   git checkout shrey
   git merge --no-ff shrey/<task-name> -m "feat: merge <task-name> into shrey"
   ```
3. Remove the worktree:
   ```bash
   git worktree remove ../Cloak-<task-name>
   git branch -d shrey/<task-name>
   ```
4. Confirm to Shrey that the feature is merged into `shrey`

NEVER merge into `main` as part of this skill — always stop at `shrey` and confirm with Shrey first.
