Status: closed
Type: task
Origin: test review of branch `chore/tab-test-load`, 2026-12-06 (`docs/reviews/chore-tab-test-load.md`, finding T1)
Blocks: none
Blocked by: none

# Test that the candidate sims and simEachOnce run in parallel

Low priority. It does not block the wowsims PR.

`ui/features/upgrades/model/rank_concurrency.test.ts` checks that four
phases run their sims at the runner's concurrency: replication, the set
screen, the set-bonus values and the partner choice. Two places that also
run sims in parallel have no such test:

- the candidate-sim loop, the phase with the most sims: `dispatchUntilStop`,
  `ui/features/upgrades/model/engine/rank-candidates.ts:108-121`, whose one
  `promisePool` is at `:110`;
- `simEachOnce`, `ui/features/upgrades/model/engine/sim-calls.ts:62`, whose
  `promisePool` is at `:69`.

Line numbers are at fork `1106ffd09` (branch `feat/pr-loc-cuts`). Cut ER S9
(fork `4f4db98bc`) merged the candidate loop's two branches into the one
`promisePool`, so the new test needs only that one path.

The test reviewer forced each one to run one sim at a time, and
`npx vitest run ui/features/upgrades` still passed all tests, rc=0
(`.scratch/agent-reports/2026-12-06-general-task-tab-test-load-test-review.md`,
gitignored, in the main checkout). Both files are in the fork repo
dangreenberggit/tbc-new; neither is in wowsims.

## Task

Add a "runs ... at once" test for each, built like the four in
`rank_concurrency.test.ts`.

## Done when

Each new test fails when its place is forced to run one sim at a time and
passes on the real code, with the command and output for both.

## Closed, 2026-12-09

Verified by: tbc-new-fork@1bc3feba3, `npx vitest run ui/features/upgrades/model/rank_concurrency.test.ts` (from `vendor/tbc-new-fork`)

Two tests in `rank_concurrency.test.ts`: "runs the candidate sims up to the
runner's concurrency at once" and "runs simEachOnce's sims at once". Both use
the file's three-set scenario, as the plan review asked. On the real code the
file passes (12 tests, rc=0). Forced to one sim at a time:

- `rank-candidates.ts:118` limit set to `1`: the candidate test fails,
  "AssertionError: expected 1 to be 4" (1 failed, rc=1).
- `sim-calls.ts:75` limit set to `1`: the simEachOnce test fails,
  "AssertionError: expected 1 to be greater than 1" (rc=1).

Two reviewers repeated both breaks in scratch copies, with the same result and
no other test failing (`docs/reviews/fix-pre-pr-fixes.md` § Checks). The
review's fix `c617d622e` shares the in-flight filter the tests repeat. Landed
on `dev` in tbc-gear-prio@b4f9fbe1.
