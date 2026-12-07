# Pre-merge review — fix/tab-page-ep-weights

Diffed against: the fork `44ee22f94..58ea00480` on fork branch
`fix/tab-page-ep-weights` (one commit; first built on `d64e7a1a9` as
`9eac07752`, rebased onto `44ee22f94` after `fix/tab-cutoff-heading` moved
`dev`'s pin), and this repo `dev..HEAD` (one commit, `31c49d97`, plus the
merge of `dev` at `7db0b729`). Fork: 47 files, 2 added, 14 deleted, 31
changed; none of the changed files exists in `upstream/master`
(`git cat-file -e upstream/master:<path>` failed for each), so no upstream
wowsims file changed.

What the branch is for: ticket 162 and the owner's words on 2026-12-07,
"sure? i dont see any reason to make a judgment otherwise especially if the
decision was apparently already made and then just not implemented for some
reason". The coordinator chose option A: always use the player's current
weights, pseudo-stats included, with no sanity checks, as
`ui/features/gear/components/SelectorModal/utils.tsx:60,78,102` and
`ui/sim/player/player.ts:509-513` do; a weight change marks the ranking out
of date; the cache key holds the pseudo-stat weights.

## What changed

| Where                                                                          | Change                                                                                                                                                                                          |
| ------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| fork `model/run.ts:84-101`                                                     | Reads `host.player.getEpWeights()` after init; `epWeights` (stats) for gem fill, `epPseudoWeights`, and `itemEp: itemEpFor(epWeights)` for candidate order                                      |
| fork `model/ep_weights.ts` (new)                                               | `epWeightRecords(Stats)` splits the page weights into the stat and pseudo-stat records the engine takes                                                                                         |
| fork `model/item_ep.ts`                                                        | `itemEpFor` takes a `Stats`, as `player.computeItemEP` does                                                                                                                                     |
| fork `engine/rank-types.ts:33`, `engine/rank-setup.ts:268`                     | `Deps.epPseudoWeights`; the ranking cache key holds it                                                                                                                                          |
| fork `model/run_inputs.ts`, `hooks/useRunStale.ts`, `UpgradesTabBodyInner.tsx` | `pageInputsSignature(sim, player)` holds the weights, so a weight change marks a finished ranking stale (wowsims: `player.ts:525,529-530`, `sim_store.ts:147`, `subscriptions.ts:31`)           |
| fork `model/data/data.ts`, 13 JSON files, `data.test.ts`                       | Deleted: the bundled EP copies, `epWeightsPresetFor` and the Survival/Arms switch                                                                                                               |
| fork `assumptions.ts`, `run_state.ts`, `run_session.ts`                        | The phase-mismatch notice and the EP-set log items are gone                                                                                                                                     |
| fork `testing/spec_ep_weights.ts` (new) and 13 test files                      | Fixtures take each spec's upstream preset from `ui/specs/*/presets`, the same values the copies held                                                                                            |
| main repo                                                                      | Lock bump and `_comment`, regenerated `sim-implemented-effects.json`, engine-row shas, provenance and docs that named the copies, `fork-meta-repair.test.ts` reads `testing/spec_ep_weights.ts` |

## Checks

