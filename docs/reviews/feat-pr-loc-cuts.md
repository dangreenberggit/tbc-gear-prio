# Review: feat/pr-loc-cuts (Upgrades tab line cuts)

Two light reviews, as the owner asked on 2026-12-08
(`.scratch/plans/2026-12-07-pr-loc-cuts.md` § What the owner asked, § The
merge path step 1). Each reviewer was one Opus `general-task`, fresh and
read-only, and held one question. Full reports (gitignored, main checkout):

- `.scratch/agent-reports/2026-12-08-general-task-pr-loc-review-works.md`
- `.scratch/agent-reports/2026-12-08-general-task-pr-loc-review-quality.md`

Fixes were made in the pair afterwards: main half `a74db74c`, `9a7c1930`,
`184dd869`, `731eabb9`, `8fc3e267` and this file; fork half `15793d04e`,
`fbce89275`, `ca4e4b0d4`, `58a9d8455`, `a0b7b0c9e`, `5bb0a7e26`, `17560583d`,
`082efdeee` (the lock now pins `082efdeee`).

**Commit names in this file are from before the squash of 2026-12-09.** The
fork half was squashed into four commits on `58ea00480`: `4f4db98bc` (the
cuts up to `5dfd868ef`), `3fd615038` (the `legacy` cut, up to `d9aa41426`),
`affe15a09` (the `cache` cut, `bfdd84dc3`) and `1106ffd09` (the review
fixes, up to `082efdeee`; same tree as `082efdeee`, so line numbers at
either match). The main half was squashed into the branch's one commit,
the second parent of its merge into `dev`.

**Gates and live checks, 2026-12-09.** Run in one window against the before
build (main fork `58ea00480`) and the after build (pair fork `082efdeee`).
Full report (gitignored, main checkout):
`.scratch/agent-reports/2026-12-09-general-task-pr-loc-window.md`.

- Desktop gate, six runs alternating before and after (§ 1): check (h)
  passed 4/4 in every run. The sim count (`raidSimAsync`) was ret 65, mage 75,
  rogue 83 and enh 83 in all six. Rows were identical across all 24 readbacks,
  and the goldens did not move.
- Layout gate in the pair (§ 2): passed, 461 PASS and 0 FAIL; the baseline
  advanced to `9ab08fd8…` (main `7ad069f1` holds both locks).
- Feral uncapped on :5173, phase 4, preset "BiS 6%", 734 eligible items
  (§ 3): 718 rows and 1888 sims on both builds, with identical rows. First run
  273.4 s before, 274.4 s after.
- The six live checks of the works review's § 3 (§ 2 to § 4): the layout and
  desktop gates as above; the two Sources dialogs are identical on both
  builds; the tier-token rows are correct on both; the worker count is 4 with
  the wowsims setting unset and 20 cores reported; and on a second press of
  Run the status line counts up without a stall (longest wait 2.49 s).
- Second press of Run with nothing changed (§ 3, Re-run): no sims sent and
  the same rows on both builds. Before: 0.1 s at cap 40 (twice) and uncapped.
  After: 2.7 s and 2.6 s at cap 40, and 16.1 s uncapped. The 16.1 s is the cost
  of the cache cut (ER D1) on this machine. Owner decision, 2026-12-09: the cut
  is kept. The owner's words: "q8: keep it. the "running the sim again with
  everything exactly the same" (this is how i understood your explanation) is
  niche and kind of dumb and if a user has to wait a few seconds in this
  scenario it's not a big deal." Their idea of a store that also
  serves changed settings is ticket
  `.scratch/carry-forward/issues/911-reuse-stored-sims-when-settings-change.md`.

**Correction to the cache slice report.** That report called the parity
run's "Lightbringer Battlegear 2pc same-gear bonus not measured" warning
pre-existing. That is wrong: the base checkout does not print it; the line
cuts made the parity run's set step ask for sims it has no recording for
(works review, W2).

## Disposition (works)

Reviewer: one Opus `general-task`, fresh, read-only. Question: does
everything still work after the line cuts? It looked for a cut that removed
something in use or changed what the player sees. Commits read: main
`d335c58b..83f9b252`, fork `58ea00480..bfdd84dc3`. Its verdict: "Nothing the
player sees is broken by the cuts, as far as tests and code reading can show."
Fix before merge: 0. Fix or accept: 2. Note: 3.

| ID  | Axis  | Disposition | Ticket / note                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| --- | ----- | ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| W1  | Works | wontfix     | Fewer sim workers on 2- to 7-core machines with no saved wowsims setting: `workerCountFor` now uses upstream's `min(4, floor(cores/2))`, so 2 cores 1 worker, 4 cores 2, 6 cores 3, where before it was 2, 4, 4; the plan's Sim performance table said the count "differs only where the browser reports one core or none". Kept: the owner's answer on 2026-12-09 was "q7: keep", wowsims' default count. Figures do not change; run time does on those machines (hypothesis, untested: how much slower). |
| W2  | Works | fixed       | The parity test's fork set phase ran on a missing recording, so "the fork's set phase inside it now only exercises its failure path". Main `a74db74c`: the test now asserts the fork's `setBonuses` is exactly Lightbringer 680 2pc `unmeasured: 'sim-failed'`, and the header says the recordings hold none of the fork's set-check requests, so the set step is not compared against core. No recordings added. The cache report's "pre-existing" line is wrong (see above).                             |
| W3  | Works | wontfix     | No test reaches the set-bonus `repair-failed` mark, before or after. "Pre-existing gap, not made worse." No change, as asked.                                                                                                                                                                                                                                                                                                                                                                              |
| W4  | Works | fixed       | One deleted row test was only partly repeated: the token-plus-boss form was untested. Fork `15793d04e` restores "names only the shown zone of a two-zone token row while Filter by source hides the other" (token plus Hyjal Summit with Archimonde, expects `Hyjal Summit · Archimonde`); it passed on the current code, so the behaviour was intact.                                                                                                                                                     |
| W5  | Works | wontfix     | Text that still names removed code, "from the fan-in report, not re-checked". Checked each place: `scripts/check_desktop_tab.py` and `docs/fork-provenance/data.md:952-958` were already reworded at `83f9b252`; ticket 529 never named `readWasmConcurrency` or `storageRead`, and its `__tbc_new_wasmconcurrency` is upstream's key (`ui/sim/sim.ts:80`). All true as written; no change. The two items it took from the legacy report are Q3 and Q5 below.                                              |

