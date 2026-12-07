# Pre-merge review — fix/tab-time-left

Diffed against: the fork `33d981105..d64e7a1a9` on fork branch
`fix/tab-time-left` (`33d981105` is the pin on `dev`; `d64e7a1a9` squashes
the nine step commits `33d981105..812efcdd7` with the same tree), and this
repo `f0f54877..HEAD` (`dev`): the lock bump to `d64e7a1a9`, the
regenerated `data/sim-implemented-effects.json`, ticket 909, `NEXT` and
this file. 24 fork files changed, all under the tab's own folders plus
`assets/locales/en/upgrades.json` and `schemas/upgrades.schema.json`; none
of them exists in upstream `24606be6b`, so no upstream wowsims file
changed.

What the branch is for: the owner's manual run of the PR branch on
2026-12-06 (`.scratch/plans/pr-manual-run-todo-2026-12-06.md`):

- Item 1, spinner: "the upgrades tab has a loading spinner (maybe necessary?) but
  the loading spinner is HUUUUUUGE".
- Item 2, time left: "the "time remaining" needs to be smoother. it not only
  changes super fast (flickering the number changes more than every
  second, even though the units are minutes and seconds), but the time
  goes up almost as often as it goes down. It should be greatly smoothed
  so that numbers generally would only go down, and should say
  "estimated"".
- Item 5, cap: "the upgrades list can be theoretically (and in some cases in
  practice) too long. lets do 25 results and allow it to be expanded,
  with 15 displayed by default in specific item slots (but the number in
  the tab label should include the nondisplayed upgrades as well)".
- Item 6, below-cutoff group: "this open/close carrot should probably be closer
  to the text saying what it is, and the text should have some padding
  or something between it and the table above rather than almost kissing
  the bottom line of the table".
- Item 7, Filter by source: "the "filter by source" button thanks to the sublabel
  under it is now off-center vertically".

Ticket 909, from Q5: "we dont need to update the scrolling library. we can
do that as a separate follow up PR afterwards, this PR is for things that
have to all come at in one piece (and it seems like the existing pieces
all need each other)".

