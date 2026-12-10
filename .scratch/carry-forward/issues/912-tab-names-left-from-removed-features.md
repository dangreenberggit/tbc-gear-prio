Status: closed
Type: task
Origin: owner, 2026-12-09, in chat ("q1: of course", answering whether to fix the naming leftovers before the wowsims PR)
Blocks: none
Blocked by: 563 (Stop cancels sims) merging into dev
Related: 910, 563

# Rename tab code still named after removed features

A wowsims maintainer reading the tab code meets names that point at
features the tab no longer has. Fix these before the wowsims PR opens, in
one small branch started right after 563 merges, so the PR branches are
rebuilt once.

1. `packageItemIds` is named after the removed "package" sims. The same
   list is `addedPieces` in `model/engine/set-bonus-values.ts:68`. Defined
   at `model/engine/rank-types.ts:165` and `model/engine/set-screen.ts:32`,
   written at `set-screen.ts:201`, used in 9 fork files
   (`git -C vendor/tbc-new-fork grep -c packageItemIds -- ui`).
2. `'screened-out'` (`model/engine/set-value.ts:10`) has no writer, so the
   check at `model/set_bonus_popover.ts:155` can never be true. Remove the
   value and the dead branch, and the test fixture that sets it
   (`model/set_bonus_popover.test.ts:57`).
3. `setPotentialTerms` (`model/engine/set-potential.ts:97`) returns the
   credit and threshold too, not only the terms (`:86-90`).
4. Optional, if it stays a plain rename: the `'resolving'` progress stage
   (`model/engine/rank-types.ts:41`, `rank.ts:30`) is left from the step
   that looked a fight up from a Warcraft Logs report. The player sees the
   same "preparing" state as the next three stages
   (`model/run_progress.ts:134-138`).

Paths are under `vendor/tbc-new-fork/ui/features/upgrades/`, at fork
`c617d622e`. The main repo's own engine keeps its log names: it still reads
logs.

**2026-12-09, closed** on `chore/912-rename-tab-leftovers` (main `b06f90ba`,
fork `a4b923d24`), merged to `dev` in `e75a341a`. All four items are done:
`packageItemIds` is `addedPieceIds` (not `addedPieces`, which already names
the placed items), `'screened-out'` is removed with the popover's check for
it and the test that set it, `setPotentialTerms` is `setPotentialBreakdown`,
and item 4 was done: the `'resolving'` progress stage, its locale key and
the schema property are `'starting'`, with the same "Starting…" text. Fork
test titles and variables that said "package" now say "added pieces" or
"added gear". The frozen tab recordings keep the old stored names.

Verified by: `docs/reviews/chore-912-rename-tab-leftovers.md`; tbc-new-fork@a4b923d24; tbc-gear-prio@b06f90ba
