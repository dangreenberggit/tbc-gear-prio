# Pre-merge review — chore/tab-test-load

Diffed against: the fork `65619522b..33d981105` on fork branch
`chore/tab-test-load` (`65619522b` is the pin on `dev`), and this repo
`fc385d30..HEAD` (`dev`): the lock bump to `33d981105`, the regenerated
`data/sim-implemented-effects.json`, tickets 907 and 908, `NEXT` and this
file. One fork file changed, `ui/features/upgrades/model/rank_concurrency.test.ts`,
which does not exist in `upstream/master`, so no upstream wowsims file
changed.

What the branch is for: the owner, before the wowsims PR: "i just dont want
us throwing a huge wrench into the existing wowsims testing". Asked whether
an agent should cut the tab's test load time before the PR, the owner
answered "1: yes". The brief: cut the cost with changes to the tab's test
files and test helpers only, with no weakened assertion, no dropped case, no
production code change and no change to an upstream wowsims file, and if the
real fix needs either, stop and report the options; remove the raised limit
at `rank_concurrency.test.ts:92`; file a ticket for the meta-gem repair
search.

Reports (gitignored, in the main checkout's `.scratch/agent-reports/`):
`2026-12-06-general-task-tab-test-load.md` (the work),
`2026-12-06-general-task-tab-test-load-review.md` (review),
`2026-12-06-general-task-tab-test-load-test-review.md` (test review),
`2026-12-06-tab-test-load-experiment.patch` (the dropped experiment).

## What changed

| Change                                                                        | Why                                                                                                                                  |
| ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| `rank_concurrency.test.ts` drops the 120 s limit on its `it.each` parity rows | Brief step 3; `65619522b` meant to remove every raised limit and missed this one. The rows take 66–512 ms; the default limit is 5 s  |
| Ticket 907: measure the meta-gem repair time when worn gear has empty sockets | Brief step 5, with the owner's quote; low priority, does not block the PR                                                            |
| Ticket 908: test that the candidate sims and `simEachOnce` run in parallel    | Test review finding T1, a gap that was there before this branch                                                                      |
| No speedup lands                                                              | The two test-only speedups tried gave no measurable total gain (below), so they were dropped; the patch is kept in the report folder |

## Where the tab's test time goes

Fork at `65619522b`, tab tests only (109 files, 1246 tests), one run with
vitest's per-module import timings, load 7.33 at start. Summed over files:
import 240.6 s, environment 104.4 s, tests 86.5 s, setup 42.0 s. Each test
file is isolated, so each one imports the production module graph again,
about 2 s per file. The largest pieces of that, summed self time:
`@testing-library/react` 36.2 s (loaded in all 109 files by the upstream
`vitest.setup.ts`), `engine/items.ts` 22.0 s, `generated/proto/api.ts`
16.6 s, `testing/db_pool.ts` 10.0 s (the `db.json` parse, 15 files), `apl.ts`
9.5 s, `gems.ts` 9.2 s. The slowest single test is 2.0 s; test time has no
hotspot.

## What was tried and dropped

The box was busy (another project's evals, load 12–36), so each variant ran
back to back with the others, three rounds, and the medians are compared.

- **A**: 69 tab test files that render nothing switched to vitest's `node`
  environment, with a stub for the globals upstream `ui/i18n` reads at
  import; plus **B**.
- **B**: the test helpers read `db.bin` (`UIDatabase.fromBinary`) in place of
  `db.json`; production loads `db.bin` (`ui/sim/proto/database.ts:58-66`) and
  both decode to the same 8253 items.

Tab only, medians of three (seconds, summed over files except wall):

| Variant     | Wall | Transform | Import | Environment | Summed |
| ----------- | ---- | --------- | ------ | ----------- | ------ |
| `65619522b` | 31.1 | 53.9      | 267.1  | 108.6       | 582.4  |
| B only      | 32.7 | 58.4      | 263.7  | 126.7       | 601.5  |
| A and B     | 30.8 | 85.3      | 305.8  | 45.3        | 597.2  |

Full fork suite, medians of three, without and with the tab's tests:
`65619522b` 66.5 s and 89.8 s wall (1175.6 s and 1638.8 s summed); A and B
69.7 s and 90.2 s wall (1277.8 s and 1653.4 s summed). The `node`
environment saves about 60 s of environment time and adds about 30 s of
transform time, which looks like the same modules being transformed once per
environment (hypothesis, untested). Neither variant moves wall or summed
time beyond the run-to-run noise.

What would cut the cost, each outside the brief's limits or a large
restructure, so the owner decides:

1. Merge the 109 tab test files into far fewer, so the module graph loads
   fewer times. Test files only, but a large rewrite of what the wowsims
   reviewers read.
2. Run the tab's tests without per-file isolation (`isolate: false`) or in
   their own vitest project: an edit to upstream `vitest.config.mts`.
3. Stop the upstream setup file loading `@testing-library/react` in files
   that render nothing: an edit to upstream `vitest.setup.ts`.
4. Slim what the tab's production modules import at load: a production
   change.
5. Change nothing. On the brief's quiet-machine measurement the tab adds
   about 17.5 s to the full run (33.44 s without, 50.98 s with), every test
   passes under the default 5 s limit, and no raised limit is left.

## Checks

Fork at `33d981105`, Node v22.23.2: `npx vitest run ui/features/upgrades
ui/app/tabs/UpgradesTab` rc=0, 109 files, 1246 of 1246 passed (load 11.49 at
start). `rank_concurrency.test.ts` alone (both reviewers): 11 passed, rc=0,
slowest 512 ms. Raised-limit grep over the tab tests (`timeout|setConfig|testTimeout|hookTimeout`
and a numeric third argument): only `t.observe(..., 0|10)` timestamps in
`run_progress.test.ts`, which are not limits. Reviewer: `python
scripts/check_fork_lint.py` rc=0, `python scripts/check_engine_port_drift.py`
rc=0; lock `commit`, fork HEAD and `sim-implemented-effects.json`
`forkCommit` all `33d98110543adbc80060c25b2e0c48a9b36f49c7`.

## Findings

- **R1 (review, scope).** The branch cuts no test time, which was the point
  of the request. Evidence: the tables above.
- **R2 (review).** Ticket 907 said the repair search "took about 3 s per
  ranking" and cited report line 96, which is about `rank_store_faults`.
  Evidence: report lines 66–76 and 85–91 hold the Malorne numbers and no
  per-ranking time.
- **R3 (review).** "No measurable gain" had no numbers on record. Evidence: no
  report for the branch at review time.
- **T1 (test review).** Nothing notices if the candidate-sim loop
  (`engine/rank-candidates.ts:117`) or `simEachOnce` (`engine/sim-calls.ts:82`)
  stops running sims in parallel: forcing either to one at a time left
  `npx vitest run ui/features/upgrades` green, rc=0. There before this branch.
- **T2 (test review, nit).** The partner-choice test at
  `rank_concurrency.test.ts:80` finds its sims by private function names in
  stack traces; a rename fails it loudly, never silently.

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                 |
| --- | ----------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | Review      | wontfix     | The test-only cuts measured no gain; the cuts that would need upstream, production or restructure changes, which the brief sends to the owner (options above) |
| R2  | Review      | fixed       | Ticket 907 now cites lines 66–76 and 85–91, gives the measured 17.1 s to 0.6 s, and says no per-ranking time was measured                                     |
| R3  | Review      | fixed       | This file's "What was tried and dropped" section                                                                                                              |
| T1  | Test review | wontfix     | Not in this diff; filed as `.scratch/carry-forward/issues/908-test-that-candidate-sims-run-in-parallel.md`                                                    |
| T2  | Test review | wontfix     | The test fails loudly on a rename, and nothing the sim runner sees marks a partner-choice sim (`set-bonus-gear.ts:274-291`)                                   |

## Notes

- Merging needs the owner (reviewer's verdict, R1): the branch leaves out the
  cut the request was for.
- In some busy-box runs one upstream file failed in both the before and the
  experiment copies, without the tab's tests in the run. The reviewer saw
  `ui/canonical_classes.test.ts` fail on `EAI_AGAIN api.github.com` and then
  a 40 s hook timeout: the sandbox has no network for it. Not this branch.
