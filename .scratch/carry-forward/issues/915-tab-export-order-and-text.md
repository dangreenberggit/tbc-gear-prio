Status: open
Type: task
Origin: owner, 2026-12-10, in chat. Asked "Should the export always be ordered by DPS gain, whatever the table is sorted by? I'd say yes. A loot wishlist is meant to be in order of preference, which is what your line 1 promises.", the owner answered "q6a: correct." Asked what the export text should say, the owner answered "export text: JSON export of prioritized list (i think this is what it does? i dont think its the top item per slot unless "bis only" or something is already selected right?)". Earlier: "both what the export says and your suggestion are wrong". The PR draft's first line (`.scratch/pr-demo/pr.md:1`) says the export "includes the order of preference by upgrade boost".
Blocks: still 7 of `.scratch/pr-demo/shot-list.md` (the bottom of the tab)
Blocked by: none
Related: 914

# The tab's JSON export follows the table sort, and its text is wrong

The export panel (fork, `ui/features/upgrades/components/ExportPanel/ExportPanel.tsx`)
says "Copy the upgrades above as JSON." (`assets/locales/en/upgrades.json`,
`upgrades_tab.export.caveat`). That is not what it copies: it copies every
slot's rows that gain at least 3 DPS, whichever slot tab is open and however
many rows "Show all" reveals, with BiS only and Filter by source applied
(`ResultsPanes.tsx:39,82`, `model/results_view.ts:78-79,99,121`).

Its order follows whichever column the table is sorted by, because the export
reads a second table built with the same sort state (`ResultsPanes.tsx:39`,
`useResultsTable`). Sort by name and the export comes out in name order, so
it is not a list in order of preference.

## Done means

- The export's order is the table's default order (the DPS column, highest
  first, using the figure the DPS column shows, so Set potential counts when
  it is on), whatever column the player has sorted the table by. A test that
  sorts the table by another column and checks the export order fails before
  the change and passes after it.
- The line under the "JSON export" heading reads exactly
  `JSON export of prioritized list` (the owner's text, verbatim), in place of
  "Copy the upgrades above as JSON.".
- Nothing else about what the export includes changes: same rows, same
  token-id merging, same skipping of worn items.
- The PR branches `upgrades-tab-pr` and `upgrades-tab-pr-clean` on
  dangreenberggit/tbc-new carry the change.
