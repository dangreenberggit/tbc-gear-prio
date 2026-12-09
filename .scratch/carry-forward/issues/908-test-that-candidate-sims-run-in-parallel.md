Status: open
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
