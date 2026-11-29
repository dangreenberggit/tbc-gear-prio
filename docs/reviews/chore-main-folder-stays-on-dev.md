# Review: chore/main-folder-stays-on-dev

Branch: `chore/main-folder-stays-on-dev`, off `dev` at `6cd3b42a`.

What it changes: `.githooks/pre-commit` and a new `.githooks/pre-merge-commit`
refuse a commit or merge commit in the main checkout on any branch but `dev`
(shared check in `.githooks/main-folder-guard.sh`, tested by
`scripts/check_main_folder_guard.py`, run by `pnpm verify`).
`docs/workflow.md` § The loop step 1 gets the owner-approved text, and
`docs/agents/paired-worktrees.md` § Land it on dev gets an older route that
keeps the main folder on `dev`.

## Live tests

**Hook guard, red then green.** `python scripts/check_main_folder_guard.py`
builds a throwaway repo per check with `core.hooksPath` set to this
checkout's `.githooks` and a stub `npx`. Before the hook change it printed
`main-folder guard: 4 of 10 checks failed` (rc 1): commit on `feat/x`,
commit on a detached HEAD, clean merge commit on `feat/x`, and commit
mid-rebase of `feat/x`, all in the main folder, were not refused. After the
change it printed `main-folder guard checks ok (10 checks)` (rc 0).

**Older route, 2026-11-29.** A temp repo built on `check_merge_to_dev.py`'s
`_Scratch` (this checkout's gate scripts), with this checkout's `.githooks`
active, a stub `npx`, and `scripts/check_layout_gate.py` replaced by a stub
returning 0, because the scratch fork has no tab source, harness or Chromium
and the real gate exits 2 there. Setup: the main folder's fork clone on
branch `upgrades` at F0, `dev`'s lock pinning F0; a pair `feat/tab` whose
fork worktree commits F1 and whose lock re-pins F1; then `dev` re-pins to F2,
a new fork commit on `upgrades`.

- `merge_to_dev.py feat/tab --no-verify` from the main folder: rc 1,
  "pins a new fork commit" (the refusal that sends you to the older route).
- Step 1, main folder's fork: `git merge --no-edit fork/tab`: rc 0, a merge
  commit M, not F1.
- Step 2, pair: `git merge dev`: rc 1, conflict in
  `data/wowsims-fork.lock.json` only; resolved keeping `dev`'s `commit` and
  both `_comment` sentences; `git commit --no-edit`: rc 0 (pre-commit ran,
  linked worktree, not refused).
- Step 3, pair's fork: `git merge --ff-only upgrades`: rc 0, HEAD is M.
  Lock `commit` set to M and committed in the pair. Not run:
  `pnpm sim-implemented-effects:generate`, `pnpm verify`.
- Step 4, main folder on `dev`: `merge_to_dev.py feat/tab --no-verify`:
  rc 0, `merged feat/tab -> dev`.
- After: the main folder is on `dev`, its HEAD reflog has no `checkout:`
  entry, `dev`'s lock names M (the main clone's HEAD), and `dev`'s tree
  equals `feat/tab`'s.

Script and full output (gitignored, in the worktree that ran them):
`.scratch/agent-reports/2026-11-29-older-route-test.py` and `.out`.
