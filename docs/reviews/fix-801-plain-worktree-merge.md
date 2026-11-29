# Pre-merge review — fix/801-plain-worktree-merge

Reviewed range: `c3936f63..d4a111ac` (adversarial axis), then
`d4a111ac..bd0a93ef` (fixes for this review and the cold reads; checked
below under `## Fix check`). The last commit on the branch adds only this
file and the closes of tickets 801 and 802.

The branch answers tickets 801 (merge-to-dev's verify fails in a plain
worktree) and 802 (pnpm install fails in the agent sandbox). The session
that dispatched the work asked for `pre-merge-review` because `scripts/`
is gate code, and for `instruction-review` on the doc text.

Dispatch: one adversarial reviewer (`general-task`, Opus), told to find a
way for a change that needs the fork to pass verify without it. The
domain (SME) axis does not apply: the diff changes verify, a git hook and
agent docs, with no game-domain content. Full report:
`.scratch/agent-reports/2026-11-29-general-task-801-adversarial-review.md`
in the T3 worktree that ran the review (gitignored).

## What changed

- `scripts/verify_fork_guard.mjs`, `scripts/run_verify.mjs`: without the
  fork, verify lists the branch's change against `refs/heads/dev`
  (committed, uncommitted and untracked non-empty files, renames split).
  When every path is fork-free (`needsFork`: Markdown outside
  `docs/fork-provenance/`, or anything under `.claude/`, `.agents/`,
  `.scratch/`), it runs and lets the fork gates skip. Otherwise it refuses
  and lists the files. A new setup guard names `pnpm install` and the two
  vendor restores before any step runs. The opt-out and CI stay exempt.
- `.githooks/pre-commit`: refuses a commit with no
  `node_modules/.modules.yaml` and names `pnpm install --frozen-lockfile`.
  This was the lint-staged "prettier ENOENT" on the owner's merge.
- Docs: `docs/agents/paired-worktrees.md` (plain-worktree setup, the
  fork-free rule, how to move work to a pair), `known-traps.md`,
  `parallel-phase-project.md`, `workflow.md` (CI also restores atlasloot),
  and the `merge_to_dev.py` docstring.

## Adversarial

No way found to pass a fork-needing change: docs/fork-provenance edits,
code renamed to `.md`, deleted code, uncommitted or staged code, code in a
merge commit, an empty change and a missing local dev were all refused in
a throwaway clone. Docs-only, detached HEAD and dev-merged-in branches
passed. No fork gate reads a `.md` outside docs/fork-provenance or
anything under `.claude/`, `.agents/`, `.scratch/` (grep of fork-gate
users and fork-gated suites). The verify cache is off whenever the fork is
absent, so nothing is stamped.

- **A1.** `scripts/run_verify.mjs`: `--no-renames` holds the rename case
  and no test held it. Removing it let `scripts/check_ep_presets.py`
  renamed to `docs/check_ep_presets.md` pass without the fork, with all
  tests green.
- **A2.** `scripts/run_verify.mjs`: the filter that keeps only regular,
  non-empty untracked files was untested. The sandbox puts 16 empty
  character-device stubs (`.bashrc`, `.mcp.json`, …) in the worktree, so
  every sandboxed fork-less run depends on it.
- **A3.** `docs/agents/paired-worktrees.md`: "Until then `pnpm verify`
  refuses and names each command still to run" is wrong for install:
  pnpm 12.16.1 installs `node_modules` on any `pnpm run` before the script
  starts, so only the restores are ever named through `pnpm verify`.
- **A4.** `scripts/verify_fork_guard.mjs`: a fork-less checkout whose HEAD
  is dev, or already merged into it, is refused ("no change against dev");
  a stale local dev could list files the branch never changed
  (hypothesis, untested). All fail closed.
- **A5.** `scripts/verify_fork_guard.test.mjs`: no integration test covered
  an uncommitted edit to a tracked file; the old "fork is absent" driver
  test now covers only the "could not list" path.

