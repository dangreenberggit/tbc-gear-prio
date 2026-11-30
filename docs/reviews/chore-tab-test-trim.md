# Pre-merge review — chore/tab-test-trim

Reviewed range: main `a39e4859..6241096f`, fork `test/tab-test-trim`
`eb0c8155d..36c29f81c`. Fixes for this review: main `6241096f..8e462d6f`,
fork `36c29f81c..817640964`, checked below under `## Fix check`. The last
main commit adds only this file.

The branch answers the owner's worry that the Upgrades tab has too many
tests. It applies § 4 of the audit
`.scratch/agent-reports/2026-11-29-general-task-tab-test-audit.md` (main
checkout, gitignored), which the owner approved: about 20 tests cut as
coupled to internals, tautological or redundant, and the option
pass-through tests in `model/run.test.ts` replaced by
`model/run_engine.test.ts`, which runs `rankForPlayer` over the real engine
with a fake runner. The session that sent the review asked two questions:
did any deletion lose coverage that no remaining test checks, and does
`run_engine.test.ts` really fail when run options are dropped.

Dispatch: an adversarial reviewer and a Standards + Spec reviewer
(`code-review` skill), each `general-task` on Opus with fresh context, run
in parallel. The domain axis does not apply: the diff changes tests only,
and the set-bonus figures in `run_engine.test.ts` come from the fake model
in `testing/set_bonus_scenario.ts`, not from game data. Its item ids are
used only to find set membership in the test database, where a wrong id
fails the test. Full reports (gitignored, in the pair
`/home/daniel/Code/lulz/tbc-wt/tab-test-trim`):
`.scratch/agent-reports/2026-11-29-general-task-tab-test-trim-adversarial.md`,
`...-standards-spec.md`, and the fixer's `...-fixes.md`.

## Answers to the two questions

- **Lost coverage: yes, before the fixes.** Mutations of `model/run.ts` that
  failed the suite at `eb0c8155d` passed at `36c29f81c`: the page's phase,
  the pool phase, prune and the selected gear-set items, the sim database,
  a dropped candidate cap, and concurrency (A1 to A5). In
  `components/ResultsPanes/ResultsPanes.tsx`, putting below-cutoff BiS-list
  rows in the export also passed (A6). Every other deletion is still
  covered: for each, the adversarial reviewer broke the source in a copy
  and named the remaining test that failed. The two render-count guards
  that went (`UpgradesTabBody` run card, `useResultsTable` counter) are now
  unchecked by design: audit item 9 cut them because neither commit
  recorded a measured slowdown.
- **`run_engine.test.ts`: partly, before the fixes.** It failed when the run
  dropped set-bonus measurement, the set screen, iterations, the store, the
  item EP or the skeleton. It did not fail for the phase, prune, selected
  items, the sim database, concurrency or a dropped cap (its pool of 7 sat
  under a cap of 10). Its figures are hand-worked from the model (390 =
  3·100 + 50 + 80 − 40), not recomputed by the code under test, and its
  name matches its assertions. After the fixes, every one of those
  mutations fails a test.

## Adversarial

- **A1.** `model/run.ts:79,97,122`: the page's phase was unchecked. Input
  phase 5, input phase 1 and pool phase 5 each passed 1194/1194.
- **A2.** `model/run.ts:124-125`: prune and the selected gear-set items were
  unchecked through the run. `settings_pool.test.ts:134` tests the pool
  function, not that the run passes the settings. Forcing either off
  passed.
- **A3.** `model/run.ts:127`: the sim database was unchecked; dropping it,
  or giving the resolver an empty skeleton, passed.
- **A4.** `model/run.ts:99`: dropping `candidateCap` passed.
- **A5.** `model/run.ts:128`: concurrency 1, or dropping it, passed. Speed
  only, no figures change.
- **A6.** `components/ResultsPanes/ResultsPanes.tsx:43`: exporting
  below-cutoff BiS-list rows passed; the deleted test "shows a BiS-list row
  below the cutoff … and leaves it out of the counts and the export" was
  the only check of the export half.

## Standards + Spec

All ten § 4 items are applied. The three departures (item 1 kept two
progress tests and added one for the preparing stages; item 3 dropped the
whole tab-label line at base `:181`; item 9 kept the one guard whose commit
`6379f9c44` measured 300 ms per prune toggle) are inside what the audit
allowed. No changed fork file exists on `upstream/master`. The re-pin
follows `docs/agents/paired-worktrees.md` § Re-pin after a fork change.

- **S1.** `.scratch/carry-forward/issues/888-…md:37` (commit `6241096f`):
  the edit rewrote the problem list of a ticket closed on 2026-11-19, and
  its closing note still counted "the popover snapshot: 16".
  `docs/agents/issue-tracker.md:10`: comments append to the bottom.