`pnpm verify` at main `bb7f83de` with fork `58ea00480`: rc=0, "gates: 1552
ran, 0 skipped"; "layout: skipped -- the fork's built dist/ is absent". Fork:
`npx oxlint --max-warnings 0 ./ui` rc=0, `npx tsc --noEmit -p .` rc=0,
`npx vitest run ui/app ui/features/upgrades` "Tests 1353 passed (1353)" (at
`25f2e2794`, before the rebase; the rebase adds only `44ee22f94`'s two
BelowCutoffGroup files, and verify's fork gates passed after it).

Red first: before the implementation, 14 new or changed tests failed. The
test reviewer reverted each fix in a scratch copy: signature without weights,
3 failed; signature without pseudo-stats, 1 failed; cache key without
`epPseudoWeights`, `run_engine:204` failed; the spec preset in place of the
page, 4 failed.

Fix check (fresh agent): with `run.ts:101` changed to
`itemEpFor(new Stats(epWeights.toProto().stats))`, the new test
`run_engine.test.ts:204` failed, "AssertionError: expected Set{ 29074 } to
deeply equal Set{ 28633 }", "Tests 1 failed | 10 passed (11)"; at
`58ea00480`, "Tests 11 passed (11)". `pnpm verify` rc=0 (cached pass for the
same inputs, 1552 ran, 0 skipped).

Not run: the desktop gate (`pnpm desktop-gate:check`) and any live tab run.
The brief forbids live runs while the owner's laptop is busy.

## Findings

Four fresh reviewers: adversarial (A), domain (D), standards and spec (S),
and test review (T).

- **A1 / S2.** `docs/agents/upstream-catch-up.md:376` told catch-up to
  refresh the 19 EP-weight copies.
- **A2 / S1.** `docs/fork-phase-seams.md:83` said the bundled data is the
  EP-weight copies, contradicting the bullet the branch rewrote.
- **A3 / S3.** `scripts/check_ep_presets.py:61-64` comment described the
  bundled copies.
- **A4 / D5 / S-N4.** `docs/fork-provenance/engine.md:507`, the lock
  `_comment`, the fork commit message and `data.md` said pseudo-stats fill
  sockets, and gave the wrong reason for the cache key. Gem fill takes only
  stat weights (`rank.ts:99`); pseudo-stats reach candidate order and the
  key, and now change with the page.
- **D2.** The tab harness README and three `run-tab-cdp.mjs` comments
  described the deleted log item and talent switch.
- **D3 / S5.** `scripts/sync_fork_universes.py:5-7` named `data.ts` as the
  importer; it is `model/pool_source.ts:8`.
- **D4 / S7.** The `utils.tsx:60,67,78,98` citation: line 98 is a label, 67
  is enchant EP. It is `:60,78,102`.
- **S4.** `scripts/check_fork_project_text.py:12-14` docstring named the
  bundled copies' pins.
- **S6.** `docs/upgrades-tab-scope.md:113` (ticket 292's row) cited the
  deleted `epWeightsFor`; item 16 said the log names the EP set.
- **S-S1 (judgment).** Possible Data Clump: `epWeights`, `epPseudoWeights`
  and `itemEp` in `Deps` all come from one `Stats`.
- **T1.** No test failed when the run dropped the page's pseudo-stat
  weights from item EP (revert R8: 1364 passed).
- **T2 (nit).** The agility row of the gem-fill `it.each` passed with the
  feral preset too.
- **T3 (nit).** The cache-key test's name claimed more than it varied.
- **D1.** The desktop gate's ret, mage and enh goldens are expected to move:
  their page defaults changed (ret P2 to P3, mage P1 to P3, enh P1 to P3) and
  the gate ranks at cap 40 from a new profile. Not run, so a hypothesis,
  untested. Under Notes.

## Disposition

| ID   | Axis      | Disposition | Ticket / note                                                                                                                                                                     |
| ---- | --------- | ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1   | adversary | fixed       | `upstream-catch-up.md:376` names `tier-exchange.json` only                                                                                                                        |
| A2   | adversary | fixed       | `fork-phase-seams.md:82` says the bundled data is only `tier-exchange.json` since 2026-12-07                                                                                      |
| A3   | adversary | fixed       | `check_ep_presets.py:61-64` comment reworded                                                                                                                                      |
| A4   | adversary | fixed       | `engine.md:507`, lock `_comment`, `data.md` and the fork commit message say gem fill uses stat weights and the key holds the pseudo weights because they now change with the page |
| D2   | domain    | fixed       | Harness README and `run-tab-cdp.mjs` comments no longer name the set or the switch                                                                                                |
| D3   | domain    | fixed       | `sync_fork_universes.py` docstring names `model/pool_source.ts`                                                                                                                   |
| D4   | domain    | fixed       | Lock `_comment` and `data.md` cite `utils.tsx:60,78,102`                                                                                                                          |
| S4   | spec      | fixed       | `check_fork_project_text.py` docstring sentence removed                                                                                                                           |
| S6   | spec      | fixed       | `upgrades-tab-scope.md:113` and item 16 say the tab takes the page's weights since 2026-12-07                                                                                     |
| S-S1 | standards | wontfix     | `Deps` stays plain data parallel to the core twin; one `Stats` in it would mean more engine churn, and production derives all three together in `run.ts:84-101`                   |
| T1   | test      | fixed       | `run_engine.test.ts:204`: fails with stat-only item EP ("Set{ 29074 }" vs "Set{ 28633 }", 1 failed, 10 passed), passes at `58ea00480`                                             |
| T2   | test      | fixed       | Agility row and `DELICATE_LIVING_RUBY` removed; strength and crit rows still fail on the preset revert                                                                            |
| T3   | test      | fixed       | Renamed "keys a ranking by the page’s weapon DPS weight"                                                                                                                          |
| D1   | domain    | wontfix     | Not a defect in the branch: the goldens moving is the asked-for change. Whether to re-record them before or after the merge is the owner's call; see Notes                        |

## Notes

- The desktop gate was not run (D1). `docs/agents/upstream-catch-up.md`
  asks for it before a fork re-pin that `dev` receives. Ranking output can
  change for six of the eleven default DPS pages (balance, mage, ret, shadow,
  enh, warrior) and for Arms players, who lose the talent switch to
  `P3_ARMS`.
- A NaN or Infinity weight would make `canonicalJson` throw a plain
  `TypeError` (`content-hash.ts:6-7`) rather than a `RankError`. Untested
  whether the page allows one. All-zero weights rank with no warning, by
  design (option A).
- The signature is taken at click time but the weights are read after
  `waitForInit`; an edit in that window shows a result as stale that used the
  new weights. Gear has the same window.
- ADR-0028, ADR-0036 and ADR-0038 mention the 19 EP-weight files; ADRs are
  dated records and are left.
- Ticket 904 (check the bundled EP pins) looks moot and ticket 292 loses its
  tab part. Neither is closed on this branch.
- The dev-only candidate cap (`rank-candidates.ts:89-91`,
  `RunSettingsPanel.tsx:46-47`, since `d64e7a1a9`) is left as it is.
- The fork commit `58ea00480` is not pushed (`"pushed": false`).

## Does merging need the user?

Yes. The rankings players see change, `Deps`, `pageInputsSignature` and
`itemEpFor` change shape, and the desktop gate's goldens are expected to
move without a gate run.
