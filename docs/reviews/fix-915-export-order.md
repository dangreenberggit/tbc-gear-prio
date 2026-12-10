# Review: fix/915-export-order (the tab's JSON export says what it is)

The branch answers ticket 915
(`.scratch/carry-forward/issues/915-tab-export-order-and-text.md`). The
owner chose the text in chat on 2026-12-10. They first wrote "export text:
JSON export of prioritized list". Then, after being told the export follows
the table's sort, they wrote: "that doesn't mean the export is wrong, that
just means you can put in parenthesis (same prioritization as table sorting)
or something very plain english very simple". The session picked
`(same order as the table)` under that instruction. The export's order stays
as it is, and only the text changes.

## Range

- Fork half (`vendor/tbc-new-fork`, branch `fix/915-export-order`):
  `7fa8e7f60..ca323088c`, one commit, "Say the JSON export is the
  prioritized list in the table's order". It changes one locale line,
  `assets/locales/en/upgrades.json:71`
  (`upgrades_tab.export.caveat`), adds one assertion to
  `ExportPanel.test.tsx` and one test each to `ResultsPanes.test.tsx` and
  `UpgradesResults.view.test.tsx`, and adds the helper `upgradeIdsShown` to
  `testing/ui_results_dom.ts`.
- Main half: `efe16558..c44f89dc`, one commit, "Re-pin fork for ticket 915
  export text": `data/wowsims-fork.lock.json` and
  `data/sim-implemented-effects.json`. A second commit adds this file and the
  layout baseline that `pnpm layout-gate:check` moved forward in the pair.

## Reviewer

A fresh reviewer that did not build the change. The builder's report
(`.scratch/stage-gate/915-export-order/build.md`, gitignored, main checkout)
was read as a set of claims, and each claim below was checked again. A
separate fresh agent ran the test review (`pre-merge-review/test-review.md`):
`.scratch/stage-gate/915-export-order/test-review.md`. Full report:
`.scratch/stage-gate/915-export-order/review-and-merge.md`.

## Checks

Each node command printed v22.23.2.

- The text is exactly the approved text. The fork diff changes one line:
  `"caveat": "JSON export of prioritized list (same order as the table)",`.
  Line endings `i/lf w/lf`. `ExportPanel.tsx:27` renders the key in a `<p>`
  under the "JSON export" heading. `schemas/upgrades.schema.json` holds only
  the key's type, so it is unchanged.
- The export's code is unchanged:
  `git diff --quiet 7fa8e7f60 HEAD -- ResultsPanes.tsx ExportPanel.tsx
model/export.ts hooks/useResultsTable.ts model/results_view.ts
model/engine/view.ts` gives rc=0. Every file the fork commit changes,
  apart from the locale line, is a test or under `testing/`.
- The old wording is gone. `git grep "Copy the upgrades above"` gives rc=1 in
  the fork, and rc=1 in the main half outside `.scratch` and the lock's
  history comment.
