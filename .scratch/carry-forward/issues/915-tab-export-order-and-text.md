Status: closed
Type: task
Origin: owner, 2026-12-10, in chat. Asked what the export text should say, the owner answered "export text: JSON export of prioritized list (i think this is what it does? i dont think its the top item per slot unless "bis only" or something is already selected right?)". Earlier: "both what the export says and your suggestion are wrong". The owner first answered "q6a: correct." to always ordering the export by DPS gain, then, told that the export follows the table's sort, ruled: "that doesn't mean the export is wrong, that just means you can put in parenthesis (same prioritization as table sorting) or something very plain english very simple". So the order stays as it is; only the text changes.
Blocks: still 7 of `.scratch/pr-demo/shot-list.md` (the bottom of the tab)
Blocked by: none
Related: 914

# The tab's JSON export text is wrong

The export panel (fork, `ui/features/upgrades/components/ExportPanel/ExportPanel.tsx`)
says "Copy the upgrades above as JSON." (`assets/locales/en/upgrades.json`,
`upgrades_tab.export.caveat`). That is not what it copies: it copies every
slot's rows that gain at least 3 DPS, whichever slot tab is open and however
many rows "Show all" reveals, with BiS only and Filter by source applied
(`ResultsPanes.tsx:39,82`, `model/results_view.ts:78-79,99,121`).

Its order follows whichever column the table is sorted by, because the export
reads a second table built with the same sort state (`ResultsPanes.tsx:39`,
`useResultsTable`). With no column sorted, that is DPS order, best first
(`model/engine/rank.ts:108`). The owner wants that behaviour kept and named in
the text.

## Done means

- The line under the "JSON export" heading reads exactly
  `JSON export of prioritized list (same order as the table)`, in place of
  "Copy the upgrades above as JSON.".
- "Same order as the table" is shown true, with the code that makes it so, for
  no column sorted, a column sorted, Set potential on, a slot tab open, and the
  BiS "Not an upgrade" rows the table shows but the export leaves out.
- The export's code is unchanged: same rows, same order, same token-id merging.
- The PR branches `upgrades-tab-pr` and `upgrades-tab-pr-clean` on
  dangreenberggit/tbc-new carry the change.

Merged to `dev` 2026-12-10 in b7ffb401 (fork ca323088c on
`feat/upgrades-tab-react`, pushed to origin), reviewed in
`docs/reviews/fix-915-export-order.md`.

Closed 2026-12-10: both PR branches on dangreenberggit/tbc-new carry the new
text and its tests, pushed as `upgrades-tab-pr` d807f9a44 (feat merged in, no
conflicts) and `upgrades-tab-pr-clean` e7e82f76e (rebuilt; only commit 1's
locale line and commit 4's three tests and `ui_results_dom.ts` changed).
Report: `.scratch/agent-reports/2026-12-10-general-task-pr-rebuild-after-915.md`.

Verified by: tbc-new-fork@e7e82f76e; `git -C vendor/tbc-new-fork show upgrades-tab-pr-clean:assets/locales/en/upgrades.json | grep -n '"caveat"'`; `docs/reviews/fix-915-export-order.md`
