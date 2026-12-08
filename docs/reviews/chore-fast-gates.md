# Pre-merge review — chore/fast-gates

Diffed against: our repo `0c3cf63d..HEAD` (`0c3cf63d` is `dev` when the
branch was made). The fork is not touched (the pair's fork stays at the pin).
Round 1 below covers `1449ab9a`; round 2, at the end, covers the merge-run
cuts after it (`1449ab9a..HEAD`).

What the branch is for: the gate fixes the owner approved on 2026-12-08, in
`.scratch/agent-reports/2026-12-08-tab-first-and-fast-gates.md` (gitignored,
in the orchestrating session's checkout). D2, "Do the small gate fixes now
(P1, P2, P3, P5, and P4's inert-paths bucket)?": "yes, we may not even do 1
until after the PR so it doesnt slow it down". D3, "Take the old-pipeline
steps out of verify now (P6)? keep the code, run those checks on demand":
"yes thats the right attitude".

Reports (gitignored, `.scratch/agent-reports/` of the orchestrating checkout):
`2026-12-08-general-task-fast-gates-review-{adversarial,standards-spec,tests}.md`,
the fix check `2026-12-08-general-task-fast-gates-fix-check.md`, and the
build report `2026-12-08-general-task-fast-gates-build.md`.

## What changed

| Piece | Change                                                                                                                                                                                                                                                                                |
| ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| P1    | `scripts/verify_cache.mjs` leaves empty sandbox stub files (the `SANDBOX_STUBS` list in `scripts/check_merge_ready.py`, read at load), device files, root `.env` and `.env.*`, and `.devflow/` out of the pass-cache key.                                                             |
| P2    | The fork lock's `pushed` value is left out of the key, so the push after the bookkeeping commit hits the cache.                                                                                                                                                                       |
| P3    | `scripts/merge_to_dev.py` no longer commits a layout-lock advance; it stops and asks for the commit. The layout lock is an inert path, so the rerun runs only `format:check`.                                                                                                         |
| P4    | When only inert paths (`.scratch/`, root `README.md`, `PLAN.md`, `PLAN-REVIEW.md`, `CONTEXT.md`, `docs/**/*.md` outside `agents/`, `fork-provenance/`, `reviews/`, and the layout lock) changed since a full pass, `scripts/run_verify.mjs` runs only `format:check` and stamps that. |
| P5    | `scripts/verify_summary.mjs` prints each step's wall time and the total.                                                                                                                                                                                                              |
| D3    | `pnpm verify:pipeline` runs 18 old-pipeline steps (`typecheck:pipeline`, `test:pipeline` and 16 checks) on demand; `verify:steps` and CI leave them out. `PIPELINE_TESTS` in `vitest.config.ts` names the pipeline test files one by one, so a new test runs in verify by default.    |
| Docs  | `docs/workflow.md` (loop step 3, gates table, CI), `docs/agents/paired-worktrees.md` step 1, `docs/agents/upstream-catch-up.md`. The moved checks' docstrings and the 44 generated `data/pool-listings/*.md` headers now name `pnpm verify:pipeline`.                                 |

## Check output

`node --version` printed v22.23.2 in every shell.

- `pnpm verify` on `b1120511`: `gates: 293 ran, 0 skipped`, rc=0, stamp written.
- `pnpm verify` on `906d3b54` (fix check agent): ran in full, `gates: 307 ran, 0 skipped`, fork `Tests 3221 passed (3221)`, `pass stamp written`, rc=0.
- `pnpm exec vitest run scripts/ packages/core/test/two-hop-tier-maps.test.ts`: `Test Files 13 passed (13)`, `Tests 245 passed (245)`, rc=0.
- `python3 scripts/check_merge_to_dev.py`: `merge_to_dev.py checks ok (32 checks)`.
- `vitest list --filesOnly`: default 20 files, pipeline 60, none in both.
- Live inert runs (a `CONTEXT.md` edit, restored afterwards): a badly formatted edit printed `running format:check only` and rc=1; a good edit printed `format:check passed (2.8s)`, stamped, and the next run printed `verify: cached -- these inputs passed format:check at ... and the rest in full at ...`.
- `pnpm verify:pipeline` on `906d3b54`: rc=0 (Notes).

## Findings

- **A1 (adversarial) / P2 (spec).** A layout-lock advance stopped merge-to-dev after a full verify, and committing the lock changed the key, so the rerun paid a second full verify.
- **A2 (adversarial).** The inert route skipped the build-outputs comparison, so it could stamp a `dist` that changed while `format:check` ran.
- **A3 (adversarial) / test gap 2.** No check failed when `merge_to_dev.py` stopped passing the layout refusal to the gate (mutation `on_baseline_advanced=None` passed 31 checks).
- **S1 (standards).** `scripts/check_layout_gate.py` comment still said the advance is persisted before the caller continues.
- **S2 (standards).** Twelve moved checks' docstrings and 44 generated pool listings said "in `pnpm verify`".
- **S3 (standards).** `docs/workflow.md`: the gates table said `format:check` reads no paths; the loop-step-3 trigger needed reading 18 scripts.
- **S4 (standards).** `docs/workflow.md` CI section said CI "does not test the old CLI pipeline"; CI still typechecks and lints it and runs the proto regen diff.
- **P1 (spec).** The two-hop tier-map tests (inputs of `data/two-hop/tier-exchange.json`, the file the tab bundles) moved out of verify with `pool-hardening.test.ts`.
- **P3 (spec).** The second dev push stays; P2 makes its verify a cache hit instead of the push-first doc step the owner was shown.
- **T1 (tests) `verify_cache.test.mjs` ignored-file cases.** The two "ignored" cases used untracked files.
- **T2 (tests) SANDBOX_STUBS test.** It checked two paths; a parser dropping an entry passed.
- **T3 (tests) `verify_summary.test.mjs` "prints no times when none are given".** Delete verdict.
- **T4 (tests) test gap 1.** Nothing kept the vitest split true; a new core test file would silently become pipeline-only.
- **T5 (tests) test gaps 3 and 4.** No test drives `run_verify.mjs`'s `times` and `runInert` wiring.
- **T6 (adversarial note) / test gap 5.** Nothing ties the inert list to what the steps read.

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                                                                                                                                |
| --- | ----------- | ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1  | adversarial | fixed       | `data/wowsims-fork-layout.lock.json` is in `INERT_FILES` (only `merge_to_dev.py` and `check_layout_gate.py` read it). Test: the inert `it.each` row; red on `b1120511`, green on `906d3b54` (fix check item 1).                                                              |
| A2  | adversarial | fixed       | The inert route compares every part, build outputs included. Test "leaves no stamp when a build output changed while format:check ran"; red/green (fix check item 2).                                                                                                        |
| A3  | adversarial | fixed       | `check_layout_advance_stops_a_real_run_but_not_a_check` in `scripts/check_merge_to_dev.py`; red under `on_baseline_advanced=None` (fix check item 3).                                                                                                                        |
| S1  | standards   | fixed       | Comment rewritten in `scripts/check_layout_gate.py`.                                                                                                                                                                                                                         |
| S2  | standards   | fixed       | Docstrings point at `pnpm verify:pipeline`; `python scripts/check_pool_completeness.py` regenerated the 44 listings (only the header line changed, `git diff` 44+/44-).                                                                                                      |
| S3  | standards   | fixed       | Gates table: "paths that only `format:check` reads"; step 3 names `apps/web`, `packages/core/src`, `data/` and the `PIPELINE_TESTS` files.                                                                                                                                   |
| S4  | standards   | fixed       | CI section now says only "It does not run `pnpm verify:pipeline`."                                                                                                                                                                                                           |
| P1  | spec        | fixed       | The block moved to `packages/core/test/two-hop-tier-maps.test.ts`, which runs in the default run (`vitest list`: in the default 20, not in the pipeline 60; `Tests 12 passed`).                                                                                              |
| P3  | spec        | wontfix     | Same saving by another route: the push's verify is a cache hit. Push-first cannot work in a pair (`docs/agents/upstream-catch-up.md`: the lock's `branch` gets the fork commit only at landing). Told to the owner in the build report.                                      |
| T1  | tests       | fixed       | Each case writes `.git/info/exclude`; red when the ignored part is emptied (fix check item 4).                                                                                                                                                                               |
| T2  | tests       | fixed       | Compares the whole list with Python's `check_merge_ready.SANDBOX_STUBS`; red when one entry is dropped (fix check item 5).                                                                                                                                                   |
| T3  | tests       | fixed       | Test deleted.                                                                                                                                                                                                                                                                |
| T4  | tests       | fixed       | `PIPELINE_TESTS` lists files one by one; `scripts/vitest_split.test.mjs` fails on a listed file that does not exist (fix check item 6).                                                                                                                                      |
| T5  | tests       | wontfix     | `run_verify.mjs` is the entry point; the live runs above show an inert failure returns rc=1 and an inert pass stamps and then hits the cache, and the step-time block is in the `b1120511` verify log. A driver test would rebuild the whole runner for two lines of wiring. |
| T6  | adversarial | wontfix     | A design limit, written in `inertPath`'s JSDoc. CI keeps no cache and runs every step, so a stale inert pass cannot reach a merged CI result.                                                                                                                                |

## Notes

- **Merging needs the owner** (all three reviewers): D3 takes 18 steps and 60 test files out of local verify and CI; the owner approved the direction, not the list. The list with evidence is in the build report.
- `pnpm verify:pipeline` on `906d3b54`: `Test Files 60 passed (60)`, `Tests 1271 passed | 2 todo (1273)`, every check printed ok, `upstream drift check ok: in sync with the pin`, rc=0.
- `sim-implemented-effects:check` is in `verify:pipeline` now, so a re-pin that skips `pnpm sim-implemented-effects:generate` passes `pnpm verify`. Only pipeline code reads `data/sim-implemented-effects.json`. The re-pin steps (`AGENTS.md`, `docs/agents/paired-worktrees.md`) still say to run it; changing `AGENTS.md` needs the owner.
- CI no longer sets `GH_TOKEN` (only the moved `upstream-drift:warn` used it). CI still runs the proto regen diff, which local verify does not; that predates the branch.
- `SANDBOX_STUBS` grew by 13 names; the list also feeds merge-ready's and merge-to-dev's clean-tree check, so empty files at those paths no longer count as work there.
- `merge_named` no longer accepts a branch that gained a lock-only commit while the gates ran (follows from P3).
- The SANDBOX_STUBS test calls `python`, as `package.json` scripts do.

# Round 2: the merge-run cuts (`1449ab9a..HEAD`)

What the round is for: the cuts in plan § 2 of
`.scratch/agent-reports/2026-12-08-general-task-cut-merge-runs.md`
(gitignored, orchestrating checkout), with the owner's answers of
2026-12-08. C13: "i dont know why youd pick 72 instead of 73 when 73 is the
most likely choice. lets stick with 73". C15: "yes. different specs
shouldn't change the ui". The skill edit: "sure".

Reports (same folder): `2026-12-08-general-task-merge-cuts-review.md`,
`2026-12-08-general-task-merge-cuts-test-review.md`, the fix check
`2026-12-08-general-task-merge-cuts-fix-check.md`, and the build report
`2026-12-08-general-task-merge-cuts-build.md`.

## What changed (round 2)

| Piece | Change                                                                                                                                                                                                                                                                             |
| ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| C1    | The desktop goldens and `data/wowsims-fork-desktop.lock.json` are inert paths; `INERT_READERS` (`format:check`, `desktop-gate:unit:check`) run when only inert paths changed.                                                                                                      |
| C2    | `fork-lint:check` and `fork-tests:check` get their own pass stamps, keyed on the fork commit and tree, the fork's inputs, the keyed environment and the step's `package.json` command, and used only when the fork is at the lock's commit.                                        |
| C3    | A green default desktop-gate run on a clean, unmoved fork writes `data/wowsims-fork-desktop.lock.json` (fork commit, goldens digest, specs, cpuCount, time). A red run prints when that commit last passed with today's goldens.                                                   |
| C4    | `pnpm desktop-gate:check --accept-last` copies the last run's rows into the goldens without a rerun, and refuses a run that was not built, used `--serve-args`, was at another fork commit, phase or cap, ran on a dirty fork, or failed the byte check.                           |
| C6    | `build_user_bundle` runs `make proto go-to-ts`, then `make -q` on the bundle stamp, and rebuilds the user bundle (fixture flag dropped) only when it is stale.                                                                                                                     |
| C9    | The layout harness removes the bundle stamp before its fixture build, so the next `make wowsimtbc` never packages a fixture bundle.                                                                                                                                                |
| C13   | `fork-set-net` keeps level 73 and every assertion; its stats read now returns the gear's own hit rating (`gearHitStats` in `packages/core/test/fork-engine-harness.ts`), so the engine stops rebuilding layouts for a hit change no gear has. It throws on a request with no gear. |
| C15   | Layout check 17 (the popover hover) runs on `mock-set-bonus.json` and `mock-long-names.json`, or on the fixture asked for; the run fails at a width where no fixture measured.                                                                                                     |
| Skill | `data-pipeline-work` (both copies) points rep-table checks at `pnpm verify:pipeline`, as the owner approved.                                                                                                                                                                       |
| Docs  | `data/desktop-gate/README.md` states the lock and `--accept-last`.                                                                                                                                                                                                                 |

## Check output (round 2)

`node --version` printed v22.23.2 in every shell.

- `pnpm verify` on `7a291d6a`: rc=0, `gates: 331 ran`, wall 243.2 s (log
  `/tmp/claude-1000/mc/m3-run1.log`). After a main-only edit: 152.4 s, both
  fork steps cached (`m3-run2.log`).
- `node --version; pnpm exec vitest run scripts/verify_cache.test.mjs`:
  `Tests 142 passed (142)` (fix check).
- `python3 scripts/check_desktop_tab_verdict.py`:
  `check_desktop_tab_verdict.py ok (76 verdict cases, 4 gated specs)`.
- `python3 scripts/check_merge_to_dev.py`: `merge_to_dev.py checks ok (32 checks)`.
- `fork-set-net`: 12/12 in 82.09 s after the last fix (`setnet-fix.log`).
- Layout harness: pass, 95.95 s (`layout-after.log`); with the popover
  fixtures renamed away, check 17 fails at all 4 widths (`layout-red.log`).
- `GOFLAGS=-buildvcs=false pnpm desktop-gate:check` on `98668fe4`, with a
  stale bundle: rc=0, `desktop-gate: PASS (ret PASS, mage PASS, rogue PASS,
enh PASS).`, wall 152.01 s, lock recorded (`desktop-final.log`).

## Findings (round 2)

- **F1 (review).** The fork-step key left out the step's `package.json`
  command, so a changed command passed from an old stamp.
- **F2 (review).** The layout harness removed the bundle stamp after its
  fixture build, so a build that died halfway left a fixture `dist` that
  `make` counted as fresh.
- **T-fix (test review #4).** The inert test rebuilt its expected text from
  `INERT_READERS`; dropping `desktop-gate:unit:check` from it passed.
- **Q-target (test review #17 nit).** The bundle fake recorded any `make -q`
  as one line, so a wrong stamp target passed.
- **G-empty (test review #23 nit).** `gearHitStats` read a request with no
  gear as zero hit instead of failing.
- **R-doc (review note).** The README listed fewer lock and `--accept-last`
  conditions than the code has.
- **N-digest (test review gap).** No test pins `goldens_digest` against a
  real repo path.
- **N-accept (review state map).** `--accept-last` ignores
  `--update-golden`, `--no-build`, `--serve-args` and `--bytes-only`
  without saying so.

## Disposition (round 2)

| ID       | Axis   | Disposition | Ticket / note                                                                                                                                                       |
| -------- | ------ | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| F1       | review | fixed       | Key holds the command; test "misses after the step's command in package.json", red on `ae186bca~1`, green at HEAD (fix check item 1).                               |
| F2       | review | fixed       | `rmSync` moved before the fixture build; live run with a failing build: stamp present before the fix, absent after (fix check item 4).                              |
| T-fix    | tests  | fixed       | Literal strings `running format:check, desktop-gate:unit:check only.`; red under `INERT_READERS = ["format:check"]` (fix check item 2).                             |
| Q-target | tests  | fixed       | The fake keeps the target and compares with `QUERY`; red under a wrong target (fix check item 3).                                                                   |
| G-empty  | tests  | fixed       | Throws "the stats read found no gear in the request"; `tsc --build` rc=0, fork-set-net 12/12 (fix check item 5, `setnet-fix.log`).                                  |
| R-doc    | review | fixed       | `data/desktop-gate/README.md` now lists every flag that stops the lock write and every refusal of `--accept-last`.                                                  |
| N-digest | tests  | wontfix     | The committed lock's digest matched the goldens at HEAD when the reviewer imported `goldens_digest` (review, Check output), and each green default run rewrites it. |
| N-accept | review | wontfix     | Those flags change only a real run; `--accept-last` makes none, so ignoring them changes no output.                                                                 |

## Notes (round 2)

- **Merging needs the owner** (review): a substantial new flow and data
  shape (`--accept-last`, the desktop lock, `build_user_bundle`, about 750
  lines); C15 runs check 17 on 2 of 11 fixtures (owner-approved); and C13
  was built as a realistic hit read at 73, which the owner has not seen.
  It changes no assertion and saves about 90 s, not the planned 150-180 s.
- **Commits drop the prettier cache.** `.lintstagedrc` runs
  `prettier --ignore-unknown --write` with no `--cache`, and prettier then
  deletes its cache file, so the first `format:check` after any commit
  takes about 23 s instead of about 3 s. Adding `--cache` there would keep
  it; not built on this branch.
- Review notes kept without a fix (no evidence of harm): `node_modules`
  is keyed only by `.package-lock.json`; fork step stamps are not pruned;
  `forkClean` is sampled at start and accept only; no test pins
  `gearHitStats`'s offsets (a mistake would make the file slow, not red).
