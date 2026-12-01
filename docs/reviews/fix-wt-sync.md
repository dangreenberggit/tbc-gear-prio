# Pre-merge review — fix/wt-sync

Range: `dev...fix/wt-sync` from `84bb63a0`: `a880de76` (adds
`pnpm wt:sync`), `75bf593b` (review fixes), and the commit that adds this
file (doc wording). Files: `scripts/worktree_pair.py`,
`scripts/check_worktree_pair.py`, `scripts/merge_to_dev.py`, `package.json`,
`docs/agents/paired-worktrees.md`.

What the branch is for: the sandbox keeps the main repo's `.git/worktrees`
read-only, so a sandboxed agent cannot run `git -C <pair> merge dev`, and
agents have been launching separate T3 sessions bound to the pair to do it.
The owner approved `pnpm wt:sync <pair>` on the pattern of `pnpm wt:commit`
("q2: sure", 2026-11-30, relayed by the orchestrating session). It runs
outside the sandbox only once the owner adds `"pnpm wt:sync *"` to
`sandbox.excludedCommands`; the orchestrating session hands the owner that
line.

The branch changes `scripts/` and `package.json`, which are not in
`TOOLING_PATHS` (`python scripts/check_merge_ready.py --product-files` lists
four files), so it gets this product review, as `fix-wt-commit-new-paths.md`
did, plus an `instruction-review` of the doc lines.

## What changed

- `sync_in_pair` refuses a bad name, a folder git has not registered as the
  pair, a pair whose folder or `.git` file points elsewhere (the guard is
  now `pair_main_half`, shared with `commit_in_pair`), a detached HEAD, a
  merge already in progress, and uncommitted or untracked files. Then it
  runs `git merge --no-edit refs/heads/dev` in the pair's main half and
  prints one line.
- On a conflict the merge is left in progress, not aborted. It prints git's
  `CONFLICT` lines and the next step: fix the files, then
  `pnpm wt:commit <name> -a --no-edit`. Aborting would leave the agent where
  it started, still needing a session outside the sandbox to merge; leaving
  it in progress lets the agent finish with commands it can already run.
- `commit_in_pair` refuses while a merge is in progress and
  `git diff --check` reports a `leftover conflict marker`.
- `sync` subcommand (argparse, the pair name only) and `"wt:sync"` in
  `package.json`.
- `merge_to_dev.py`'s "merge dev failed" message names `pnpm wt:sync` for a
  pair.
- `docs/agents/paired-worktrees.md` § Work in it documents the command and
  the settings line; § Land it on dev points its conflict note and older
  route step 2 at it.
- The fork half is left out: the fork clone's `.git/worktrees` is writable
  in the sandbox (`touch vendor/tbc-new-fork/.git/worktrees/.probe`
  succeeded, `touch .git/worktrees/.probe` gave `Read-only file system`,
  2026-11-30), so `git -C <pair>/vendor/tbc-new-fork merge --ff-only ...`
  already runs there.

## Reviews

- Adversarial: one fresh Opus `general-task` with the diff and the ask. It
  stood in for the sandbox with `chmod 555` on the temp worktree's git
  folder. Full report (gitignored, in the pair):
  `.scratch/agent-reports/2026-11-30-general-task-wt-sync-adversarial-review.md`.
- Fix check: a fresh Sonnet `discrete-task` ran `75bf593b`'s tests against
  `a880de76`'s code and against `75bf593b`'s.
- `instruction-review` of the doc lines: one cold reader (Opus
  `modest-task`, the worker role that reads this doc) on § Work in it and
  § Land it on dev, plus check 2 by the session. Results below.

## Check output

```
node --version; pnpm verify          (in the pair, at 45c5ea6b)
v22.23.2
... worktree_pair.py checks ok (39 checks) ... merge_to_dev.py checks ok (30 checks)
gates: 1549 ran, 0 skipped
rc=0
```

The first run at `45c5ea6b` failed in the fork suite, which this branch does
not touch: `ui/canonical_classes.test.ts` `beforeAll` "Hook timed out in
40000ms", with `getaddrinfo EAI_AGAIN api.github.com`. The rerun at the same
fork pin passed (`Test Files 378 passed (378)`). The W1 fix adds one check
(40); verify was rerun after it:

