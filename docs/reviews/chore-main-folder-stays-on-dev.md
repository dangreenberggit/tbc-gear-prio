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

# Pre-merge review

Range: `git diff 6cd3b42a...HEAD`, reviewed at `38ae2e7a`, fixed through
`24e30ad2`. The request: sessions moved the shared main folder off `dev`
twice on 2026-11-28, and the owner answered "sure add the guard and step 1
text i guess" (quoted in the review brief). Product files, from
`python scripts/check_merge_ready.py --product-files`:
`.githooks/main-folder-guard.sh`, `.githooks/pre-commit`,
`.githooks/pre-merge-commit`, `package.json`,
`scripts/check_main_folder_guard.py`, `scripts/merge_to_dev.py`, and, after
the fixes, `scripts/check_merge_to_dev.py`. The doc changes
(`docs/workflow.md`, `docs/agents/paired-worktrees.md`) are agent tooling
and get their own `instruction-review`; this review reads them only to
check the code against them.

## Adversarial

**A1. A tag named `dev` locked the main folder.** At `38ae2e7a`,
`.githooks/main-folder-guard.sh:11` read the branch with
`git symbolic-ref --short HEAD`. With a tag `dev` that prints `heads/dev`,
so the guard refused every commit in the main folder on `dev`, including
`pnpm merge-to-dev`'s own final merge. That breaks what
`check_a_tag_named_dev_does_not_change_what_is_merged` in
`scripts/check_merge_to_dev.py` (finding R2-2) promises; that check passes
only because its scratch repo turns hooks off. Evidence: in a temp repo,
`git symbolic-ref --short HEAD` printed `dev`, then `heads/dev` after
`git tag dev`. The new check `check_tag_named_dev_does_not_lock_the_main_folder`
against the old hooks printed `FAIL: commit in the main folder on dev with
a tag named dev: want rc 0, got 1; stderr='Refusing to commit: the main
folder stays on dev, and it is on heads/dev. ...'`, and the same refusal
for the merge with `TBC_ALLOW_DEV_MERGE=1`. Fix (`0e275ec6`): read the
branch with `git branch --show-current`.

**A2. A branch made before the guard has no guard.** The main folder's
`core.hooksPath` is the relative `.githooks`
(`git -C /home/daniel/Code/lulz/tbc-gear-prio config --get core.hooksPath`),
so git runs the hooks of whatever branch is checked out. A branch cut
before `c01baad9` has only `pre-commit` and `pre-push` there, and nothing
refuses. Evidence: a temp-repo probe with the relative hooks path, hooks
from `6cd3b42a` on `feat/old` and from `38ae2e7a` on `feat/new`. In the main
folder on `feat/new`, a commit and a clean merge each gave rc 1, "Refusing
to commit: the main folder stays on dev, and it is on feat/new." On
`feat/old`, both gave rc 0, and `.githooks` held `pre-commit pre-push`.
Exposure on 2026-11-29 (a `git merge-base --is-ancestor c01baad9` loop over
`git for-each-ref`): 20 local branches lack the guard; 12 of them are
checked out in no worktree, and none of those 12 is unmerged into `dev`.
36 remote branches are unmerged and lack it: 35 on the parked `windows`
remote and `origin/fix/sync-dir-awareness`.

## Domain

No findings. The branch touches no game, WCL or wowsims facts.

## Standards + Spec

**P1. Two more merge-to-dev messages sent the folder off `dev`.** The brief
changed two messages in `scripts/merge_to_dev.py` so they stop telling the
reader to check out a branch in the main folder. Two of the same kind
stayed, both in the no-branch form. At `38ae2e7a`, `:527` (a run with no
branch from a folder on `dev` or `main`) said "check out a feature/phase
branch, or name one: pnpm merge-to-dev <branch>". `:609` (after a failed
final merge) said "Fix up, or: git merge --abort && git checkout <branch>".
Step 1 now says the main folder stays on `dev` and to merge from it with
`pnpm merge-to-dev <branch>` (`docs/workflow.md:29-35`). Evidence: the new
checks against the old messages printed `FAIL: no-branch run on dev tells
the folder to check out a branch: "FAIL: refuse to merge from 'dev' — check
out a feature/phase branch, or name one: pnpm merge-to-dev <branch>"` and
`FAIL: after a conflict, the advice checks feat/c out again:
"...Fix up, or: git merge --abort && git checkout feat/c"`. Fix
(`ecd4f206`): "refuse to merge from 'dev' — name the branch to merge: pnpm
merge-to-dev <branch>" and "Fix up, or run git merge --abort; either way,
stay on dev." (The commit after the review file dropped an "and commit"
that `ecd4f206` had added: a plain commit of a merge on `dev` is refused
without `TBC_ALLOW_DEV_MERGE=1`, the hand step ticket 175 objects to.)

**S1. The guard test miscounted failed checks.** `main()` in
`scripts/check_main_folder_guard.py` printed the number of failure lines as
the number of failed checks. Evidence: with A1's check red, one check
failed with two lines and it printed `main-folder guard: 2 of 11 checks
failed`. Fix (`24e30ad2`): count checks with any failure; the same run now
prints `main-folder guard: 1 of 11 checks failed` (rc 1), and
`main-folder guard checks ok (11 checks)` (rc 0) against the fixed hooks.

Unasked additions: none in code. `package.json` adds
`main-folder-guard:check` to `verify:steps`, which runs the guard's test in
`pnpm verify`.

## Fix checks

