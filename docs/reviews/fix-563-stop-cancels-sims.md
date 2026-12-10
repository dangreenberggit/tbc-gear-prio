# Review: fix/563-stop-cancels-sims (Stop cancels the sims in flight)

The branch answers ticket 563
(`.scratch/carry-forward/issues/563-upgrades-stop-aborts-in-flight-sims.md`).
The brief is `.scratch/stage-gate/563-stop-cancels-sims/brief.md` and the
plan, with its state map, is `plan.md` beside it (both gitignored, main
checkout). The owner's request, 2026-12-09, in chat (quoted in the brief):
"q2: yes do this now. we can cancel sims at once, someone cancelling a sim
wants it to stop and cares less about the results --certainly doesnt care
about current sims completing, we just dont want bugs popping up from the
cancellation". The owner said "q3 sure" to adding wowsims' "Sim cancelled"
toast on Stop (`upstream/master:ui/app/individual_sim_ui.tsx:209-215`).

## Range

- Fork half (`vendor/tbc-new-fork`, branch `fix/563-stop-cancels-sims`):
  `c617d622e..8ab163713`, one commit, "Make Stop cancel running sims". It
  squashes the nine reviewed commits (`fecc8d196..dd36a4aba`) plus one test
  rename (below). `git diff dd36a4aba 8ab163713` changes only that test name.
  Pushed to `origin` (dangreenberggit/tbc-new): `git ls-remote origin
fix/563-stop-cancels-sims` prints `8ab1637130c6546bf65c1e8b0c419083a4346a09`.
- Main half: `d4b1f3f4..HEAD`, one commit: the lock re-pin,
  `data/sim-implemented-effects.json`, the layout baseline, the
  `docs/fork-provenance/engine.md` rows, the `Progress` doc sentence in
  `packages/core/src/rank.ts`, `scripts/tab-harness/test-stop.mjs`, and this
  file.

No existing wowsims file changes except the allowed one:
`git diff --numstat --diff-filter=M upstream/master HEAD` in the fork prints
only `6 0 ui/app/SimTabsSection.tsx`.

## Reviewers

Four fresh, read-only reviewers on fork `c617d622e...6ef8bbc08` and main
`d4b1f3f4...bc82898b`, then a fresh check of the fixes on fork
`6ef8bbc08..dd36a4aba` and main `bc82898b..a6726ad4`. Full reports
(gitignored, main checkout, `.scratch/stage-gate/563-stop-cancels-sims/`):

- Adversarial: `review-adversarial.md`
- Domain: `review-domain.md`
- Standards + Spec (`code-review` skill): `review-standards-spec.md`
- Test review: `review-tests.md`
- The fixes, as built: `build-report-toast.md` § Pre-merge review fixes
- Check of the fixes: `review-fix-check.md`

## Checks

By the reviewers, at fork `6ef8bbc08` (each printed node v22.23.2):

- `TBC_VERIFY_FRESH=1 pnpm verify` in the pair: `gates: 332 ran, 0 skipped`,
  rc=0 (adversarial).
- 11 targeted fork test files: 156 passed, rc=0 (standards-spec); 9 files,
  144 passed, rc=0 (domain); 10 files, 155 passed, rc=0 (tests).
- No comment lines added under the fork's `ui/` (grep rc=1).
- The test review forced 28 one-line breaks in a scratch copy; each kept test
  fails on at least one (`review-tests.md`, `review-tests-logs/`).

By the fix check, at fork `dd36a4aba`:

- The 7 touched test files: 127 passed, rc=0.
- `TBC_VERIFY_FRESH=1 pnpm verify` in the pair: fork suite 376 files, 3223
  tests passed; `gates: 332 ran, 0 skipped`, rc=0.
- Every break that the 5 deleted tests caught is still caught by another test
  (step 3 table).

At fork `8ab163713` (land prep, node v22.23.2):

- `npx vitest run ui/features/upgrades ui/app/tabs/UpgradesTabBody.test.tsx`:
  108 files, 1265 tests passed, rc=0, twice. A first run on the busy machine
  had 3 failures whose names were not kept; the two runs after it passed.
- `npm run type-check`, `npm run lint:js`, and `oxfmt --check` on the renamed
  test file: rc=0.
- `pnpm sim-implemented-effects:generate`: "226 implemented, 450 stub-only
  (fork commit 8ab1637130c6…)", rc=0.