```
node --version; pnpm verify          (in the pair, at 54773d62)
v22.23.2
... worktree_pair.py checks ok (40 checks) ... merge_to_dev.py checks ok (30 checks)
fork tests check ok ... (Test Files  378 passed (378); Tests  3155 passed (3155))
gates: 1549 ran, 0 skipped
rc=0
```

Fix check, before (`75bf593b` tests on `a880de76` code):

```
FAIL: a conflict must keep git's CONFLICT line, which says what kind it is, got '[wt] merging dev (05883afc3) into feat/p1 conflicts in: same.txt\n[wt] the merge is left in progress; ...'
FAIL: a sync mid-merge must name the merge and the wt:commit command, got .../tbc-wt/p1 has uncommitted or untracked files (AA same.txt); commit them with `pnpm wt:commit` first
FAIL: concluding a merge with conflict markers left must be refused, got rc=0
FAIL: a refused conclusion must leave the merge in progress and HEAD unmoved
FAIL: wt:commit -a --no-edit must conclude the merge, got rc=1, parents [...]
FAIL: the concluded merge must hold the fixed file and leave the tree clean
rc=1
```

After, in the pair: `worktree_pair.py checks ok (39 checks)`, rc=0. Both
extracted copies also printed `FAIL: commit with no name ...
not a git repository`: `find_main` needs a git checkout, and a
`git archive` extract has none. That check is older than this branch and
passes in the checkout.

Live, in the pair before merge (sandboxed, so only the paths that write
nothing): `pnpm -C <pair> wt:sync wt-sync` refused the dirty tree, listing
the five files; on the clean tree it printed
`[wt] fix/wt-sync already contains dev (84bb63a00); nothing to merge`, rc=0;
`wt:sync wt-sync --no-ff` gave `unrecognized arguments: --no-ff`, rc=2.

## Findings

- **A1 (medium).** With two files conflicted and one fixed,
  `wt:commit p1 -a --no-edit` returned 0 and committed `<<<<<<< HEAD` into
  the other. A second `wt:sync` said only "uncommitted or untracked files
  (UU s.txt; UU t.txt)", not that a merge was in progress.
- **A2 (low).** For a conflicted binary file `git diff --check` prints
  nothing and `-a` commits the branch's side, dropping `dev`'s; the doc gave
  no way to take `dev`'s side (`git checkout --theirs` fails on `index.lock`
  in the sandbox; `git show :3:<path>` works).
- **A3 (low).** The conflict message listed file names only, dropping git's
  `CONFLICT (rename/rename)` and file/directory lines, so the agent could
  not tell what kind of conflict it had.
- **W1 (medium, found by `pnpm merge-ready` on this branch).** After
  `pnpm wt:commit wt-sync -m ... -- docs/reviews/fix-wt-sync.md`, the
  pre-commit prettier reflowed the file's tables. The commit and the folder
  got the new text, but the pair's index kept the old, so the file showed
  `MM`. `git restore --staged` failed with `index.lock: Read-only file
system`, and `wt:sync` would refuse the pair as dirty. Cause:
  `git commit -- <paths>` copies the paths into the index before the hook
  runs. This was already in `wt:commit`, and it blocks the commit-then-sync
  flow this branch documents.
- **I1 (minor, instruction-review check 1).** The cold reader flagged
  "which for a conflicted binary file is the pair's side" as unclear
  (branch or `:2:`?).

## Disposition

| ID  | Axis               | Disposition | Ticket / note                                                                                                                                                                                                            |
| --- | ------------------ | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| A1  | Adversarial        | fixed       | `75bf593b`: `commit_in_pair` refuses on a leftover marker; `sync_in_pair` refuses mid-merge naming `wt:commit -a --no-edit`. `check_sync_leaves_a_conflict_for_wt_commit`, fails before, passes after (fix check above). |
| A2  | Adversarial        | fixed       | `75bf593b`: doc sentence with `git -C <pair> show :3:<path> > <pair>/<path>`. Doc only; the reviewer showed the command works with a read-only git folder.                                                               |
| A3  | Adversarial        | fixed       | `75bf593b`: prints git's `CONFLICT` lines. `check_sync_leaves_a_conflict_for_wt_commit` asserts `CONFLICT (add/add)`; fails before, passes after.                                                                        |
| W1  | merge-ready        | fixed       | `commit_in_pair` resets the named paths to HEAD after a commit with paths. `check_commit_leaves_no_stale_index_after_a_hook_rewrite`: before, `FAIL: ... got status 'MM new.txt'`, rc=1; after, `checks ok (40 checks)`. |
| I1  | Instruction review | fixed       | This file's commit: "the branch's side (`:2:`); to take `dev`'s (`:3:`)".                                                                                                                                                |

