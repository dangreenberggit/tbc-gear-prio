# Pre-merge review — chore/trim-tab-tests

Reviewed range: main `67bc6174..b1160411`, fork `chore/trim-tab-tests`
`eacdd46f8..79bb7da0b`. Fixes for this review: main `b1160411..111e1589`,
fork `79bb7da0b..0919a27b3`, checked below under `## Fix check`. The last
main commit adds only this file.

The owner asked to "see if there are tests we don't actually need for the
upgrades tab that would be in its PR", and approved the plan with "sounds
good": delete the high-confidence findings, break the source behind each
medium finding and delete its test only if another test still fails, and
rewrite the hit-cap cache key test. The worker deleted 61 tests (1200 to
1139), loosened four and rewrote the cache key test
(`.scratch/agent-reports/2026-12-02-general-task-trim-tab-tests.md`, main
checkout, gitignored). The session that sent the review asked for two
checks: break the source behind the high-confidence deletions the worker
did not check, and confirm the loosened assertions and the rewritten hash
test still fail when the behaviour breaks.

Dispatch: the adversarial axis was run by the review agent itself, as
mutation runs: each mutation changed one source line in the pair's fork,
ran the tab suite (`npx vitest run ui/features/upgrades ui/app/tabs`, 1139
tests at `79bb7da0b`) and was reverted, with the fork clean after each. A
`general-task` reviewer on Opus with fresh context ran the Standards and
Spec axes from committed refs
(`.scratch/agent-reports/2026-12-02-general-task-trim-tab-tests-standards-spec.md`,
main checkout). The domain axis does not apply: the diff changes tests,
a test helper and records only, and no source file.

## Answers to the two checks

- **High-confidence deletions: three guards were lost.** The review broke
  the source behind 15 deletions the worker had not checked. Twelve are
  still covered: each mutation failed at least one remaining test
  (`run_state:45`, `run_state:122`, `settings_state:292`,
  `upgrades_store:92`, UI #2, #3, #9, #13, #22, #23, `run.test:86`,
  `run.test:186`). Three were not: `settings_state:391` (A1), the save half
  of rank D1 (A3), and UI #1 (A4). The read half of D1 is covered.
- **Loosened assertions and the hash rewrite: covered, with one gap.**
  UI #10's quality colour (2 tests fail), UI #19's set-bonus marks (6 and 1
  fail), `assumptions:52`'s pool size (1 fails) and UI #27's default
  iterations (1 fails) are each still checked elsewhere. UI #27's dropped
  `store` line was not (A2). The rewritten hash test fails when the
  `metaRepairHitCap` field is dropped (1 fails), but not when its value
  changes (P3). The two `computeStats` tests deleted as type-guaranteed
  (rank K1, K2) are: making `computeStats` optional in
  `model/engine/seams/sim-runner.ts:68` fails `tsc --noEmit` with 5 errors
  in `sim-calls.ts`.

## Adversarial

- **A1.** `model/settings_state.ts:102`: replacing
  `...iterationsAndCap(state.iterations, state.candidateCap)` with the raw
  fields, so a zero in the iterations field runs 0 iterations, passed
  1139/1139. The deleted `settings_state:391` test was its only check.
- **A2.** `hooks/useUpgradesSettings.ts`: returning a second store as
  `store` while writes still go to the tab store passed 1139/1139. The
  iterations and cap pickers read their value from that `store`
  (`RunSettingsPanel.tsx:56,61` passes `settings.store`;
  `useUpgradesStore.ts:56-62` reads `store.getState().settings[field]`), so
  a typed number would not show. UI #27's dropped
  `expect(result.current.store).toBe(tabStore)` was its only check.
- **A3.** `model/engine/rank.ts:341`: deleting the line that saves the
  finished ranking passed 1139/1139. D1's `['get', 'put']` call list was
  its only check, so a second run with nothing changed would sim again.