- "Same order as the table" holds in every state where the panel shows.
  The state list was worked out again from the code, not copied from the
  builder. Paths are under the fork's `ui/features/upgrades/`.
  - When the panel shows. `ExportPanel` is rendered only by `ResultsPanes`
    (`ResultsPanes.tsx:82`). `ResultsPanes` is rendered only for status
    `done` or `stopped` (`UpgradesResults.tsx:44-77`). `ExportPanel`
    returns null when nothing is left to export (`ExportPanel.tsx:22`).
  - The shared mechanism. The export is
    `useResultsTable(view.shortlist, rowContext)` (`ResultsPanes.tsx:39`).
    The table is `useResultsTable(main, rowContext)` (`ResultsPane.tsx:21`),
    with `main = rows.filter(inMainTable)` (`results_view.ts:59,62`). Both
    get the same `rowContext` (`ResultsPanes.tsx:71`). Both read the one
    sort state from the store (`useResultsTable.ts:50,60`) and build their
    columns from the same `dpsKey` and `hiddenSources`
    (`useResultsTable.ts:52-53`). In every view builder `shortlist` and
    `main` are filtered from the same `rows` array in its order:
    `view.ts:136`, `results_view.ts:79`, `:98-99` (BiS only),
    `:119,121` (Filter by source). Any shortlist row passes `inMainTable`
    (`results_view.ts:45`). So the shortlist is a subsequence of `main`.
  - No column sorted (the default, `upgrades_store.ts:101`). With an empty
    sort, TanStack returns the rows as given
    (`@tanstack/table-core` 9.2.4, `createSortedRowModel.js:34`). Both
    lists keep the view order (`view.ts:131`). Test:
    `ResultsPanes.test.tsx:100`.
  - A column sorted. The comparator is the same in both tables. Ties fall
    back to the row's index in its input (`createSortedRowModel.js:79`).
    Because the shortlist is a subsequence of `main`, the index order agrees
    too. Tests: `ResultsPanes.test.tsx:84`,
    `UpgradesResults.view.test.tsx:115`.
  - Set potential on. The view sorts by `deltaDps + rankableSetPotential`
    (`view.ts:98-99`), and the ΔDPS column's key is the same sum
    (`results_view.ts:151-153`, wired through `useResultsView.ts:62`). Test:
    `UpgradesResults.view.test.tsx:115`.
  - A slot tab open. The export always reads the all-slots shortlist
    (`ResultsPanes.tsx:39`). The slot table is that slot's rows of the same
    `rows` array, sorted the same way (`results_view.ts:59`), so the rows the
    two share are in the same order. The export also holds other slots' rows,
    which the sentence does not deny. Test: `ResultsPanes.test.tsx:84`.
  - BiS "Not an upgrade" rows. These are in `main`, marked through
    `notUpgradeKeys` (`results_view.ts:60-61,69`), and kept in their sorted
    place (`ResultsTable.tsx:58-65`). They are below the cutoff, so they are
    not in the shortlist. Leaving them out does not reorder the rest. Test:
    `ResultsPanes.test.tsx:100`.
  - A stopped run. `stoppedView` keeps the ranking's order and offers no
    view toggles (`results_view.ts:77-80,89-90`). The mechanism above holds.
  - BiS only and Filter by source. Both filter `rows` and `shortlist` with
    one predicate (`results_view.ts:98-99,118-121`).
  - Rows the export leaves out or the table hides. Worn rows are skipped
    (`export.ts:19`). Rows past the "Show all" cap are hidden in the table
    and still exported (`ResultsTable.tsx:58-65` filters only the display).
    Tier-token merging keeps the first row's place (`export.ts:20-23`).
    None of these changes the relative order.
- Re-pin (`docs/agents/paired-worktrees.md` § Re-pin after a fork change).
  The lock's `commit` is `ca323088c167a12ca15e2df44e0e498f61385489`, the
  pair fork's HEAD. The keys are unchanged. The new `_comment` starts with
  the whole old `_comment` and appends one dated ticket 915 sentence.
  `pushed` is `false`, which is right before the push.
  `data/sim-implemented-effects.json` changes only `forkCommit`.
- Only the allowed wowsims file differs. In the pair's fork,
  `git diff --numstat --diff-filter=M upstream/master HEAD` prints only
  `6	0	ui/app/SimTabsSection.tsx`.
- `unset GOFLAGS; TBC_VERIFY_FRESH=1 pnpm verify` in the pair: rc=0,
  `gates: 332 ran, 0 skipped`, `fork tests check ok at fork commit
ca323088c167 ... Tests 3225 passed (3225)`, `fork lint check ok`.
- Fork `npm run test:locales`: all four en files valid, rc=0.
- `pnpm layout-gate:check` in the pair:
  `layout gate: PASSED. Advanced the baseline to 18bda9977d22...`, committed
  here.
- Test review: keep 3, fix 0, delete 0. Each added test failed when the
  code it covers was broken on purpose in place and then restored (details
  in the test-review file).

## Needs the user?

No. The change is user-facing copy, and the owner chose that copy in chat
(quoted above). It adds no behaviour, abstraction or dependency. It weakens
no check. The added tests are ones the test review keeps.

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                                                                                                                                                                                |
| --- | ----------- | ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| T1  | Test review | wontfix     | `ResultsPanes.test.tsx:111` ("leaves a BiS-list row below the cutoff out of the export") is now covered by the new `:100`. That test predates this branch and is outside its diff. A redundant passing test costs little, and deleting it is unrelated rework.                                                               |
| T2  | Test review | wontfix     | Nits that change no outcome: the caveat assertion sits inside a test named for token ids (`ExportPanel.test.tsx:29`); `UpgradesResults.view.test.tsx:115` sorts through `setSort` instead of clicking the Item header; the `30993 -> 31098` token mapping is written twice. Each test still fails when its behaviour breaks. |
