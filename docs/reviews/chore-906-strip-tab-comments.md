# Pre-merge review — chore/906-strip-tab-comments

Diffed against: our repo `dev...chore/906-strip-tab-comments` (base
`82e86bdb`), and the fork `0919a27b3..e54e45293` on fork branch
`chore/906-strip-tab-comments`. `0919a27b3` is `feat/upgrades-tab-react`,
which did not move, and the fork tag `upgrades-tab-annotated`. For every file
in the fork diff, `git cat-file -e upstream/master:<file>` failed, so no
upstream wowsims file changed.

What the branch is for: ticket 906
(`.scratch/carry-forward/issues/906-keep-an-annotated-tab-copy-strip-comments-for-the-pr.md`).
It takes the tab's comments out for the wowsims PR and keeps the commented
version under a tag. It also fixes the STYLING.md gaps #2 to #6 from the
2026-12-04 audit
(`.scratch/agent-reports/2026-12-04-general-task-styling-md-deviations.md`,
gitignored). The comment rule is `AGENTS.md` § The forked tab repo. Behaviour
does not change.

Reports (gitignored, in the pair's `.scratch/agent-reports/`):

- the task report `2026-12-05-general-task-906-strip-tab-comments.md`;
- the review `2026-12-05-general-task-906-pre-merge-review.md`;
- the test review `2026-12-05-general-task-906-test-review.md`.

## What changed

| Fork commit              | Change                                                                                                                                                                     |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `e192d82f2`              | Removes the comments, test labels included. Names, named constants and small splits now say what the comments said. Four comments stay, each a rule other code depends on. |
| `825fa4cbd`              | Conditional classes use `clsx`, and the toggles and worn rows use `aria-pressed:` and `data-worn:` variants.                                                               |
| `ce6b266d6`, `9eddf4a42` | The run settings body is marked with `data-open`, then shown from it.                                                                                                      |
| `82c5cb9dd`              | Tests find elements by role, name, `aria-*` or `data-*`, not by class or test id.                                                                                          |
| `f4e106d97`              | Drops the test ids nothing reads.                                                                                                                                          |
| `08df17fd2`, `e54e45293` | Muted set-bonus lines are marked with `data-muted`, then grayed from it.                                                                                                   |

In this repo:

- the lock and `data/sim-implemented-effects.json` follow the fork;
- `docs/fork-provenance/engine.md` has the new hashes and § Comments removed;
- ticket 906 records the tag and the progress.

## Check output

`node --version` printed v22.23.2 in every shell.

- **Fork, at `e54e45293`:**
  - `npm run type-check`: rc=0.
  - `npx oxlint --max-warnings 0 ./ui`: rc=0.
  - `npx oxfmt . --check`: rc=0.
  - `node ui/testing/tailwind/canonical-classes.mjs`: `Total: 0`.
  - `npx vitest run ui/features/upgrades ui/app/tabs`: `Test Files 112 passed (112)`, `Tests 1140 passed (1140)`, rc=0.
- **`pnpm verify`:** rc=0, `gates: 1551 ran, 0 skipped`.
  - `engine port drift check ok: 50 ported files match engine.md`.
  - `fork tests check ok at fork commit e54e452939cf: ... Test Files 378 passed (378); Tests 3090 passed (3090)`.
  - The layout gate skipped, because the fork has no built `dist/`.
  - The first run failed once on a 40 s hook timeout in `ui/canonical_classes.test.ts`. That file passed alone (`Tests 2 passed (2)`), and the rerun passed.
- **Parser comment scan** (TypeScript comment ranges over the fork-only `ui/features/upgrades` and `tools` files): 9 comment lines in 5 places, all kept on purpose (listed in Notes). Line-start grep over `ui/features/upgrades` .ts/.tsx: 5522 before, 8 after.

## Disposition

| ID  | Axis   | Disposition | Ticket / note                                                                                                                                                                                                                                                              |
| --- | ------ | ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| F1  | Review | fixed       | Fork `e192d82f2`: label comments in tests and `testing/` became named constants or were deleted. The parser scan found 119 before and 9 lines after. The ticket now says four comments stay.                                                                               |
| F2a | Tests  | fixed       | Fork `82c5cb9dd`: `SourceCell.test.tsx` compares the full `outerHTML` again.                                                                                                                                                                                               |
| F2b | Tests  | fixed       | Fork `82c5cb9dd`: `RunSettingsPanel.test.tsx` also checks `data-open:grid`. Its class checks stay, for the reason in Notes.                                                                                                                                                |
| F2c | Tests  | fixed       | Fork `08df17fd2`, `e54e45293`: muted lines carry `data-muted`, and the test checks the attribute.                                                                                                                                                                          |
| F2d | Tests  | fixed       | Fork `82c5cb9dd`: the duplicate "names its dialog" test is deleted. `popup()` in the first test finds the dialog by its name.                                                                                                                                              |
| F2e | Tests  | fixed       | Fork `82c5cb9dd`: the test is now "marks a worn row and says it is owned".                                                                                                                                                                                                 |
| F2f | Tests  | wontfix     | Nothing tests the empty slot tab's `opacity-60` (`ResultsPanes.tsx:54`) any more. An attribute hook would need an edit to upstream's `ui/ui-kit/TabNav/TabNav.tsx`, and every edit to a wowsims file needs the owner's OK. The browser layout harness is the place for it. |
| F3  | Review | fixed       | Fork branch pushed to `origin` at `e54e45293`; the lock says `pushed: true`.                                                                                                                                                                                               |
| F4  | Review | fixed       | The task report exists at the path the ticket names.                                                                                                                                                                                                                       |

## Notes

- **Comments kept:**
  - `set-bonus-gear.ts:191-192` (`promisePool` start order);
  - `set-less-copies.ts:5-7` (copy ids and Go's item map);
  - `set-value.ts:88-89` (`OwnDelta.deltaDps` must come from one run);
  - `tools/export_equip_eligibility.mts:10` (load order);
  - the `// @vitest-environment node` directive in `lazy_load.test.ts`.
- **Class checks left in tests:**
  - quality colours (`ResultRow.test.tsx:204`, `UpgradesResults.test.tsx:93`);
  - column widths (`ResultsTable.test.tsx:172`);
  - breakpoints and `data-open:grid` (`RunSettingsPanel.test.tsx`).

  No attribute stands for these, and jsdom has no layout. STYLING.md §5 prefers attributes, but removing these checks would leave the classes untested.

- **`ResultsTable` test id order** (pre-merge review note). `data-testid` is set after the caller's props, so no caller can replace it. The main repo's tab-harness scripts read that id. The removed comment said so; now only the attribute order holds it. No caller passes a test id today. This is a note, not a finding.
- **Not checked in a browser:** the colours and layout from the new variants. A reviewer compared Tailwind's generated rules (hypothesis, untested in a browser).
- **Not asked for by the owner in 906's own words:** the STYLING fixes. The brief that started 906 asked for them.
