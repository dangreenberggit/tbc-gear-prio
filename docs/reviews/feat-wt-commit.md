# Pre-merge review — feat/wt-commit

Range: `dev...feat/wt-commit`, which is `c8315ed8` (adds `pnpm wt:commit`)
and `431719f5` (review fixes). Files: `scripts/worktree_pair.py`,
`scripts/check_worktree_pair.py`, `package.json`,
`docs/agents/paired-worktrees.md`.

What the branch is for: the owner said "i agree to worktree commits"
(2026-11-27), so that agents can commit in the main half of a pair. The
sandbox keeps the main repo's `.git/worktrees` read-only, and Claude Code's
docs say a call with `git -C` or `cd` always stays sandboxed
(https://code.claude.com/docs/en/sandboxing.md). So the owner added
`"pnpm wt:commit *"` to `sandbox.excludedCommands` in their user settings.
The session tested this before the command existed: `git -C <pair> commit`
failed with `Unable to create '.../.git/worktrees/sbx-commit-test/index.lock':
Read-only file system`.

After review, the session told the owner that commits and their pre-commit
checks would run outside the sandbox, and that agents can edit those checks.
The owner answered "keep it sounds good" (2026-11-29). These quotes are
relayed by the session that ran this review.

## Reviews

- Adversarial review: a fresh Opus `general-task` with the diff and the ask.
  Each finding was proven in throwaway temp repos.
- Fix check: a second fresh Opus `general-task` ran the new tests against
  `c8315ed8`'s `worktree_pair.py` (they fail) and against `431719f5`'s (they
  pass), and re-ran the `-F` case directly on the old code.

## Check output

```
node --version; TBC_VERIFY_WITHOUT_FORK=1 pnpm verify
v22.23.2
... worktree_pair.py checks ok (34 checks) ... rc=0
```

The fork gates and the layout gate skipped, because the branch checkout has
no `vendor/tbc-new-fork`. The branch does not touch the fork.

Fix check, before (431719f5 tests on c8315ed8 code):

```
FAIL check_commit_refuses_a_pair_that_points_elsewhere
    the pair folder is a symlink: must be refused, got rc=0
    the pair folder is a symlink: the commit landed in the other repo
    the pair's .git file names another git folder: must be refused, got rc=0
FAIL check_commit_allows_only_listed_flags
FAIL check_commit_cli_keeps_git_flags_for_git
```

On the old code, `commit_in_pair(main, "p1", ["-F", <file outside the pair>])`
returned 0 and committed `TOP-SECRET-LINE from outside the pair` as the
message. After: all three tests pass, and the same call is refused with
`argument '-F' is not allowed`.

## Findings

- **A1.** A pair folder swapped for a symlink, or a pair `.git` file pointing
  at another git folder, made the commit land in another repo
  (`is_listed` compares strings only).
- **A2.** `-F`, `-t` and `--pathspec-from-file` let the unsandboxed commit
  read files the sandbox hides.
- **A3.** The pair's own `.githooks/pre-commit` and its lint-staged config
  run outside the sandbox. `core.hooksPath` is the relative `.githooks`, and
  agents can write the pair. Shown on the fixed code.
- **A4.** A race: swapping the folder between the check and the git call
  landed one commit in 10 tries in another repo.
- **A5.** `pnpm wt:commit *` runs the `package.json` and script in the
  current folder, which agents can write. The same is true of the existing
  `pnpm wt:pair *`, `pnpm wt:unpair *` and `pnpm dev *` exclusions. Worked
  out from the config; not run.
- **D1.** One doc sentence was ambiguous ("runs outside the sandbox, which
  keeps `.git/worktrees` read-only").

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                      |
| --- | ----------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| A1  | Adversarial | fixed       | `431719f5`, `check_commit_refuses_a_pair_that_points_elsewhere`; fails before, passes after (fix check above).                                                     |
| A2  | Adversarial | fixed       | `431719f5`, allow list in `commit_args_problem`; `check_commit_allows_only_listed_flags` plus the direct `-F` run (fix check above).                               |
| A3  | Adversarial | wontfix     | The owner accepted that pair commits and their checks run outside the sandbox ("keep it sounds good", 2026-11-29). The sandbox here guards against agent mistakes. |
| A4  | Adversarial | wontfix     | Needs a deliberate background loop, so it is the same misbehaving-agent risk the owner accepted for A3.                                                            |
| A5  | Adversarial | wontfix     | Same risk class as A3, and already true of the existing exclusions. Narrowing it means changing the owner's sandbox settings, which is the owner's call.           |
| D1  | Standards   | fixed       | `431719f5`: "The sandbox keeps `.git/worktrees` read-only, so `git -C <pair> commit` fails on its `index.lock`; only this exact form runs outside it."             |

## Notes

- The real run outside the sandbox can only be tested once `wt:commit` is
  on `dev`, because an excluded command runs from the main checkout. The
  session will test it in a throwaway pair after the merge.
- A missing `git` binary gives a traceback rather than a refusal. Minor.
