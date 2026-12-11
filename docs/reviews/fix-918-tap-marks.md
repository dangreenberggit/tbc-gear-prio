# Pre-merge review — ticket 918, question marks on touch screens

Ticket: `.scratch/carry-forward/issues/918-tab-phone-tap-hint-for-set-dps.md`
(owner, 2026-12-10: "we may need to say something on mobile, some
instruction abive like tap a set dps number to see a set bonus and show
some symbol or indicator on it"). On 2026-12-11 the owner answered "2" to
Q15: question marks on the set-detail numbers and after "Set potential"
and "BiS only", the line `Tap a question mark on this tab to see more
detail.`, and the "BiS only" text `Show only best-in-slot gear for
{{phase}}.` (ticket § Owner's choice, 2026-12-11).

Plan: `.scratch/stage-gate/916-phone-review-fixes/plan-918.md`. Build
report: `.scratch/stage-gate/916-phone-review-fixes/build-918.md`.

Reviewed ranges:

- Main, on `fix/918-tap-marks`: `e18f7933..6bc60815`, two commits: the
  harness's `touch` field and `tap` interaction
  (`scripts/tab-harness/test-review.mjs`), then the re-pin with its four
  lock and data files.
- Fork, `vendor/tbc-new-fork` on `fix/918-tap-marks`:
  `bb66f5818..da3dc2488`, four commits (R1's fix `0fcb63a0a` came after the review), six files: `SetBonusPopover.tsx`,
  `ViewToggles.tsx`, their tests, `assets/locales/en/upgrades.json` and
  `schemas/upgrades.schema.json`.

The reviewer did not build the branch. A separate agent reviewed the tests;
its result is Disposition row T and Notes.

## Build check

All run in the pair on 2026-12-11, `node --version` printing `v22.23.2`
each time. The rc is `echo "rc=$?"` on the command itself, never a pipe.

| Plan Verify | Command                                                                                                                                              | rc  | Result                                                                                                                                                                                                                                                                                                                                                               |
| ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- | --- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1           | fork `vitest run ui/features/upgrades ui/i18n ui/canonical_classes.test.ts`                                                                          | 0   | `Tests  1277 passed (1277)`                                                                                                                                                                                                                                                                                                                                          |
| 2           | `pnpm -C <pair> verify`                                                                                                                              | 0   | Reused the builder's pass stamp: `only files no other step reads changed since the pass at 2026-12-11T16:54:39.407Z ... running format:check, desktop-gate:unit:check only`. Fresh run in the next row                                                                                                                                                               |
| 2, fresh    | `TBC_VERIFY_FRESH=1 pnpm -C <pair> verify`                                                                                                           | 0   | `gates: 332 ran, 0 skipped`, `total: 236.9s`; `fork tests check ok at fork commit da3dc2488ec1 ... Test Files  376 passed (376); Tests  3242 passed (3242)`; `fork lint check ok ... oxlint clean ... fork type-check clean, oxfmt clean`                                                                                                                            |
| 3           | `pnpm -C <pair> layout-gate:check`                                                                                                                   | 0   | `layout gate: SKIPPED -- tab layout source unchanged since the last green run (digest 3a7c57b5bc39...)`. The gate has no force flag, so this review did not re-run it; the digest is the one the builder's green run committed in `data/wowsims-fork-layout.lock.json`                                                                                               |
| 4           | `GOFLAGS=-buildvcs=false pnpm -C <pair> desktop-gate:check`                                                                                          | 0   | `desktop-gate: PASS (ret PASS, mage PASS, rogue PASS, enh PASS).`, `recorded the pass in data/wowsims-fork-desktop.lock.json -- commit it.`                                                                                                                                                                                                                          |
| 5           | `pnpm -C <pair> tab-review` on a scratch copy of `visual/918-tap-marks/manifest.json`                                                                | 0   | `tab-review: captured cleanly.`, `"entries":13,"errors":0,"a11yFailed":0`. Every fact matches the plan's § Step 5 table and the builder's `facts.json`: no-touch `hint`/`marks`/`viewMarks` 0; touch `hint` is the approved line, `marks` 3, `viewMarks` 2; `pop` 1 on a number tap; `switchChecked` "false" after each view-mark tap; `vpopRect` width 292.5 at 390 |
| 6           | `git -C <fork> diff --stat bb66f5818...da3dc2488 -- . ':!ui/features/upgrades' ':!assets/locales/en/upgrades.json' ':!schemas/upgrades.schema.json'` | 0   | no files: no wowsims file outside the plan's paths changed                                                                                                                                                                                                                                                                                                           |

**Lock rewritten, not committed.** Verify 4 rewrote
`data/wowsims-fork-desktop.lock.json` in the pair: only `passedAt` moved,
from `2026-12-11T17:00:29+00:00` to `2026-12-11T17:05:31+00:00`. It is committed
with the re-pin after R1 (Fix check).

## Adversarial

The code matches both state tables of the plan.

"What shows" (plan § State): the hint and the view-option marks share one
condition. `marksViewOptions = hasTouch() && (offered.withSetPotential ||
offered.onlyBis)` (`ViewToggles.tsx:55`) gates the hint, and each
`ViewToggle` renders its mark only when it is rendered and `hasTouch()` is
true (`ViewToggles.tsx:22,26`). So the line cannot show without a mark.
`offeredToggles` returns no options unless `run.status === 'done'`
(`model/results_view.ts:89-90`), so the stopped and in-progress rows show
no line and no view mark, as the table says. The set-detail mark is inside
the existing trigger (`SetBonusPopover.tsx:35`), so it appears wherever the
"set detail" figure does, in every run state. Without touch, nothing new is
rendered and the wrapper `div` keeps `className={undefined}`
(`ViewToggles.tsx:24`).

"What a tap does": a tap on a number opens the set-bonus popover (capture
entry 3, `pop` = 1). A tap on a view mark opens a `Popover` that is a
sibling of the `BooleanPicker`, not inside its label, so the box does not
change (entries 4 and 5, `switchChecked` = "false"). The label and box keep
their own handler.

- **R1. The view-option mark is a 15 × 17.5 px tap target, 4 px from the
  label that ticks the box.** `ViewToggles.tsx:24` spaces the mark from the
  picker with `gap-1`, and the trigger at `:27-33` has no padding. The
  visual run measured it: `facts.json`, `918-touch-list.390.vmarkSetPotential`
  is `width 15, height 17.5`, left edge 132.5. The picker's label is a
  `Field.Label htmlFor={config.id}` (`ui/ui-kit/PickerShell/PickerShell.tsx:79-83`),
  so a press on it toggles the option. A finger that lands about 12 px left
  of the mark's centre (half its 15 px width plus the 4 px gap) hits the
  label, and the tap turns "Set potential" or
  "BiS only" on, which changes the list, when the player wanted the
  explanation. WCAG 2.2 SC 2.5.8 (AA) asks for 24 × 24 px, or a 24 px
  circle around the target that touches no other target; here the centre is
  about 11.5 px from the label, under the 12 px that needs. That distance
  assumes the label ends where the picker does; the label's own rect was
  not measured. Verdict:
  PLAUSIBLE. The harness taps only at the centre, so no capture shows a
  near-miss. A hit area grown by padding with an equal negative margin
  would not move the icon. The set-detail mark has no such problem: it sits
  inside the number's 59.5 px button (`fig30972`).

## Spec

**Clean, against option 2 as the owner chose it.**

- Touch screens get the mark before each "set detail" number
  (`SetBonusPopover.tsx:35`) and after "Set potential" and "BiS only"
  (`ViewToggles.tsx:26-37`). The mark is wowsims'
  `<Icon name="circle-question" style="regular" />`, the plan's cited
  pattern (`ReforgeStatCapRow.tsx:59`, `TooltipButton.tsx:15`).
- The line reads exactly `Tap a question mark on this tab to see more
detail.` (`assets/locales/en/upgrades.json`, key `view.tap_hint`) and sits
  above "View options".
- `view.only_bis_tooltip` reads exactly `Show only best-in-slot gear for
{{phase}}.` This also changes the desktop hover text, which is what the
  owner's choice says ("The 'BiS only' explanation gets the new text").
- Desktop without touch is unchanged: capture entry 1 has no hint and no
  mark, and the visual seat found the desktop switch captures
  byte-identical to the pre-918 ones (`visual/918-tap-marks/verdict.md`).

**Player-facing strings, true in every state on screen.**

- The line shows only when at least one view mark shows, and every mark on
  the tab opens on a tap. No other question mark exists on the tab:
  `git grep -n "TooltipButton\|circle-question\|question-circle\|ContentBlock" HEAD -- ui/features/upgrades`
  finds only the two new marks, and the one `ContentBlock`
  (`ExportPanel.tsx:26`) has a title and no tooltip, so it draws no icon.
- `Show only best-in-slot gear for Phase 3 (2.2 - T6).` names the phase
  whose list the filter uses (`bisTagPhase ?? rankedPhase`,
  `ViewToggles.tsx:83`). When that is older than the ranked phase, the
  existing notice under the toggles says so.
- `About Set potential` and `About BiS only` are screen-reader names only.
  The plan listed them under option 2, which the owner chose.

**Added beyond the plan.** The build report names two; this review found
no others.

1. **The width cap on the view-option popover** (`ViewToggles.tsx:32`).
   Without it, wowsims' `Popover` falls back to `max-w-(--available-width)`
   (`ui/ui-kit/Popover/Popover.tsx:79`), and the visual seat saw the
   explanation 864 px wide on one line at 1280. The cap is wowsims' own
   tooltip width, `DEFAULT_MAX_WIDTH` at `ui/ui-kit/Tooltip/Tooltip.tsx:9`,
   so the tapped box is the same width as the desktop hover box for the same
   text (192 px at 1280, 292.5 px at 390, `facts.json`). The owner approved
   "opens the same explanation a desktop hover shows" (plan § For the
   owner, option 2), so this keeps the approved design rather than adding to
   it. Justified.
2. **The sr-only popup title** (`ViewToggles.tsx:34`). Nothing on screen
   changes: the visual seat checked the four tap PNGs for visible title
   text and found none. It names the popup for screen readers. It cleared a
   new axe `aria-dialog-name` "serious" result on all four tap states, and
   it follows the fork's own `SetBonusPopover.tsx:46`. Justified.

## Standards

**One nit.** No comments were added under `ui/`, so the comment rule in
`AGENTS.md` § The forked tab repo holds. Test ids follow the existing
`upgrades-*` names, the kit `Popover` gets its id through `testId`
(`ui/STYLING.md` § 5), and the new keys are in the schema's `properties`
and `required` lists.

- **R2. The width cap copies a private wowsims constant.**
  `ViewToggles.tsx:32` writes out
  `max-w-tooltip max-xl:max-w-tooltip-lg max-md:max-w-tooltip-sm`, the
  value of the unexported `DEFAULT_MAX_WIDTH` (`Tooltip.tsx:9`, the same on
  `upstream/master`). If wowsims changes its tooltip width, the tapped box
  and the hover box stop matching, and nothing fails. Exporting the
  constant means editing a wowsims file, which needs the owner's OK of that
  exact edit, and the drift would be a small visual difference only.
  Wontfix, below.
- **R3. The lock comment leaves out the width cap and the title.** The 918
  entry in `data/wowsims-fork.lock.json` `_comment` describes the marks,
  the line and the text change. It says nothing of commit `da3dc2488`'s
  width cap and sr-only title, though it names four commits. A reader of
  the lock would not know the popover's width was set on purpose.

## Does merging need the owner

**No new decision, if R1 is fixed by a hit area that does not move the
icon.** The owner approved the design and its texts (ticket § Owner's
answers, 2026-12-10, and § Owner's choice, 2026-12-11). What goes beyond
that approval:

- The width cap makes the tapped explanation look like the hover one,
  which the approved option promised.
- The sr-only title changes nothing on screen.
- On a touch screen at 1280, "View options" now sits on its own line above
  the options (Notes). It follows from the approved marks taking room. It
  is not a new choice, but the owner should know before the refilm.

No data shape other code reads, default, dependency, sign-in or check
changes. The two edited hover tests follow the owner's new text; whether
they are kept as they are is the test reviewer's call. If the session fixes
R1 by moving the mark or changing its look, show the owner the new capture.

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                                   |
| --- | ----------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | Adversarial | fixed       | Fork `0fcb63a0a`: trigger gets `-m-1.5 p-1.5`. Capture `vmarkSetPotential` 15 × 17.5 → 25.5 × 28 at 390 and 1280, same centre; every PNG byte-identical (Fix check)             |
| R2  | Standards   | wontfix     | Removing the copy means exporting `DEFAULT_MAX_WIDTH` from a wowsims file, which needs the owner's OK of that exact edit. Drift would be a small visual difference, not a fault |
| R3  | Standards   | fixed       | The 918 entry in the lock `_comment` now names the width cap, the sr-only title and the tap area, and six commits                                                               |
| T   | Tests       | wontfix     | Test review: keep 10, fix 0, delete 0, after 19 mutations (`.scratch/agent-reports/2026-12-11-general-task-918-test-review.md`). Its three nits need no change                  |

## Fix check

Run by the session on 2026-12-11 in the pair, `node --version` printing
`v22.23.2`. R1's fix has no unit test: happy-dom has no layout, so the
evidence is the visual run's measured `rect`, before and after.

- Before, fork `da3dc2488` (builder's run): `918-touch-list` →
  `vmarkSetPotential` is `width 15, height 17.5` at 390 (left 132.5, top 208) and at 1280.
- After, fork `0fcb63a0a` (`index.json` `forkHead` 0fcb63a0a…, `forkDirty`
  false): `width 25.5, height 28` at both widths (left 127.25, top
  202.75 at 390). The centre is unchanged (x 140, y 216.75 at 390), so the
  mark did not move.
- All 22 PNGs are byte-identical to the builder's (`cmp`), so nothing on
  screen changed. The only facts that moved are the two view-mark popups'
  `vpopRect.top`, 5 px lower, since they anchor on the larger trigger.
- Then, in order, each rc on the command itself: `tab-review` rc 0
  (`entries 13, errors 0, a11yFailed 0`); `layout-gate:check` rc 0
  (`layout gate: PASSED`, baseline advanced); `GOFLAGS=-buildvcs=false
desktop-gate:check` rc 0 (`ret PASS, mage PASS, rogue PASS, enh PASS`);
  `TBC_VERIFY_FRESH=1 pnpm verify` rc 0 (`gates: 332 ran, 0 skipped`).

No fresh agent re-ran this: no fix added a test to run before and after,
and the check command ran fresh after the fix.

## Notes

- **Test review.** Keep all 10 added or changed tests; no fix or delete.
  The two hover tests changed for the owner's text still test which phase
  the tooltip names. The main half's `wowsims-fork-desktop.lock.json`
  `passedAt` change it saw came from this review's desktop-gate run; the
  re-run after R1 rewrote it again, and it is committed with the re-pin.
- **"View options" moves to its own line on a touch screen at 1280.**
  `visual/918-tap-marks/918-touch-list-post-run-1280-1.png` against
  `918-no-touch-post-run-1280-0.png`. The two marks make the options row
  wider than the room beside the floated legend
  (`ViewToggles.tsx:66`), so the row drops below it. Hypothesis, untested,
  that it depends on the pane's width and not on touch as such. The visual
  seat rated it advisory.
- **A touch laptop counts as a touch screen.** `hasTouch()`
  (`ui/shared/pointer.ts:1`) is true there too, so a mouse user on such a
  laptop sees the marks and a line that says "Tap". A click on a mark opens
  it as well. The plan said "Desktop without a touch screen is unchanged",
  and the owner chose that plan.
- **The harness's `tap` does not check for `touch: true`.**
  `scripts/tab-harness/test-review.mjs:178-190` sends touch events whatever
  the entry says. The header comment says a tap needs `touch: true`. A
  manifest that leaves it out would send touch events to a page that is not
  emulating touch. No current manifest does. Each entry opens its own
  target and closes it (`test-review.mjs:318`), so touch emulation does not
  leak from one entry into the next.
- **The fork commit is not pushed.** The lock says `"pushed": false`, and
  `git branch -r --contains da3dc2488` in the fork lists nothing. Pushing
  fork branch `fix/918-tap-marks` to `origin` comes before the merge
  (`docs/agents/paired-worktrees.md` § Land it on dev).
- **Verify 5 ran on a scratch copy of the manifest** so the builder's
  captures and `verdict.md` in `visual/918-tap-marks/` stay as the visual
  seat judged them. The session's run after R1 then wrote into that folder;
  its PNGs are byte-identical to the ones the seat judged (Fix check).
- **Merge check, run on this file.**
  `python3 scripts/check_merge_ready.py --branch fix/918-tap-marks --review docs/reviews/fix-918-tap-marks.md`
  exited 1 during the review with three `unknown disposition 'pending'`
  failures (R1, R3, T), as intended. With the rows settled it prints
  `merge-ready: ok` and exits 0. It also
  warns, as advice only, that open ticket 608 names
  `scripts/tab-harness/test-review.mjs`. 608 is about later captures in a
  hovered `pane: false` entry. This branch adds `touch` and `tap` and does
  not change capture, and each 918 popover entry has the popover as its only
  capture (plan § Step 5), so 608 does not bear on this branch.
