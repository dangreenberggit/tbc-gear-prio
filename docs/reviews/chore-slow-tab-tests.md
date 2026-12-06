# Pre-merge review — chore/slow-tab-tests

Diffed against: the fork `955b1e5c7..65619522b` on fork branch
`chore/slow-tab-tests` (`955b1e5c7` is `feat/upgrades-tab-react`, the pin on
`dev`), and this repo `1ca2a220..HEAD` (`dev`): the lock bump to `65619522b`,
the regenerated `data/sim-implemented-effects.json` and this file. Nine fork files changed, 77 lines added
and 81 removed: eight `*.test.ts(x)` files and
`ui/features/upgrades/testing/set_bonus_scenario.ts`. None of the nine exists
in `upstream/master`, so no upstream wowsims file changed.

What the branch is for: the owner, before the wowsims PR: "well, if we have a
potenital testing issue and also the recent commits might be messy, doesn't
feel so "clean"". The offer the owner said "yes" to: "Speed up the slow tab
tests before the PR? An agent would, in a pair, find why those four tests are
slow and make each finish well under 5 seconds with no raised limits, keeping
what they check."

Reports (gitignored, in the main checkout's `.scratch/agent-reports/`):
`2026-12-06-general-task-slow-tab-tests.md` (the work),
`2026-12-06-general-task-review-slow-tab-tests.md` (review),
`2026-12-06-general-task-test-review-slow-tab-tests.md` (test review).

## What changed

| Cause                                                                                                                                                                                                    | Fix                                                                                                                                                                                                             |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Malorne set scenarios wore pieces with empty sockets, so a Thunderheart head candidate left the Relentless meta short and the exact meta-gem repair search ran on every ranking (3.1–4.1 s per scenario) | Worn Malorne pieces carry gems that keep the meta active (`MALORNE_GEMS_META_ACTIVE`, optional `gems` on `wornGear`). Same sims, options and values; requests carry the worn gems; only gem-repair notes differ |
| `rank_store_faults` ran ~120 full rankings in one test                                                                                                                                                   | One `it.each` case per store call plus a no-fault precondition test                                                                                                                                             |
| Stale raised limits in five files whose tests were already fast                                                                                                                                          | Removed                                                                                                                                                                                                         |

## Checks

Fork, at `65619522b`, Node v22.23.2: `tsc --noEmit` rc=0;
`npx oxlint --max-warnings 0 ./ui` rc=0; `npx oxfmt . --check` rc=0;
`npx vitest run ui/features/upgrades ui/app/tabs` rc=0, 1249 of 1249 passed,
slowest 1875 ms (load 0.98 before, 8.50 after). Reviewer's full fork suite:
3199 passed, rc=0.

## Findings

- **R1 (review).** The commit message said "the sims, sim requests and set
  values are unchanged"; the requests do change (they carry the worn gems,
  `compose.ts:38`). Evidence: reviewer's dump,
  21–86 differing gem fields per scenario.
- **T1 (test review, nit).** `MALORNE_GEMS` did not say why it exists; dropping
  it would silently bring back the slow search.
- **T2 / R-N1 (both, note).** The store-fault clean run happens at file load
  (top-level `await`), outside any test timeout.

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                                                                 |
| --- | ----------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | Review      | fixed       | Fork `65619522b` message: "The same sims run with the same options and give the same values; the sim requests now carry the worn gems"                                                                        |
| T1  | Test review | fixed       | Fork `65619522b` renames it `MALORNE_GEMS_META_ACTIVE` (`ui/` takes no comments)                                                                                                                              |
| T2  | Test review | wontfix     | `it.each` needs the case list when the file is collected, so the clean run cannot move into a hook; it takes about 30 ms and upstream tests use top-level await (`upstream/master:ui/app/SimApp.test.tsx:72`) |

## Notes

- Merging does not need the owner (reviewer): tests only, no user-visible or
  API change, no check weakened, limits removed not raised.
- Production speed-ups left for judgment, not done: memoize `repairMetaGems`
  within a run; speed up the gem fill's `epScore`. Both are engine files under
  provenance.
- The meta-repair brute-force oracle test (slowest, ~1.9 s in suite) never
  had a raised limit and was left unchanged.