## Instruction review

Check 1 (cold read): for every changed sentence the reader did what was
meant. It would run `pnpm wt:sync foo` as the whole call; on a conflict fix
the files, keep `dev`'s lock `commit` and both `_comment` sentences, and run
`pnpm wt:commit foo -a --no-edit`, rerunning after a marker refusal; for a
binary file use `show :3:`; if it cannot resolve, stop and report with the
pair left mid-merge; if `wt:sync` itself fails read-only, stop and report
that the owner must add the settings line, and not edit settings. It flagged
I1 in changed text. Its other unclear sentences are in text this branch did
not change; the one that touches `wt:sync` is under Notes.

Check 2 (files the change names or hands to):

| File                                                        | Result                                                                                                   |
| ----------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| `scripts/worktree_pair.py` `COMMIT_SWITCHES`                | agrees: `-a` and `--no-edit` are allowed, so `wt:commit <name> -a --no-edit` passes the allow list       |
| `~/.claude_router/settings.json` `sandbox.excludedCommands` | agrees: holds `pnpm wt:commit *`, not yet `pnpm wt:sync *`; the doc says it runs outside only once added |
| `.githooks/pre-merge-commit`, `main-folder-guard.sh`        | agrees: refuses only in the main folder; linked worktrees pass                                           |
| `scripts/merge_to_dev.py` (merge-dev failure message)       | agrees: names `pnpm wt:sync <pair name>` for a pair, the raw git command elsewhere                       |
| `docs/workflow.md` § The loop, step 1                       | agrees                                                                                                   |
| `AGENTS.md` § Spawning (`node --version` in the same call)  | clash, older than this branch: see Notes                                                                 |

Check 3 (trial run): run 2026-12-01 and passed; the record is in
`docs/reviews/chore-wt-sync-doc.md` § Check 3. The plan as written before: `pnpm wt:sync` runs from
the main checkout's `package.json` and outside the sandbox only after the
merge and the owner's settings line, as with `wt:commit`
(`feat-wt-commit.md` § Notes). Trial to run then: a throwaway pair whose
branch and `dev` both change the same line of one file. A fresh worker gets
"bring dev into the pair" with dev's old `paired-worktrees.md`, then with
the new one. The old text should lead to `git -C <pair> merge dev` and a
`Read-only file system` error (or a helper session); the new text to
`pnpm wt:sync`, a fix, and `pnpm wt:commit <name> -a --no-edit`, ending with
a clean pair whose HEAD has `dev` as a parent.

## Notes

- **`node --version` prefix against the plain-text call.** `AGENTS.md`
  § Spawning has a workhorse run `node --version` in the same shell command
  as each `pnpm` command; `paired-worktrees.md` says to send `wt:commit`,
  `wt:unpair` and now `wt:sync` as the whole call with no `; echo`. A
  workhorse that obeys the first breaks the sandbox exclusion. This existed
  before for `wt:commit` and `wt:unpair`; the fix is an `AGENTS.md` edit,
  which waits for the owner's approval.
- A pre-merge-commit hook that refuses leaves `MERGE_HEAD` set; `wt:sync`
  then prints git's output and the same `wt:commit -a --no-edit` step
  (reviewer's `exp.py hook`; no test of its own).
- A file/directory conflict leaves `x~HEAD` on disk, which `-a` does not
  pick up but which blocks a later `wt:sync` as untracked until removed.
- The merge subject reads "Merge branch 'refs/heads/dev' into ...", as
  `merge_to_dev.py`'s own merge of dev does.
