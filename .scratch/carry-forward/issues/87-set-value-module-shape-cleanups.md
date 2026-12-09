Status: open
Type: cleanup
Origin: pre-merge review of feat/set-bonus-value (standards axis, baseline smells)
Blocks: none
Blocked by: none

# set-value module shape cleanups from the standards review

Judgement-call smells deferred from the review, batched because they touch the
same module surface:

1. **Naming**: `set-value.ts` vs the pre-existing `set-bonus.ts` — adjacent
   names, gain case vs loss case, indistinguishable to a reader. Consider
   `set-potential.ts` or merging the two.
2. **Data clump**: `buildSetBonuses` (rank.ts) takes ~11 params;
   `deps, equipment, gems, race, input, simVersion, runOpts` travel together
   across the file and want a context type.
3. **Export surface**: `index.ts` exports ~17 new symbols (`combineSe`,
   `PackagePiece`, `SynergyInput`, …) with no external caller — trim to what
   the spec needs.
4. **Duplicated shape**: the repeated `results.push({ …, unmeasured })` blocks
   in `buildSetBonuses` want an `unmeasuredBonus(...)` helper.
5. **Digest pin**: rank-report.test.ts's pinned `{digest, length}` grew more
   brittle with the new interpolation points; the targeted `toContain` tests
   already cover the feature — consider dropping the pin or scoping it.

## Comments

### 2026-10-19 — kept open in ticket housekeeping

Kept open: the fork's engine has `set-value.ts` beside `set-bonus.ts` and the same `buildSetBonuses` at `engine/rank.ts:1853` (items 1, 2 and 4; items 3 and 5 are core-only) (tbc-new-fork@bc3cca6a1).

### 2026-12-09 — after the set-bonus cuts (branch `feat/pr-loc-cuts`)

Kept open: this repo's `packages/core/src/` is unchanged by the branch and still has `set-value.ts` beside `set-bonus.ts`, with `buildSetBonuses` at `rank.ts:1568`. In the fork, at `1106ffd09`:

- Item 1: fork `4f4db98bc` deleted `engine/set-bonus.ts`, so the fork no longer has the pair of near-identical names.
- Item 2: `buildSetBonuses` is at `engine/set-phase.ts:55` and takes one `SetPhaseContext`, as it already did at fork `58ea00480` (`:57`).
- Item 4: `git grep -n 'push({'` in `engine/set-phase.ts` and `engine/set-bonus-values.ts` finds no repeated `unmeasured` push blocks.
