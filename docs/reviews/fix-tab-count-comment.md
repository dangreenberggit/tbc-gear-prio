# Pre-merge review — tab count in wowsims' sim-only tabs comment

On 2026-12-11 the owner was asked "May I change "The three tabs" to "The
four tabs" in wowsims' comment at `ui/app/SimTabsSection.tsx:41`?" and
answered "yes". The Upgrades tab is now the fourth tab in the
`!host.simDisabled` block that comment describes. No other change to an
existing wowsims file was allowed.

Reviewed ranges:

- Fork, `vendor/tbc-new-fork` on `fix/tab-count-comment`:
  `98a2ae7c1..b55198066`, one commit, "Count the Upgrades tab in the
  sim-only tabs comment". `git diff --numstat` prints
  `1 1 ui/app/SimTabsSection.tsx`.
- Main, on `fix/tab-count-comment`: `363396bd..c5f59196`, the re-pin of
  `data/wowsims-fork.lock.json` and the regenerated
  `data/sim-implemented-effects.json`. The desktop and layout gate locks
  moved after the review, from the gate runs below.

One fresh reviewer (a `general-task` agent with no part in the edit) read
both ranges. It did not run the gates.

## Build check

Run in the pair on 2026-12-11, `node --version` printing `v22.23.2` each
time.

| Command                                           | rc  | Result                                                                                                                                 |
| ------------------------------------------------- | --- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `pnpm sim-implemented-effects:generate`           | 0   | `226 implemented, 450 stub-only (fork commit b5519806629a…)`                                                                           |
| `GOFLAGS=-buildvcs=false pnpm desktop-gate:check` | 0   | `desktop-gate: PASS (ret PASS, mage PASS, rogue PASS, enh PASS).`; `forkCommit` → `b5519806629a…`                                      |
| `pnpm layout-gate:check`                          | 0   | digest `051fd032c569…` → `04e4cdadb299…`, so the gate ran: `PASSED. Advanced the baseline`, verdict `measured`, 0 failed, 0 a11yFailed |

The pair had no `dist/` bundle, and the sandbox refuses `npx tsx`'s IPC
pipe (`listen EPERM`), so the first desktop-gate run stopped at
`makefile:34`. The bundle step was run by hand in the pair's fork:
`tsc --noEmit`, `node --import tsx vite.build-workers.mts` and
`npx vite build` (each rc=0), then `touch dist/tbc/bundle/.dirstamp`.

## Findings

**A1 (note, not a defect in the diff): the layout lock also moves.**
`scripts/check_layout_gate.py:216` hashes `ui/app/SimTabsSection.tsx`, so
the edit changes the layout digest and the layout gate runs rather than
skips. Its green run rewrites `testedTabHash`, which is committed with the
desktop lock.

The reviewer's checks, all with no other finding:

1. The fork diff is that one word: `git diff --numstat 98a2ae7c1
b55198066` lists only `ui/app/SimTabsSection.tsx` (1/1), and `cat -A`
   shows tabs kept, no `^M`, only `three` → `four`.
2. The comment is true: the block below line 41 holds four `SimTabDef`s,
   `rotation-tab`, `detailed-results-tab-tab`, `bulk-tab` and
   `upgrades-tab`. The comment is wowsims' own (`upstream/master` line 40,
   commit `186f9f8e2`).
3. The lock's `commit` is the fork HEAD `b5519806629a…`, `pushed` is false
   (`git branch -r --contains b55198066` printed nothing), the old
   `_comment` is an exact prefix of the new one, and the new sentence
   follows the 918 entry's shape. `data/sim-implemented-effects.json`
   changes only `forkCommit`.
4. `git diff --numstat 363396bd c5f59196` lists only those two data files.

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                   |
| --- | ----------- | ----------- | ------------------------------------------------------------------------------- |
| A1  | Adversarial | fixed       | The layout gate ran in the pair and its lock is committed with the desktop lock |