## Disposition (quality)

Reviewer: one Opus `general-task`, fresh, read-only. Question: did
readability or maintainability drop? It checked that no cut merged separate
modules or functions into bigger ones, left a half-removed concept behind, or
broke wowsims' `ui/STYLING.md`. Commits read: main `d335c58b..83f9b252`, fork
`58ea00480..bfdd84dc`. Its verdict: "Quality did not tank; on the whole it
improved." Fix before merge: none.

| ID  | Axis    | Disposition | Ticket / note                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| --- | ------- | ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Q1  | Quality | fixed       | `chainOrRepairError` lived in the wrong file (`set-bonus-values.ts`). Fork `ca4e4b0d4` moves it to `gear-swap.ts` beside `chainSwapsWithRepairs`; its three callers import it from there. No functions merged.                                                                                                                                                                                                                                                                                                                            |
| Q2  | Quality | wontfix     | `packageItemIds` names a removed concept. Kept, as the plan decided; the rename is the owner's call. Checked: the six tab recordings in `packages/core/test/fixtures/tab-recordings/` carry it (47 to 59 each), and the tab's engine reads it during a run (`set-context.ts:112`, `set-screen.ts:32,201`). The mock fixtures in `data/tab-fixtures/` do not carry it (they hold no `setBonuses`), and no component reads it; a loaded fixture shows rows as recorded. Core's engine uses the same name (`packages/core/src/rank.ts:392`). |
| Q3  | Quality | fixed       | `SetBonusValue.breaks` was written but no product code read it. Fork `fbce89275` drops it and `countsAsBreak`; its three test checks now read the row fields the tab shows (`setContext.futureBonuses[].breaks`, `singleBreaks`). The tests passed before and after the removal.                                                                                                                                                                                                                                                          |
| Q4  | Quality | fixed       | `RunContext.race` was write-only. Fork `58a9d8455` drops the field and its assignment; `race` still reaches `compose`.                                                                                                                                                                                                                                                                                                                                                                                                                    |
| Q5  | Quality | fixed       | The mock-fixture writer still wrote `usesBonusGear`. Main `9a7c1930` drops it from `make-mock-fixtures.ts` and the README sentence, and regenerates: the 11 mock files lose 14 lines, all `"usesBonusGear": true,`; a second run gave identical bytes; `pnpm tab-fixtures:check` rc=0.                                                                                                                                                                                                                                                    |
| Q6  | Quality | wontfix     | Provenance docs cite a branch name and a fork commit a squash may remove. Left for the merge step to fix after the squash, as the plan says; every place is listed by file and line in `.scratch/agent-reports/2026-12-08-general-task-pr-loc-review-fixes.md` (main checkout).                                                                                                                                                                                                                                                           |
| N1  | Quality | fixed       | In part: fork `5bb0a7e26` drops `CharacterRef`'s `region` and `realm` and the `Region` type, which nothing read. The "Logged" names stay, as decided; the rename is `.scratch/carry-forward/issues/910-rename-the-tabs-logged-gear-names.md`.                                                                                                                                                                                                                                                                                             |
| N2  | Quality | fixed       | Positional boolean in the cap table. Fork `17560583d`: `melee` sets `hasExpertiseCap: true` and the hunter row reads `{ ...melee(FULL_WEIGHT), hasExpertiseCap: false }`; every row's values are unchanged.                                                                                                                                                                                                                                                                                                                               |
| N3  | Quality | fixed       | Dead error kinds `'character-not-found'` and `'gear-unreadable'`: fork `a0b7b0c9e` drops them; no locale keys named them. Main sweep: only core's own `RankErrorKind` (`packages/core/src/rank.ts:206,208`), a separate engine that keeps its log-reading path; left alone.                                                                                                                                                                                                                                                               |
| N4  | Quality | wontfix     | `'resolving'` stage name; the player sees "Starting…". No change, as asked.                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| N5  | Quality | fixed       | `docs/fork-provenance/engine.md:160` named `measureSetBonuses` as current. Main `731eabb9` adds that it was removed on 2026-12-08; the rows that said `chainOrRepairError` lives in `set-bonus-values.ts` now say `gear-swap.ts`.                                                                                                                                                                                                                                                                                                         |
| N6  | Quality | wontfix     | `pool_source.test.ts` defines its own `excludePoolOf`. "Fine to accept." No change.                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| N7  | Quality | wontfix     | `setPotentialTerms` returns more than terms; kept because the main repo test calls it. "Fine." No change.                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| N8  | Quality | wontfix     | `'screened-out'` kept in `UnmeasuredReason` with no writer, for the six tab recordings. "Deliberate; fine." No change.                                                                                                                                                                                                                                                                                                                                                                                                                    |