- `pnpm layout-gate:check` in the pair: skipped, tab layout source unchanged
  since the last green run (digest e5defa161cd4…), rc=0.
- `TBC_VERIFY_FRESH=1 pnpm verify` in the pair, main `d181492c`: fork suite 376
  files, 3223 tests passed; `gates: 332 ran, 0 skipped`, rc=0.

## Findings

- **F1** (domain): a real sim error after Stop was treated as a cancel.
  `sim-calls.ts` turned any rejection after the abort into the cancel error,
  so an in-flight sim that returned `{error: {type: 0, message: 'panic'}}`
  after Stop showed "Sim cancelled." and dropped the candidate with no note.
  wowsims treats only a non-`ErrorOutcomeError` outcome as a cancel
  (`upstream/master:ui/sim/sim.ts:353-356`).
- **F1 toast** (domain, from the fix check): after Stop, a real error still
  gets no error toast, where with no Stop it gets one. For a baseline error
  the error's own text then reaches only the console.
- **N1** (domain, nit): plan rows 11 and 12 said the toast "matches wowsims'
  toast on every cancelled run", but the tab toasts only on the player's Stop,
  not when a new run or an unmount ends the run.
- **N2** (domain, nit): the adapter test's fake abort reply had
  `message: 'aborted'`; wowsims sends an empty message.
- **S1** (standards): the abort-failure warning in `run.ts:73` began
  `Upgrades:`; every other tab log line begins `[upgrades]`.
- **S2** (standards): `StopRefusedSim` now also covers a sim that started and
  was cancelled, but its name reads as "never started".
- **S3** (standards): the describe "a run that ends in a failure after Stop"
  in `run_session.test.ts` also held tests where the run settles with rows or
  completes.
- **S4** (standards): fork commit `fecc8d196`'s subject, "Stop cancels the
  sims in flight", was not imperative.
- **T1** (tests): "aborts every sim in flight through wowsims' abortType"
  spied on `SimSignalManager.prototype.abortType`, so it failed when the code
  aborted through `signals.abort.trigger()` with the same behaviour.
- **T2–T6** (tests): five tests repeated others, review-tests.md rows #10,
  #16, #18, #29 and #30.
- **A1** (adversarial, state-map gap): a Stop during "assembling", after the
  last abort check, gave `complete: true`, store `done` and no toast, and no
  state-map row said so.
- **X1** (fix check, nit): `run_session.test.ts:293` was named "shows only the
  Sim cancelled toast when no call failed, after Stop, …", but its Stop case
  settles with failed calls.

## Disposition