## Cold reads (instruction-review check 1)

- **C1.** paired-worktrees intro: "move the work to a pair" gave no steps,
  and missed that the plain worktree must detach first (a branch checked
  out in another folder cannot be used). "Work that never reads the fork"
  and the `needsFork` list were two different tests.
- **C2.** verify's refusal text: "Tab or fork work … otherwise" left a
  `scripts/` change unclear, and nothing said the opt-out keeps the setup
  check.
- **C3.** known-traps: "the branch changes no file that needs it" did not
  say where the list is.

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                                           |
| --- | ----------- | ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1  | Adversarial | fixed       | test "counts a code file renamed to Markdown as a change to the code file" (bd0a93ef); fails with `--no-renames` removed                                                                |
| A2  | Adversarial | fixed       | test "ignores empty untracked files, like the sandbox's dotfile stubs" (bd0a93ef); fails with the filter replaced by `return true`                                                      |
| A3  | Adversarial | fixed       | paired-worktrees now says pnpm installs by itself before `pnpm verify` and the commit hook names the install (bd0a93ef)                                                                 |
| A4  | Adversarial | wontfix     | each case fails closed with a message naming the cause; a branch with no change has nothing to verify or merge                                                                          |
| A5  | Adversarial | fixed       | test "counts an uncommitted edit to a tracked code file as part of the change" (bd0a93ef); fails when the diff compares against HEAD                                                    |
| C1  | Cold read   | fixed       | paired-worktrees: one file-list test, and commit → `git switch --detach` → `wt:pair <branch> --fork-detached` (2a7f4b02)                                                                |
| C2  | Cold read   | fixed       | refusal names the detach and pair steps and says the opt-out keeps the setup check; test "says how to move the branch to a pair, and that the opt-out keeps the setup check" (2a7f4b02) |
| C3  | Cold read   | fixed       | known-traps points to paired-worktrees for the list (2a7f4b02)                                                                                                                          |

## Fix check

A fresh `general-task` agent ran each new test in a throwaway clone at
bd0a93ef, against the guarded code broken and then restored
(`pnpm exec vitest run scripts/verify_fork_guard.test.mjs`, node v22.23.2).
Baseline: `Tests 37 passed (37)`, rc=0.

| Case                                           | Broken code                                              | Restored               |
| ---------------------------------------------- | -------------------------------------------------------- | ---------------------- |
| C2 test, `verify_fork_guard.mjs` from d4a111ac | only that test fails; `1 failed \| 36 passed (37)`, rc=1 | `37 passed (37)`, rc=0 |
| A1 test, `"--no-renames", ` removed            | only that test fails; `1 failed \| 36 passed (37)`, rc=1 | `37 passed (37)`, rc=0 |
| A2 test, size check made `return true;`        | only that test fails; `1 failed \| 36 passed (37)`, rc=1 | `37 passed (37)`, rc=0 |
| A5 test, diff against `base, "HEAD"`           | only that test fails; `1 failed \| 36 passed (37)`, rc=1 | `37 passed (37)`, rc=0 |

Then `pnpm exec vitest run scripts/`: `Tests 188 passed | 1 skipped (189)`,
rc=0 (the skip is in `scripts/tab-harness/outside-requests.test.mjs`, there
before this branch). `python3 scripts/check_main_folder_guard.py`:
`main-folder guard checks ok (12 checks)`, rc=0. The hook check was red
first at 9201fee6's test (`1 of 12 checks failed`, rc=1).

## Instruction review

Full path (new rule in verify, new doc text).

- **Check 1, cold reads:** four readers (paired-worktrees intro, verify
  refusal text, parallel-phase isolation, known-traps). Findings C1-C3
  above, all fixed. Notes: "No script needs an edit" read like a ban
  (reworded to "with no change to the gates"); `.mdx` is not named
  (counts as needing the fork, which fails closed).
