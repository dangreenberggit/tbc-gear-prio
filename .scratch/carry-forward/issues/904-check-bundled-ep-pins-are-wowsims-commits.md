Status: closed
Verified by: `git -C vendor/tbc-new-fork ls-tree --name-only 58ea00480 ui/features/upgrades/model/data/` (no ep-weights files)
Type: task
Origin: docs/reviews/chore-tab-code-cleanup.md (round 2, R2-2)
Blocks: none
Blocked by: none

# Check that bundled EP-weight pins are wowsims commits

The Upgrades tab goes to wowsims/tbc-new as a pull request. The owner, on
2026-12-01: "ticket numbers and "the fork" have no place in the code
whatosever." Fork `0ff822af2` re-pinned the 11 bundled EP-weight copies
that named fork-only commits, so every `pin` in
`ui/features/upgrades/model/data/*.ep-weights.json` is now `24606be6b` or
`8aa378b3`, both on wowsims master (`docs/fork-provenance/data.md`
§ EP-weight sources re-pinned to wowsims `24606be6b`, 2026-12-01).

Nothing keeps it that way. `scripts/check_fork_project_text.py` fails on
`tbc-new-fork` but, as its docstring says, does not check that a `pin`
names a wowsims commit. A future re-copy from a fork-only commit would pass
every gate.

## Done looks like

A check run by `pnpm verify` fails when a bundled copy's `pin` is not an
ancestor of the lock's `branchedFrom` in the fork clone
(`git merge-base --is-ancestor <pin> <branchedFrom>`), added test-first
through the check's self-test. `scripts/check_ep_presets.py` or
`scripts/sync_fork_universes.py` are the likely homes.

## Closed 2026-12-07

Nothing left to check. Fork `58ea00480` deleted the bundled EP-weight copies; the tab now reads the page's weights (`player.getEpWeights()`).