A fresh agent copied the old code with the new tests into a temp folder and
ran them, then ran the checks at `ecd4f206`. It was `discrete-task` on
Sonnet, because the `glm-flash-task` spawn failed with "401 API key
expired". Full output, gitignored, in this worktree:
`.scratch/agent-reports/2026-11-29-discrete-task-fix-red-green.md`.

- Old hooks (`38ae2e7a`) with the new guard test: rc 1, both failure lines
  from `check_tag_named_dev_does_not_lock_the_main_folder`.
- Old messages (`0e275ec6`) with the new merge-to-dev checks: rc 1, the
  two P1 failure lines, one from each new check.
- At `ecd4f206`: every command in § Checks below passed, apart from
  `pnpm verify`; `git status` showed no modified tracked file.

S1 changed only the test's summary line after that run; its before and
after capture is under S1.

## Checks

All run in this worktree; `node --version` printed `v22.23.2` with each
pnpm command.

| Command                                                                                | Printed                                                                                                                                    | rc  |
| -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ | --- |
| `python scripts/check_main_folder_guard.py` (at `24e30ad2`)                            | `main-folder guard checks ok (11 checks)`                                                                                                  | 0   |
| `python scripts/check_merge_to_dev.py` (at `ecd4f206`, again after the wording change) | `merge_to_dev.py checks ok (30 checks)`                                                                                                    | 0   |
| `python scripts/check_merge_ready.py --self-test`                                      | `check_merge_ready.py pure logic ok (45 checks)`                                                                                           | 0   |
| `python scripts/check_gate_git_env.py`                                                 | `gate git-env checks ok (4 checks)`                                                                                                        | 0   |
| `node --version; pnpm pointers:check`                                                  | `pointers: 274 checked, 0 dead, 0 style; ...`                                                                                              | 0   |
| `node --version; pnpm pointers:selftest` (at `38ae2e7a`)                               | `self-test ok (49 tests)`                                                                                                                  | 0   |
| `node --version; pnpm format:check`                                                    | `All matched files use Prettier code style!`                                                                                               | 0   |
| `node --version; pnpm verify`                                                          | `verify: refused -- vendor/tbc-new-fork is absent, so every fork gate would skip and verify would pass without checking the Upgrades tab.` | 1   |

`pnpm verify` refuses only because this checkout has no fork. It was not
worked around, and `TBC_VERIFY_WITHOUT_FORK` was not set.

## Notes

- The guard checks commits only. Checking out a branch, a fast-forward
  merge, a rebase's own picks and `git rebase --continue` are not refused.
  A probe in the main folder on `feat/x` gave rc 0 for a fast-forward
  merge, and rc 0 for `rebase --continue` of `feat/x` (git's sequencer
  commits with `-n`). Another session's `git commit` in that state is
  refused (`check_rebasing_a_branch_in_main_folder_is_refused`).
- `git rev-parse --path-format` needs git 2.31; on an older git the guard
  fails open. This machine has `git version 2.34.1`.
- The no-branch form ends with `git checkout dev`, which fails ("checkout
  dev failed") from a linked worktree while the main folder holds `dev`. So
  that form can merge only from a main folder that is off `dev`. This was
  so before the branch.
- The two messages the brief changed (`named_mode_problem` and the "check it
  out in a worktree or pair of its own" refusal) have no wording tests.
- `.githooks/pre-commit` reads its own branch with
  `git symbolic-ref --short HEAD`, so a tag named `main` or `dev` makes its
  main and dev checks fail open. This was so before the branch.
- `check_merge_to_dev.py` runs with hooks off, so no automated test runs
  `pnpm merge-to-dev` with the guard active. § Live tests' older-route run
  did.
- The main folder's fork clone has no `core.hooksPath`
  (`git -C /home/daniel/Code/lulz/tbc-gear-prio/vendor/tbc-new-fork config
--get core.hooksPath` printed nothing, rc 1), so the guard does not apply
  there.
- For the instruction-review of `docs/agents/paired-worktrees.md`: the
  claim that real merges have used the older route since 2026-11-19 cites
  `d421134f`. That commit is dated 2026-11-19 19:18 and follows `72696a39`
  "Merge branch 'dev' into chore/344-pr-prep". An earlier merge, `c0b41049`
  on 2026-11-18, used a form not checked here.
- `python scripts/check_merge_ready.py` warns that 6 open tickets name a
  changed file. Two touch this branch's ground. Ticket 796's first bullet
  is the older route failing at step 4's `git checkout dev`; the rewritten
  route uses the named form from the main folder on `dev`, which § Live
  tests ran (rc 0). Its second bullet (`pnpm wt:unpair` and hand-made pairs)
  was not checked, so the ticket stays open here. Ticket 175 (no way to
  finish a conflicted no-branch merge) is unchanged by P1's wording.

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                                                                                                                                                                                                                                  |
| --- | ----------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| A1  | Adversarial | fixed       | `check_tag_named_dev_does_not_lock_the_main_folder`, red on the old hooks, green at `0e275ec6`                                                                                                                                                                                                                                                                                 |
| A2  | Adversarial | wontfix     | The gap comes from the relative hooks path, which this branch did not choose. A branch held by a worktree cannot be checked out in the main folder, none of the 12 local branches that no worktree holds is unmerged, and every branch cut from dev after the merge carries the guard. Closing it would move hooks out of the tree for every checkout, which nobody asked for. |
| P1  | Spec        | fixed       | `check_no_branch_run_on_dev_names_the_branch_form` and `check_no_branch_conflict_does_not_send_the_folder_back`, red on the old messages, green at `ecd4f206`                                                                                                                                                                                                                  |
| S1  | Standards   | fixed       | Summary line before and after under S1 (`24e30ad2`)                                                                                                                                                                                                                                                                                                                            |