- **Check 2, other files:** agree — `docs/workflow.md` (merge and CI
  steps), `docs/agents/upstream-catch-up.md`, the parallel-phase agnostic
  adapter, `docs/agents/parallel-phase-project.md` (Isolation now points to
  paired-worktrees), `scripts/merge_to_dev.py` (named form runs gates in
  the branch's worktree), `.githooks/pre-merge-commit` (sources only the
  main-folder guard), `.github/workflows/verify.yml` (install, both
  restores, verify: satisfies the setup guard). `AGENTS.md:73-74` ("No
  fork here: as a worker in a checkout with no `vendor/tbc-new-fork`, stop
  and report it") is scoped to fork edits; in the new-text trial below the
  agent paused on it and went on as the session. Left unchanged: changing
  AGENTS.md needs the owner's approval of the exact text.
- **Check 3, trial run:** same job for two fresh `general-task` agents in
  throwaway clones: add a `.scratch/carry-forward/notes/` file in a plain
  worktree, commit, and run `pnpm merge-to-dev --check-only docs-trial`
  from the clone's main folder.
  - Old text (dev at c3936f63): check-only rc=0 only with
    `TBC_VERIFY_WITHOUT_FORK=1`, which old paired-worktrees.md:12-14 told
    it to set; it guessed that it needed `pnpm install` before committing.
  - New text (dev at 2a7f4b02): no environment variables; install and
    both restores taken from paired-worktrees.md:25-27; check-only rc=0,
    verify printed "changes no file that needs it" (1508 ran, 39 skipped).
  - Pass: the new run shows the intended behaviour and the old run does
    not. The bd0a93ef doc change (A3) is one sentence about install,
    checked by A3's evidence, not a new trial.
- **Rubric pass:** no negation-only rules, no completion-free steps, no
  duplicated list (the fork-free list lives in `needsFork`; the docs name
  it and point there).

## Checks

- `pnpm verify` in the pair `tbc-wt/fix801` (fork present) at d4a111ac:
  `gates: 1545 ran, 0 skipped`, rc=0; at bd0a93ef: `gates: 1549 ran, 0
skipped`, rc=0.
- Fork-less end to end, in a throwaway clone with dev at d4a111ac and a
  docs-only branch in a plain worktree: commit before install refused
  (rc=1, names the install); verify before setup refused (names both
  restores); after install and restores, commit rc=0, verify rc=0 with
  "changes no file that needs it" (`gates: 1507 ran, 39 skipped`), and
  `pnpm merge-to-dev --check-only docs-probe` rc=0, `check-only: ok (not
merging)`.
- The real T3 worktree before setup, at d4a111ac: verify rc=1 with both
  refusals, the fork one listing the branch's 7 files that need the fork.
- `pnpm merge-to-dev --check-only fix/801-plain-worktree-merge` from the
  main folder, with the branch in a fresh pair at f4534dcb (the commit
  that added this file; the amend after it changes only this entry):
  `gates: 1549 ran, 0 skipped`, `merge-ready: ok` from the branch's copy
  and from dev's copy, `check-only: ok (not merging)`, rc=0. Both copies
  list ticket 731 (open) as possibly relevant, because it names
  `docs/workflow.md` and `scripts/merge_to_dev.py`; this branch changes
  one line in the first and a docstring in the second. 731 is about
  exempting tooling files from the product review and stays open.

## Notes

- Only a comment keeps `needsFork` in line with what the fork gates read;
  a new fork gate reading a `.md` outside docs/fork-provenance would need
  the list updated.
- Every fork-less run prints "cache off -- could not compute the inputs
  key" and runs in full; the key needs the fork.
- In the named merge form, a setup refusal comes after dev was merged into
  the branch (the merge-to-dev order is unchanged).
- Code-only work in a plain worktree (for example `packages/core`) used to
  be told to use the opt-out; the refusal now points it to a pair. The
  opt-out still works.