Reports (gitignored, in the main checkout's `.scratch/agent-reports/`):
`2026-12-06-general-task-tab-time-left-review.md` (code review),
`2026-12-06-general-task-tab-time-left-test-review.md` (test review),
`2026-12-06-general-task-tab-time-left-live.md` (live check, screenshots in
`2026-12-06-tab-time-left-live/`),
`2026-12-06-general-task-tab-time-left-fixes.md` (review fixes),
`2026-12-06-general-task-tab-time-left-fix-check.md` (fix check, screenshots
in `2026-12-06-tab-time-left-live2/`).

## What changed

| Change                                                                                              | Why                                                                                                                                         |
| --------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| The loading spinner uses the 60 px size                                                             | Item 1; Bulk's `CombinationsCount` uses the same size                                                                                       |
| The time left changes at most once a second, is smoothed, and rises only after a sustained rise     | Item 2; new to the tab, since Bulk shows the same raw estimate                                                                              |
| The time left reads "{{time}} left (estimated)", the tab's own string                               | Item 2; Bulk's "{{time}} remaining" labels the raw estimate, which the tab no longer shows                                                  |
| The Upgrades pane shows 25 upgrade rows, each slot 15, with Show all; the live list is capped at 25 | Item 5; BiS-list rows below the cutoff always show and are not counted; badges and the export cover every row                               |
| The below-cutoff group uses the tab's own disclosure on Base UI's Collapsible, with a top margin    | Item 6; wowsims' ui-kit Accordion puts the chevron at the far edge and takes no prop to move it, so keeping it means editing a wowsims file |
| The Filter by source summary sits beside the button                                                 | Item 7                                                                                                                                      |
| Ticket 909: update TanStack Virtual in a follow-up PR                                               | Q5                                                                                                                                          |

## Checks

Before the squash, fork at `812efcdd7` (fix check report): `npx vitest run
ui/features/upgrades ui/app/tabs` rc=0, 111 files, 1280 of 1280 passed;
`npm run type-check` rc=0; `npm run lint:js`, `npx oxfmt . --check`, `npm
run test:locales` and the canonical-classes check rc=0 (fixes report). The
10 new or changed behaviour tests fail on the `58663cbea` production files
and pass at `812efcdd7`. `d64e7a1a9` has the same tree: `git diff 812efcdd7
d64e7a1a9` prints nothing.

Live check (Retribution Paladin, Pre-raid gear, 1000 iterations): spinner
60x60, was 120x120; time left about 0.97 changes a second and no rise
within a stage, against 3.31 a second and 80 rises before; chevron 6.5 px
after the title, was about 411 px; button and checkboxes centred at the
same y, was 9.4 px high. Fix check: Show all 116, badge sum 116, export
"116 items", 118 rows expanded (116 plus 2 BiS rows).

## Findings

- **CR1 (code review).** The cap counted BiS-list rows that are not
  upgrades, so a slot could hide its BiS row and Show all disagreed with
  the badge.
- **CR2 (code review).** The shown time left trails low when a run slows,
  and can sit at "1s" for several seconds (a scratch probe with a
  steadily slowing estimate).
- **CR3 (code review).** Nothing checked the three visual fixes (items 1,
  6, 7).
- **LC5 (live check, item 5).** All slots listed 118 rows and Show all said
  118, while the badges and the export said 116.
- **T1 (test review).** `time_left.test.ts:33` failed under no mutation and
  is covered by `:83`.
- **T2 (test review).** `ResultsPane.test.tsx:133` is covered by the
  ResultsPanes 25/15 test.
- **T3 (test review).** `BelowCutoffGroup.test.tsx:66` claimed the chevron
  sits after the title, which it cannot see.
- **T4 (test review).** `BelowCutoffGroup.test.tsx:75` duplicates the
  ResultsPane and ResultsPanes open and close tests.
- **T5 (test review).** `ViewSources.test.tsx:41` said "beside it", which
  it does not check.
- **T6 (test review).** Nothing caught collapsing every expanded pane on
  each new result.
- **T7 (test review).** `run_progress.test.ts:469` catches "never up" only
  when the only-down rule and smoothing both break.
- **CR-N1 (code review note).** `remainingMs` stays on the view, and only
  tests read it.
- **CR-N2 (code review note).** `autoResetPageIndex: false` was dead
  config.
- **CR-N3 (code review note).** "About … left (estimated)" hedged twice.

## Disposition

| ID    | Axis        | Disposition | Ticket / note                                                                                                                                                                                                                                                                                                                                                                                     |
| ----- | ----------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| CR1   | Code review | fixed       | The cut skips rows that are not upgrades (`b4886f5d6` before the squash). Tests in `ResultsPanes.test.tsx`: "with a BiS-list row below the cutoff" (shows all 15 upgrades and the BiS row…, caps the upgrades at 15 but still shows the BiS row…, each in two sort orders, and shows the first upgrades again after a new result…). Live: Show all 116, equal to the badge sum, 118 rows expanded |
| CR2   | Code review | wontfix     | Two live runs showed about 1 change a second, no rise within a stage, and no stall at "1s". The owner asked for a figure that "generally only go[es] down"                                                                                                                                                                                                                                        |
| CR3   | Code review | fixed       | Before/after screenshots and measurements in the live report, items 1, 6 and 7                                                                                                                                                                                                                                                                                                                    |
| LC5   | Live check  | fixed       | Cause: this branch's Show all counted BiS rows (`ResultsPane.tsx:35` at `58663cbea`). Test: "counts only upgrade rows in the slot badges, the export and the Upgrades list's Show all, while BiS-list rows below the cutoff still show" in `ResultsPanes.test.tsx`                                                                                                                                |
| T1    | Test review | fixed       | Deleted                                                                                                                                                                                                                                                                                                                                                                                           |
| T2    | Test review | fixed       | Deleted, with the harness's unused `rowCap` prop                                                                                                                                                                                                                                                                                                                                                  |
| T3    | Test review | fixed       | Renamed "puts its button in a level-6 heading", chevron checks dropped; position checked by the live report                                                                                                                                                                                                                                                                                       |
| T4    | Test review | fixed       | Deleted                                                                                                                                                                                                                                                                                                                                                                                           |
| T5    | Test review | fixed       | Renamed "links the button to its summary through aria-describedby"                                                                                                                                                                                                                                                                                                                                |
| T6    | Test review | fixed       | New guard test "keeps showing every row after a new result that still has more rows than the pane shows at first"; fails with the keep-expanded check replaced by `false`                                                                                                                                                                                                                         |
| T7    | Test review | wontfix     | Fine as an end-to-end check; each rule alone is caught by `time_left.test.ts`                                                                                                                                                                                                                                                                                                                     |
| CR-N1 | Code review | wontfix     | About 45 test checks guard the raw estimate the smoother reads; removing it would be a refactor of its own                                                                                                                                                                                                                                                                                        |
| CR-N2 | Code review | fixed       | Removed along with pagination                                                                                                                                                                                                                                                                                                                                                                     |
| CR-N3 | Code review | fixed       | Now "{{time}} left (estimated)" (`74cca8c9e` before the squash)                                                                                                                                                                                                                                                                                                                                   |

## Notes

- "Back (0)" shows while a Back BiS row appears in All slots; badges count upgrade rows only.
- The export can count fewer items than the badges, on purpose: it leaves out worn items and lists a tier-token pair once.
- The Collapsible copies the Accordion's look by hand, so it may drift if wowsims restyles the Accordion.
- No file that exists in upstream `24606be6b` changed: `git cat-file -e 24606be6b:<path>` failed for all 24 paths in `git diff --name-only 33d981105 d64e7a1a9`.

## Merge needs the owner

Yes. The change alters what players see: new strings, a capped list, a new
disclosure and a new layout.