- **A4.** `components/StatusLine/StatusLine.tsx`: dropping the stale hint,
  or showing the hint in place of the heading, passed 1139/1139. UI #1 was
  the only check of the notice's words.

## Standards + Spec

The branch does what the plan asked, and the count is right: 52 `it(`
lines plus two `it.each` tables of 5 and 4 rows is 61. No product file
changed.

- **S1.** Ticket 905:29-30 said the 511-A3R `Test:` line "still names" the
  deleted test; `b1160411` changed that line.
- **S2.** Ticket 905 came from a review and had no `map.md` line
  (`docs/agents/known-traps.md:220-221`).
- **S3.** The lock `_comment` said each medium-confidence deletion was
  checked by breaking its source. B1 was deleted unchecked, and lines cut
  from UI #19 and #27 had no recorded check.
- **S4.** Fork `79bb7da0b`'s body and its test comment at
  `rank_meta_repair.test.ts:186` describe a full-weight run that the test
  never makes. The test checks only that dropping the field changes the
  key.
- **S5.** `testing/set_bonus_scenario.ts:553-558`: `runOffOn` still ran a
  measurement-off scenario that no test reads after the trim, and its doc
  named the deleted check.
- **S6.** `BelowCutoffGroup.test.tsx:28`: a comment about a stored sort no
  remaining test makes.
- **S7.** `results_view.test.ts:436`: a describe named after
  `offeredSourceKeys`, whose test was deleted.
- **S8.** `run.test.ts:34`: a `talentsString` parameter no caller passes.
- **P1.** B1 (medium-high) was deleted without the check the plan asks
  for, because it pinned a known limit and would fail on the fix. Ticket
  905 holds the limit.