| ID       | Axis        | Disposition | Ticket / note                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| -------- | ----------- | ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| F1       | Domain      | fixed       | The adapter throws `SimAborted` only for an outcome other than `ErrorOutcomeError`, and the guarded runner turns only `signal.aborted && err instanceof SimAborted` into `SimCancelled` (plan row 17). Tests: `rank_stop_cancels_sims.test.ts` "shows a real sim error that settles after Stop as the same skip note it gives with no Stop" and `worker_pool_sim_runner.test.ts` "rejects a sim wowsims aborted as SimAborted, and a failed sim with its own message". `f1-before.log`: 4 failed, rc=1; `f1-after.log`: 48 passed, rc=0 (`review-fix-check.md` § F1). |
| F1-toast | Domain      | wontfix     | Older than the branch. Commit `2c13aea9d` (ticket 868) added the guard at `run_session.ts:88`, copying wowsims' bulk sim (`upstream/master:ui/features/bulk/model/run.ts:305`, `if (!run.isCancelling && errorMessage)`). Plan row 12b keeps it, and `run_session.test.ts:146` and `:293` pin it. The owner on Stop: "someone cancelling a sim wants it to stop and cares less about the results --certainly doesnt care about current sims completing, we just dont want bugs popping up from the cancellation" (session transcript, 2026-12-09).                    |
| N1       | Domain      | fixed       | Plan row 11 now reads "The toast copies wowsims' cancel toast … but shows only when the player's Stop ended the run"; the lock `_comment` names the same rule. `run_session.test.ts` "shows no Sim cancelled toast for a run that a new run or an unmount ended" pins it (`review-tests.md` #12, `M-unconditional-toast.log`).                                                                                                                                                                                                                                        |
| N2       | Domain      | fixed       | `worker_pool_sim_runner.test.ts:117` and `:182` reply `{ type: ErrorOutcomeAborted, message: '' }`, as wowsims does (`review-fix-check.md` § F1).                                                                                                                                                                                                                                                                                                                                                                                                                     |
| S1       | Standards   | fixed       | `run.ts:73` logs `'[upgrades] aborting the running sims failed'`; `run.test.ts` "a failed abort does not fail the run" checks that exact text. `s1-before.log`: 1 failed, rc=1; `s1-after.log`: 12 passed, rc=0 (`review-fix-check.md` § S1).                                                                                                                                                                                                                                                                                                                         |
| S2       | Standards   | fixed       | Renamed `SimCancelled` across the tab; `grep -rn StopRefusedSim ui/` in the fork prints nothing (rc=1).                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| S3       | Standards   | fixed       | The describe is "how a run settles around Stop" (`run_session.test.ts:164`); its renamed test still fails on the `M-error-toast-after-stop` break (`review-fix-check.md` § S3).                                                                                                                                                                                                                                                                                                                                                                                       |
| S4       | Standards   | fixed       | The fork branch is squashed into `8ab163713`, "Make Stop cancel running sims".                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| T1       | Tests       | fixed       | The spy is gone; the test is "rejects every sim in flight when the runner aborts" and checks `rejects.toBeInstanceOf(SimAborted)`. `M-trigger-directly.log`: 21 passed, rc=0; `M-abort-noop.log`: 2 failed, rc=1 (`review-fix-check.md` § T1).                                                                                                                                                                                                                                                                                                                        |
| T2–T6    | Tests       | fixed       | The five tests are deleted, and the `console.error` check from #16 moved into `:146`. Each break they caught still fails another test (`review-fix-check.md` step 3: `M-store-drop-noop`, `M-idle-no-id`, `M-drop-any-error`, `M-session-no-console-error`, `M-entry-unguarded`, `M-replication-unguarded-rethrow`, `M-simcalls-no-catch`, `M-baseline-no-rethrow`, all rc=1).                                                                                                                                                                                        |
| A1       | Adversarial | fixed       | Plan row 20 maps it: the run ends complete, store `done`, no toast, as wowsims shows no cancel toast for a finished run. No test: the run is finished.                                                                                                                                                                                                                                                                                                                                                                                                                |
| X1       | Tests       | fixed       | `8ab163713` renames it "shows only the Sim cancelled toast for a run with no failed call, failed calls after Stop, a superseded run and a loaded fixture"; the body is unchanged (`git diff dd36a4aba 8ab163713` is that one line).                                                                                                                                                                                                                                                                                                                                   |

## Notes

- **Stop still waits up to one sim in the browser.** Each WASM worker reads
  the abort only after its current sim ends (`sim/core/sim.go:341`,
  `abort-explanation.md`). The owner chose to fix it in a separate wowsims PR
  and bring it in later (ticket 913). The branch does not change `sim.go`.
- **The review brief's settled item** "A real error after Stop shows the error
  and no 'Sim cancelled.'" holds only for a baseline error: the run ends in
  error with "Ranking failed." in the alert line and no "Sim cancelled.", and
  the error's own text goes to the console (F1-toast). A candidate's real
  error after Stop gives its skip note and "Sim cancelled.", because the run
  was stopped (plan row 11).
- Concerns the reviewers raised without failing evidence, none acted on: the
  `run.ts` abort listener is never removed (plan row 19; safe while `start()`
  aborts the old controller first); the adapter's `finally` reports a
  cancelled sim as done in progress; a ring whose slot-1 sim fails for a real
  reason keeps that skip note when slot 2 is cancelled; the tab's sims are not
  in `host.sim.signalManager`, so wowsims' own "abort all" paths do not stop
  them (not new here). The test review's worry that abort listeners pile up
  was checked and found harmless (`build-report-toast.md` § Pre-merge review
  fixes).
- No committed test covers a real baseline error after Stop; a throwaway
  probe passed, and the committed candidate test fails on the same shared
  break (`review-fix-check.md` § Step 2).

## Does merging need the owner?

Yes. The branch changes what players see: Stop now cancels running sims, the
stopping text is "Cancelling the ranking.", and Stop shows wowsims' "Sim
cancelled." toast. Two reviewers said yes (adversarial and standards-spec,
citing the brief's "Merging waits for the owner" and that Stop is still not
quick in the browser); two said no (domain and tests).
