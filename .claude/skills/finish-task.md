Finish a task by merging its worktree branch back into `parth` and cleaning up.

Usage: /finish-task <task-name>

Steps:

1. Run tests in the worktree: `cd ../Cloak-<task-name> && pytest tests/ -v`
2. If tests pass, merge into `parth`:
   ```bash
   git checkout parth
   git merge --no-ff parth/<task-name> -m "feat: merge <task-name> into parth"
   ```
3. Remove the worktree:
   ```bash
   git worktree remove ../Cloak-<task-name>
   git branch -d parth/<task-name>
   ```
4. Confirm to Parth that the feature is merged into `parth`

NEVER merge into `main` as part of this skill — always stop at `parth` and confirm with Parth first.