- **P1.** Item 7: merging the `run.test.ts` option tests into
  `run_engine.test.ts` dropped the checks on `candidateCap`, concurrency and
  the sim database. Same gap as A3 to A5, found by search.

Added beyond § 4, all in its intent: `run_engine.test.ts` checks more than
the one figure the audit asked for; a new preparing-stages test in
`utils/format.test.ts`; three renames so test names match what is left;
the ticket 888 edit (S1).

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                                                                                                                                  |
| --- | ----------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| A1  | Adversarial | fixed       | `run_engine.test.ts` "ranks at the page’s phase, with the BiS lists of the pool built for that phase" fails on input phase 5 (`expected 5 to be 3`), 1, and pool phase 5                                                                                                       |
| A2  | Adversarial | fixed       | `run_engine.test.ts` "with prune on, ranks only the pool items in the selected gear sets" fails on prune off and on empty selected items                                                                                                                                       |
| A3  | Adversarial | fixed       | `run_engine.test.ts` "sends each sim with the page’s item database, running as many sims at once as the runner allows" fails on a dropped resolver and an empty skeleton (`expected undefined to deeply equal [ 22831 ]`); the test now runs the real `simDatabaseResolverFor` |
| A4  | Adversarial | fixed       | `run_engine.test.ts` "ranks no more pool items than the candidate cap" fails on a dropped cap (`expected [ …(7) ] to have a length of 3 but got 7`)                                                                                                                            |
| A5  | Adversarial | fixed       | same test as A3; fails on concurrency 1 and on a dropped concurrency (`expected 1 to be 3`)                                                                                                                                                                                    |
| A6  | Adversarial | fixed       | `ResultsPanes.test.tsx` "leaves a BiS-list row below the cutoff out of the export" fails when the export takes BiS-list rows below the cutoff                                                                                                                                  |
| S1  | Standards   | fixed       | main `1c4f8283`: the problem list is restored and a dated note under `## Comments` says the snapshot is gone                                                                                                                                                                   |
| P1  | Spec        | fixed       | same tests as A3 to A5                                                                                                                                                                                                                                                         |

## Fix check

A fresh agent (Sonnet; the GLM worker failed with an expired API key)
copied the fork at `817640964` to a throwaway folder, made each of 11
mutations by hand, and restored the file before the next:

- On the real source, the two test files: `Tests 16 passed (16)`, before
  and after the mutations; `diff -r -q` against the pair's `ui/` printed
  nothing.
- M1 to M11 (input phase 5 and 1, pool phase 5, prune off, empty selected
  items, sim database dropped, empty skeleton, cap dropped, concurrency 1,
  concurrency dropped, export with BiS rows below the cutoff): each printed
  `Tests 1 failed | 15 passed (16)`, M6 `2 failed | 14 passed (16)`, with
  the expected test failing.
- Full tab suite at `817640964`: `Test Files 112 passed (112)`,
  `Tests 1199 passed (1199)`, rc=0 (1214 at `eb0c8155d`, 1194 at
  `36c29f81c`).
- The fixer, after the re-pin at `8e462d6f`: `pnpm verify` printed
  `gates: 1549 ran, 0 skipped`, layout skipped (source unchanged), rc=0;
  fork `tsc --noEmit` rc=0, `oxlint --max-warnings 0` rc=0, `oxfmt --check`
  clean.

## Notes

- The pool-phase check is close to an argument check: the `poolFor` mock
  tags Thunderheart rows with `P{phase} BiS`. The engine filters entries by
  `input.maxPhase` again (`engine/rank-setup.ts:265`), so in the real code
  the pool phase shows only in which phase's BiS lists tag the entries.
  That is the effect a player sees, so the test checks it there.
- The concurrency check depends on each fake sim waiting one timer tick;
  the fixer ran the two files six times with the same result.
- The implementer's summary said "Dropping any of those options makes it
  fail" of `run_engine.test.ts`; at `36c29f81c` that was true only of the
  options it named (set-bonus measurement, set screen, runner, store,
  iterations). The audit's verdicts on `run.test.ts:106`, `:123`, `:291`
  and the export half of `ResultsPanes.test.tsx:158` were wrong about
  redundancy; the fixes restore those checks through behaviour, not
  through mocked-call arguments.
- `run_engine.test.ts:41` says "after the imports below have run" while the
  imports sit above it. Wording only; left as is.
- Gaps that existed before the branch (spec mapping, the progress tracker's
  concurrency, the abort listener, run duration, four popover and BiS-only
  changes) are out of this branch's scope.