- **P2.** Lines were cut from UI #19 and #27 with no check recorded.
- **P3.** The rewritten cache key test no longer checks the field's value,
  which the source comment at `rank-setup.ts:365-367` says names which
  repairs the budget reaches. Writing `true` in its place passes
  1139/1139 (run twice; the first run's only failure was a 5 s timeout).

Added beyond the request, all backing the deletions: ticket 905 and the
NEXT bump, the two `Test:` lines in `docs/set-bonus-fixture-derivations.md`,
and the lock sentence the re-pin rule requires.

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                                                                                                                                                       |
| --- | ----------- | ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1  | Adversarial | fixed       | `settings_state.test.ts` "runs the default iteration count when the field is empty or zero" fails under the A1 mutation (`expected +0 to be 3000`)                                                                                                                                                  |
| A2  | Adversarial | fixed       | `useUpgradesSettings.test.tsx` "writes a typed number to the tab store, which the pickers read back" now also checks `store`; fails under the A2 mutation (`expected { excludedSources: [], …(4) } to match object { iterations: 2000, candidateCap: 40 }`)                                         |
| A3  | Adversarial | fixed       | `rank_store_faults.test.ts` "is answered from the ranking the first run saved, reading no sim" fails under the A3 mutation (`expected [ { method: 'get', …(1) }, …(64) ] to deeply equal []`)                                                                                                       |
| A4  | Adversarial | wontfix     | The notice is fixed text from `upgrades.json`; `UpgradesTabBody.test.tsx:258-278` checks that it shows when the result goes stale and not before. A test of its words would restate the locale string.                                                                                              |
| S1  | Standards   | fixed       | main `111e1589`: the sentence is gone; the cause now names `slotIndexForPoolEntry` in `set-reach.ts`                                                                                                                                                                                                |
| S2  | Standards   | fixed       | main `111e1589`: `map.md` line for 905                                                                                                                                                                                                                                                              |
| S3  | Standards   | fixed       | main `111e1589`: the lock sentence names B1, the UI #19 and #27 cuts and this review's fixes                                                                                                                                                                                                        |
| S4  | Standards   | fixed       | fork `0919a27b3`: the test comment and the commit body say what the test checks; `79bb7da0b` is left as is because `b1160411` pins it                                                                                                                                                               |
| S5  | Standards   | fixed       | fork `0919a27b3`: `runOffOn` is gone and `runMalorneOverThunderheart2pc` runs only the measured scenario                                                                                                                                                                                            |
| S6  | Standards   | fixed       | fork `0919a27b3`                                                                                                                                                                                                                                                                                    |
| S7  | Standards   | fixed       | fork `0919a27b3`                                                                                                                                                                                                                                                                                    |
| S8  | Standards   | fixed       | fork `0919a27b3`                                                                                                                                                                                                                                                                                    |
| P1  | Spec        | wontfix     | Ticket 905 records the limit, its scenario and a test-first done criterion. The deletion is outside the plan's wording, so the merge ask names it.                                                                                                                                                  |
| P2  | Spec        | fixed       | UI #19's cut line is covered (mutations of the popover hint and the set-bonus line fail 6 and 1 other tests); UI #27's default line is covered (1 fails); its `store` line was not and is A2                                                                                                        |
| P3  | Spec        | wontfix     | The tab's store is a `MemoryStore` per mounted tab (`model/run.ts:58-66`; `engine/seams/store.ts:1-3`, "for the page session only"), and the value is a constant, so no ranking keyed by other code can be served. The key's purpose matters only for a lasting store, which the tab does not have. |

## Fix check

A fresh agent (`general-task` on Opus) read the three mutations, judged
that each removes only the behaviour its test guards, and ran each new
test file with its mutation and then on the real code
(`.scratch/agent-reports/2026-12-02-general-task-trim-review-fix-check.md`,
main checkout):

- A1: under the mutation, `Tests 1 failed` of 16, at
  `settings_state.test.ts:141`; on the real code 16/16 pass.
- A2: 1 failed of 11, at `useUpgradesSettings.test.tsx:106`, the new
  assertion (the two older ones still pass under the mutation); 11/11 pass.
- A3: 1 failed of 3, at `rank_store_faults.test.ts:240`; 3/3 pass.
- Fork and pair clean afterwards; fork `git diff 0919a27b3` empty.
- `pnpm verify` (fresh, `TBC_VERIFY_FRESH=1`) at `111e1589`: the first run
  failed only in `ui/canonical_classes.test.ts`, a 40 s `beforeAll` timeout
  with `getaddrinfo EAI_AGAIN api.github.com`, the flake
  `docs/reviews/fix-wt-sync.md:72-76` records. The rerun printed `fork
tests check ok at fork commit 0919a27b3436 ... Tests 3091 passed (3091)`
  and `gates: 1551 ran, 0 skipped`, rc=0. Layout skipped: the fork has no
  built `dist/`.

Before that, at `0919a27b3`: the tab suite `total 1141 failed 0` (1139 plus
A1 and A3; A2 is an assertion in an existing test), fork
`tsc --noEmit` rc=0, `oxlint --max-warnings 0 ./ui` rc=0, `oxfmt --check`
on the 10 changed files clean.

## Notes

- Pre-existing, not from this branch: writing `metaRepairHitCap` on every
  run, hit-budget spec or not, passes 1139/1139. Neither the old test at
  `eacdd46f8` nor the rewrite runs a full-weight spec to compare keys, and
  the hit-budget profile comes from the spec, so such a run would differ
  in other fields too.
- `DEFAULT_OFF_SOURCE_KEYS` (`settings_pool.ts:78`) is still exported, but
  nothing outside its file reads it now that its test is gone.
- The worker noted that swapping the hint key in `setBonusSubLineText`
  fails no test.
- `docs/set-bonus-fixture-derivations.md:951-954` (511-A3R, older than this
  branch) says `selectPackage` produces one `insufficient-pieces` entry;
  the deleted test and ticket 905 say no entry, and the function is now
  `selectAddedPieces`.
- `map.md` has no lines for tickets 901-904, older than this branch.
