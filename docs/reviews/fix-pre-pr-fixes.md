# Review: fix/pre-pr-fixes (fixes before the wowsims Upgrades tab PR)

The branch carries the plan `.scratch/plans/2026-12-09-pre-pr-fixes.md`
(gitignored, main checkout), as corrected by its review
`.scratch/agent-reports/2026-12-09-general-task-pre-pr-fixes-review.md`. It
answers tickets 526, 908 and 910. The owner's request, 2026-12-09:
"orchestrate a handful of fixes. have an opus xhigh planner figure out the
priority and what's actually good, have a fable reviewer check to make sure its
not overengineering or bloat, and will actually improve the software from the
perspective of a wowsims maintainer."

## Range

- Fork half (`vendor/tbc-new-fork`, branch `fix/pre-pr-fixes`):
  `1106ffd09..c617d622e`.
  - `e8905994b` tests that a run after a Stop and a gear change ranks as a run
    on an empty store does (526).
  - `1bc3feba3` tests that candidate sims and `simEachOnce` run at once (908).
  - `b11c94570` renames `LoggedGear` and `LoggedItem` to `PlayerGear` and
    `PlayerGearItem` (`logged-gear.ts` becomes `player-gear.ts`), and drops
    the unread `'wcl-budget-exhausted'` error kind and `talentPointsByTree`
    (910).
  - `c617d622e` holds the fixes below.
- Main half: the lock re-pin, `data/sim-implemented-effects.json`, the
  `docs/fork-provenance/engine.md` rows, and this file.

No existing wowsims file changes: every fork file touched is under
`ui/features/upgrades/` or is `ui/app/tabs/UpgradesTabBody.test.tsx`, which
`upstream/master` does not have (`git cat-file -e` fails on it).

## Reviewers

Three fresh, read-only Opus `general-task` agents. Full reports (gitignored,
main checkout):

- Adversarial (`.agents/reviews/adversarial.md`, effort xhigh):
  `.scratch/agent-reports/2026-12-09-general-task-pre-pr-fixes-review-adversarial.md`
- Standards + Spec (`code-review` skill):
  `.scratch/agent-reports/2026-12-09-general-task-pre-pr-fixes-review-standards-spec.md`
- Test review (`test-review.md`):
  `.scratch/agent-reports/2026-12-09-general-task-pre-pr-fixes-test-review.md`

No domain axis: no game fact, constant or ranking rule changes, as in
`refactor-rank-split-c.md`.

## Checks

At `b11c94570`, run by the reviewers (each printed node v22.23.2):

- `npx vitest run ui/features/upgrades`: 106 files, 1230 tests passed, rc=0.
- `npm run type-check` and `npm run lint:js` in the fork: rc=0.
- `pnpm engine-port-drift:check`: ok, rc=0. `sha256sum` of the five changed
  ported files matches their new `engine.md` hashes.
- Upstream-file audit: only `ui/app/SimTabsSection.tsx`.

Breaks forced in scratch copies (the pair was not edited):

- `rank-candidates.ts:118` limit forced to `1`: the candidate test fails,
  "expected 1 to be 4"; no other test fails.
- `sim-calls.ts:75` limit forced to `1`: the `simEachOnce` test fails,
  "expected 1 to be greater than 1"; no other test fails.
- Store key that leaves out the legs slot (`seams/sim-runner.ts:50`): the 526
  test fails on its ranking check, at Stop 5 (test reviewer) and at Stop 20
  (re-run after fix P1, in the pair, file restored).
- Store never read (`sim-calls.ts:25`): the 526 test fails at its `runCount`
  check, "expected 60 to be less than 60".

After the fixes, at `c617d622e`: the three touched test files pass (143 tests,
rc=0); `npm run type-check`, `npm run lint:js` and `oxfmt --check` rc=0.
`pnpm verify` in the pair at fork `c617d622e`: rc=0, run in full (319.2 s).

## Findings

- **A1** (adversarial, nit): `ui/app/tabs/UpgradesTabBody.test.tsx:79` still
  stubbed `getTalentTreePoints`, which no tab code reads after `b11c94570`.
- **P1** (spec): `rank_store_faults.test.ts:98` stopped the first run at call
  5, where it shares 1 of 50 sims with the changed run (49 against 50 sims,
  standards-spec probe). The plan asked for a Stop "late enough that the
  stopped run stores sims that the changed run shares". The test name said
  "reusing only the sims both runs share" but checks only "fewer".
- **S1** (standards): the new 908 tests pick sims by private function names in
  the stack (`bestSwapFor`, `simEachOnce`).
- **S2** (standards, nit): the same `stackAtStart.flatMap(...)` filter appeared
  four times in `rank_concurrency.test.ts`.
- **S3** (standards, nit): the setup field is `worn: PlayerGear`, while
  `testing/meta_repair_runs.ts` names its `PlayerGear` local `playerGear`.
- **S4** (standards, nit): the `engine.md` rows for `rank.ts` and
  `rank-setup.ts` got new hashes but no ticket 910 note.

The test review kept all three new tests (keep 3, fix 0, delete 0).

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                                    |
| --- | ----------- | ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1  | Adversarial | fixed       | `c617d622e` drops the stub; `git grep getTalentTreePoints -- ui/features ui/app/tabs` finds nothing (wowsims' own `ui/app/preset_utils.ts:175` still calls it); type-check rc=0. |
| P1  | Spec        | fixed       | `c617d622e` stops at call 20 (41 against 50 sims) and drops "only" from the name; the test still fails with the legs-slot key break.                                             |
| S1  | Standards   | wontfix     | The file already selects sims this way at `:67` and `:74`, the plan asked for it, and a rename fails the test loudly rather than passing it.                                     |
| S2  | Standards   | fixed       | `c617d622e` adds `inFlightWhenSentFrom` in the describe; the four tests pass unchanged.                                                                                          |
| S3  | Standards   | wontfix     | The plan asked for the setup field `worn`; in `meta_repair_runs.ts`, `worn` already names the input list, so the `PlayerGear` local needs another name.                          |
| S4  | Standards   | fixed       | The `rank-setup.ts` row notes the change. The `rank.ts` row is left as is: it is the table's widest row, so any added word re-pads all 49 rows.                                  |

## Notes

- **Naming departs from the plan.** The plan said `WornGear` and
  `worn-gear.ts`; the branch uses `PlayerGear`, `PlayerGearItem` and
  `player-gear.ts`. The `wornGear()` test helper returns `WornSpec[]`, so a
  `WornGear` type would mix the two up (plan review, Slice C). Both reviewers
  judged it better for a wowsims maintainer: it matches `PlayerGearSource`,
  which produces it.
- **526's settings case** ("a setting that affects DPS") rests on the code,
  not on a test: the real runner reads only the request and the options
  (`model/adapters/worker_pool_sim_runner.ts:77-98`), the page skeleton is read
  again on every run (`model/run.ts:65,98`), and the store key is the whole
  request (`model/engine/seams/sim-runner.ts:50-53`).
- **A small behaviour change.** Dropping `talentPointsByTree` also drops its
  "expected 3 talent trees" error. Nothing read the value, and no test covered
  the error.
- This repo's `packages/core` keeps its `LoggedGear` names and its
  `'wcl-budget-exhausted'` kind (`rank.ts:218`); core tests still pass
  `talentPointsByTree` to the fork, which ignores it.
- Nothing was added that the plan did not ask for.

## Does merging need the owner?

No. All three reviewers said so: two tests, a rename and two unused leftovers
removed, all inside the tab's own folder. No UI, copy or flow changes, no
dependency, no weakened check, and the renamed seam and error type are used
only inside the fork.
