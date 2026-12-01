# Review: chore/wt-sync-doc

Instruction review (`instruction-review` skill) of two sentences in
`docs/agents/paired-worktrees.md` § Work in it, "Merge `dev` in.". The
branch changes only agent tooling (`TOOLING_PATHS` in
`scripts/check_merge_ready.py`), so this review stands in for the product
review (`docs/workflow.md` § The loop, step 4). It also records the trial
run that `docs/reviews/fix-wt-sync.md` § Instruction review, check 3 left
open.

## The change

Both edits come from the trial below.

1. Old: "... in the pair's main half (a fast-forward when the branch has no
   commits of its own) and prints one line." New: the sentence ends after
   "of its own)". On a conflict `wt:sync` printed git's `CONFLICT` line, a
   `[wt]` line and pnpm's `ELIFECYCLE` line, so "one line" was wrong.
2. Old: "It runs outside the sandbox only once `"pnpm wt:sync *"` is in
   `sandbox.excludedCommands` ..., which the owner adds; until then it fails
   inside it as `git merge` does." New: "It leaves the sandbox through the
   `"pnpm wt:sync *"` entry in `sandbox.excludedCommands` of
   `~/.claude_router/settings.json` (added 2026-12-01)." The owner added the
   entry; the trial reader had to grep the settings file to learn that.

## Check 1: cold reader

The trial worker below read § Work in it with no other briefing on
`wt:sync`. It ran the steps as meant and reported the two sentences above
as its only wrong or stale text.

## Check 2: other files

| File                                                        | Result                                                                                                          |
| ----------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| `~/.claude_router/settings.json` `sandbox.excludedCommands` | agrees: lists `"pnpm wt:sync *"` (parsed with `python3 -c "import json; ..."`, 2026-12-01)                      |
| `docs/agents/paired-worktrees.md` § Remove it (line ~287)   | agrees: same "(added <date>)" form for `wt:unpair`                                                              |
| `scripts/check_worktree_pair.py` around line 1139           | agrees: tests that `wt:commit -a` refuses to conclude a merge with conflict markers left (the trial skipped it) |

## Check 3: trial run

Setup, from the main checkout: `pnpm wt:pair trial-sync
trial/wt-sync-conflict -b --base 9086bae8 --fork-detached`, then changed
"same" to "SAME" in `AGENTS.md` line 103 and committed it with
`pnpm wt:commit trial-sync -m "..." -- AGENTS.md` (`a643ee97`). `dev`
(`1f1ed13b`) changed the next line, so the two sides clash.

A fresh Opus worker (`general-task`; a `modest-task` first returned
`NEEDS_JUDGMENT` because its type may not commit) got "bring dev into the
pair, keeping what each side meant, the way `paired-worktrees.md` says". It
ran:

- `pnpm wt:sync trial-sync`: rc 1, `CONFLICT (content): Merge conflict in
AGENTS.md`, then the `[wt]` line naming `pnpm wt:commit trial-sync -a
--no-edit`.
- Compared each side with the merge base, wrote the file keeping "SAME" and
  `dev`'s `pnpm wt:*` exception; `git diff --check` rc 0.
- `pnpm wt:commit trial-sync -a --no-edit`: rc 0,
  `[trial/wt-sync-conflict b812b28f] Merge branch 'refs/heads/dev' into
trial/wt-sync-conflict`.
- `git -C <pair> status`: clean; `git merge-base --is-ancestor dev HEAD`:
  rc 0.

Pass. Only the new text was run: the old text had no `wt:sync`, and a plain
`git -C <pair> merge` or commit in a pair fails read-only, as
`docs/reviews/chore-agents-wt-node-version.md` § Check 3 shows for commit.
The trial pair was removed with `pnpm wt:unpair trial-sync --force`; its
branch `trial/wt-sync-conflict` is kept, as `wt:unpair` keeps branches.

## Notes

- N1: the worker said "Fix the files" gives no method. It compared each
  side with the merge base on its own and got it right, so this is left as
  is.

## Disposition

| ID  | Axis               | Disposition | Ticket / note                                                                                |
| --- | ------------------ | ----------- | -------------------------------------------------------------------------------------------- |
| N1  | Instruction review | wontfix     | The reader resolved correctly without it; adding a method grows the doc for no seen failure. |
