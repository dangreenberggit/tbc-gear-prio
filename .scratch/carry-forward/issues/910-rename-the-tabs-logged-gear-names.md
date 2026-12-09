Status: closed
Type: task
Origin: docs/reviews/feat-pr-loc-cuts.md (row N1; quality review note N1, `.scratch/agent-reports/2026-12-08-general-task-pr-loc-review-quality.md`, gitignored, in the main checkout)
Blocks: none
Blocked by: none

# The tab's gear types are still called "logged" though the log path is gone

Low priority. It does not block the wowsims PR.

The Upgrades tab once read gear from a logged fight. That path is gone: the
gear always comes from the page (`ui/features/upgrades/model/adapters/player_gear_source.ts`).
The names still say "logged":

- `LoggedItem` and `LoggedGear` in `ui/features/upgrades/model/engine/seams/gear-source.ts:1,9`;
- `equipmentFromLoggedGear` and `socketedItemsFromLoggedGear` in
  `ui/features/upgrades/model/engine/logged-gear.ts:5,20`, a file named for it;
- the `logged` field of the setup input, `ui/features/upgrades/model/engine/rank-setup.ts:96`.

`git grep -c -E 'Logged|logged' 1106ffd09 -- ui/features/upgrades` in the
fork counts 37 uses in 11 files. A reader of the seams may look for a log
that does not exist. Renaming them (for example `WornGear`) saves no lines,
so the line-cut branch `feat/pr-loc-cuts` left them alone. The session
running it said it would file this ticket at the merge
(`.scratch/handoffs/2026-12-08-pr-loc-cuts-handoff.md:103-104`, gitignored,
in the main checkout).

This repo's `packages/core/src/logged-gear.ts` and its `LoggedGear` type
have the same names. Renaming the fork's alone is fine, but say so in the
commit.

All line numbers are at fork `1106ffd09`.

## Done when

The fork's tab code has no type, function, field or file named for a log,
`pnpm verify` is green, and the fork re-pin is done
(`docs/agents/paired-worktrees.md` § Re-pin after a fork change).

## Closed, 2026-12-09

Verified by: tbc-new-fork@b11c94570, `git grep -n -i logged -- ui/features/upgrades` (from `vendor/tbc-new-fork`; no matches, rc=1)

The types are `PlayerGear` and `PlayerGearItem`, not the plan's `WornGear`:
the `wornGear()` test helper returns `WornSpec[]`, and the type now matches
`PlayerGearSource`, which produces it. `logged-gear.ts` is `player-gear.ts`,
and the setup field `logged` is `worn`. The two log-era leftovers the plan
review found are gone too: the `'wcl-budget-exhausted'` error kind and
`talentPointsByTree`, with the `getTalentTreePoints` stubs that fed it (the
last one in `c617d622e`). This repo's `packages/core` keeps its `LoggedGear`
names, as the commit body says. `pnpm verify` passed in full in the pair and
again in `pnpm merge-to-dev`; the re-pin landed on `dev` in
tbc-gear-prio@b4f9fbe1 (`docs/reviews/fix-pre-pr-fixes.md`).
