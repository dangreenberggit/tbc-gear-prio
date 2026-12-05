# Pre-merge review — chore/middle-branch-stage-1

Diffed against: our repo `dev...chore/middle-branch-stage-1` (base
`bc434a2b`, one commit after the squash), and the fork `e54e45293..955b1e5c7` on fork branch
`chore/middle-branch-stage-1`, pushed to `origin` (`dangreenberggit/tbc-new`).
For every file in the fork diff, `git cat-file -e upstream/master:<file>`
failed, so no upstream wowsims file changed.

What the branch is for: stage 1 of removing the fork's middle branch
`upgrades-tab-pr` (the owner approved a staged removal, option B). The
background is `.scratch/agent-reports/2026-12-05-general-task-pr-branch-layout.md`
(gitignored, in the main checkout). Stage 1 moves the equip-eligibility
exporter out of the fork, deletes the replay runner and its two link flags,
fixes one provenance line and closes ticket 906. It also makes the fork-tests
gate run upstream's `ui/canonical_classes.test.ts` on its own: inside the
parallel run its 40 s `beforeAll` failed 5 of 5 `--check-only` runs at load
25 to 27 on 20 cores, which blocked this branch's merge check.

Reports (gitignored, in the pair's `.scratch/agent-reports/`):

- the review `2026-12-05-general-task-middle-branch-s1-pre-merge-review.md`;
- the test review `2026-12-05-general-task-middle-branch-s1-test-review.md`;
- the gate change's review `2026-12-05-general-task-fork-tests-gate-review.md`
  and test review `2026-12-05-general-task-fork-tests-gate-test-review.md`.

## What changed

| Where                                | Change                                                                                                                                                                                                                                                                                                                                |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Fork `955b1e5c7`                     | Deletes `ui/features/upgrades/tools/` (the exporter and its Node harness), `model/replay_run.ts`, `utils/run_fn_for_flags.ts` and their tests, and the `upgrades-runner` and `iterations` link flags. `fetchFixture` and `fixtureUrl` go too; the runner was their only caller. `?upgrades-dev`, the cap and the fixture loader stay. |
| `scripts/equip-eligibility/`         | The exporter, now here. It still runs with the fork root as its working directory. `tsconfig.json` type-checks it against the fork's types.                                                                                                                                                                                           |
| `scripts/check_equip_eligibility.py` | Runs the exporter from its new home, and type-checks it first (review R1).                                                                                                                                                                                                                                                            |
| `scripts/check_fork_tests.py`        | Runs the fork's suite with `--exclude=ui/canonical_classes.test.ts`, then that file alone. The gate passes only if both pass; the ok line counts both. The upstream file is unchanged. `scripts/check_fork_tests_runs.py` (`pnpm fork-tests:unit:check`, in `verify:steps`) checks this with a stub vitest.                           |
| Lock and data                        | `data/wowsims-fork.lock.json` pins `955b1e5c7` on `chore/middle-branch-stage-1`, `pushed: true`. `data/sim-implemented-effects.json` follows. `data/equip-eligibility.json` was regenerated: same ids, new `_comment` path and `generatedFrom.commit`.                                                                                |
| Docs                                 | `docs/fork-provenance/data.md` (the exporter's move; `282d7b77c` is kept by the tag `upgrades-tab-pre-react`), `docs/fork-upstream-touchpoints.md`, `docs/agents/upstream-catch-up.md`, two tab-harness header comments, an `assemble_universe.py` docstring.                                                                         |
| Ticket 906                           | Closed: merged to dev as `bc434a2b`.                                                                                                                                                                                                                                                                                                  |

## Check output

`node --version` printed v22.23.2 in every shell.

- **Fork, at `955b1e5c7`:**
  - `npm run type-check`: rc=0.
  - `npx oxlint --max-warnings 0 ./ui`: rc=0.
  - `npx oxfmt . --check`: rc=0, "All matched files use the correct format".
  - `node ui/testing/tailwind/canonical-classes.mjs`: `Total: 0`.
  - `npx vitest run ui/features/upgrades ui/app/tabs`: `Test Files 110 passed (110)`, `Tests 1129 passed (1129)`. At `e54e45293`: 112 files, 1140 tests.
- **`pnpm verify`:** rc=0, `gates: 1551 ran, 0 skipped`, including `equip eligibility check ok: exporter type-checks; 18 specs match the fork at 955b1e5c732a; slug map total and injective`.
- **Exporter from its new home:** the README command and the `docs/agents/upstream-catch-up.md` command both wrote output byte-identical to the committed `data/equip-eligibility.json`.
- **`pnpm pointers:check`:** `281 checked, 0 dead, 0 style`.
- **After the fork-tests gate change, `pnpm verify`:** rc=0, `gates: 1552 ran, 0 skipped`, including `fork tests check ok at fork commit 955b1e5c732a: vitest run, whole suite but ui/canonical_classes.test.ts (Test Files 375 passed (375); Tests 3077 passed (3077)); ui/canonical_classes.test.ts alone (Test Files 1 passed (1); Tests 2 passed (2))`. One earlier standalone run of the gate failed with the lone file's hook timeout; at its end `/proc/loadavg` read `25.60 16.69 13.74 25/1119`, after the parallel run had finished, so other work on the machine was using the CPUs.

## Disposition

| ID  | Axis   | Disposition | Ticket / note                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| --- | ------ | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| R1  | Review | fixed       | The moved exporter was no longer type-checked: the fork's type-check covered it, this repo's `tsc --build` does not. Before: dev's check (with only `TOOLS_DIR` moved) passed, rc=0, with `const typeProbe: number = 'not a number';` planted in the exporter. After: `scripts/equip-eligibility/tsconfig.json` and `type_check_exporter()` make `pnpm equip-eligibility:check` exit 1 and print `export_equip_eligibility.mts(18,7): error TS2322`. Without the probe it passes. A fresh agent re-ran both. |
| R2  | Review | wontfix     | `docs/adr/0029-...md:39` names an older exporter path. An ADR records the decision as made; that path was already out of date before this branch, and `pnpm pointers:check` does not read it.                                                                                                                                                                                                                                                                                                                |
| N1  | Review | fixed       | The touchpoints doc had dropped the owner's ruling that is the reason the file-upload box stays. Restored: "Unused dev features: ignore them".                                                                                                                                                                                                                                                                                                                                                               |
| T8  | Tests  | wontfix     | `DEV_LINK` in `hooks/useUpgradesStore.ts:20` has no test. It had none before this branch either; a test would stub the env, set the URL and re-import the module for one line of wiring.                                                                                                                                                                                                                                                                                                                     |
| G1  | Review | wontfix     | The check does not pin that the lone file runs after the parallel run. Each run is its own process and both must pass, so the order does not change the result.                                                                                                                                                                                                                                                                                                                                              |
| G2  | Review | wontfix     | The gate's comment says "load 25" where the measurements were 25 to 27. Not wrong enough to matter.                                                                                                                                                                                                                                                                                                                                                                                                          |
| T9  | Tests  | fixed       | Nothing checked that a failing parallel run fails the gate. Added that case to `check_fork_tests_runs.py`. Before: a copy of the gate that ignores the parallel run's exit code passed the old check; the new case prints `the parallel run failing must give rc 1, got 0`, rc=1. After: on the real gate it prints `ok`, rc=0.                                                                                                                                                                              |

## Notes

- **Test review verdicts T1 to T7** are all keep: each kept or rewritten test fails when its source is broken (eight mutations, listed in the test review).
- **Merge order of saved settings and the link** (test review, M3) is untested since the iterations-link test went. It no longer matters: saved settings never hold `candidateCap`, and the link now holds only `candidateCap`.
- **Lock `branch` field.** It names `chore/middle-branch-stage-1`, where `955b1e5c7` lives. Dev's lock named `chore/906-strip-tab-comments`, and the main checkout's fork is on `feat/upgrades-tab-react`, which does not contain `955b1e5c7` yet. Fast-forwarding `feat/upgrades-tab-react` is left to the merge.
- **Not checked in a browser:** the tab with the runner gone. The tab now always calls `rankForPlayer`, which was already the path when no runner flag was set.
- **Beyond the request,** all small and following from it: the `fetchFixture`/`fixtureUrl` deletion, the exporter README rewrite, and the type check (R1).
