Status: open
Type: task
Origin: TanStack review during the owner's manual run of the PR branch, 2026-12-06 (`.scratch/plans/pr-manual-run-todo-2026-12-06.md`, Q5; report `.scratch/agent-reports/2026-12-06-general-task-tanstack-table-review.md`, both gitignored, in the main checkout)
Blocks: none
Blocked by: the wowsims Upgrades tab PR being opened

# Update TanStack Virtual in a follow-up wowsims PR

Do this after the Upgrades tab PR, as its own PR. Owner, 2026-12-06: "we
dont need to update the scrolling library. we can do that as a separate
follow up PR afterwards, this PR is for things that have to all come at in
one piece".

`@tanstack/react-virtual` is pinned at 3.14.10 in wowsims' `package.json`
(line 31 in fork commit `33d981105`; the same pin is in upstream
`24606be6b`). The newest is 3.14.32 (2026-12-03,
https://github.com/TanStack/virtual/releases). Fixes since then that touch
the Upgrades tab's live list, which reorders as rows land
(`ui/features/upgrades/hooks/useVirtualRows.ts`):

- measuring rows after they reorder (#1423);
- layout rebuilds during ResizeObserver bursts (#1393);
- `scrollMargin` at the end of the list (#1340).

No bug from these has been seen in the tab. `package.json` and
`package-lock.json` are wowsims files, so the exact edit needs the owner's
OK.

## Task

Bump the pin and the lockfile, run wowsims' unit tests and the tab's
tests, and check the live list on :5173 during a run.
