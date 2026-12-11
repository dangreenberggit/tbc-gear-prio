# Pre-merge review — ticket 916, the line above "Total"

Ticket: `.scratch/carry-forward/issues/916-tab-popover-line-above-total.md`
(owner, 2026-12-10, after the phone clip: "the tooltip in that video showed
a line above total but there's nothing above it, raising the question of
why the line is there").

Reviewed ranges:

- Main, on `fix/916-phone-review`: `caf295d1..70ce0ad6`. It holds `3d401ed8`
  (917 and 918 harness work) and `d031452f`, which undoes it.
  `git diff --stat caf295d1 70ce0ad6` lists only
  `data/sim-implemented-effects.json` and `data/wowsims-fork.lock.json`
  (4 lines), so the net change is the re-pin. Both harness commits are
  to be squashed out before merge. 917 and 918 were not reviewed.
- Fork, `vendor/tbc-new-fork` on `fix/916-phone-review`:
  `ca323088c..bb66f5818`, one commit, four files under
  `ui/features/upgrades/`.

The reviewer did not build the branch. The test review was a separate
agent's job; its result is under Notes.

## Build check

All run in the pair on 2026-12-10, `node --version` printing `v22.23.2`
each time.

| Plan Verify | Command                                                                                | rc      | Result                                                                                                                                                                       |
| ----------- | -------------------------------------------------------------------------------------- | ------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1           | fork `vitest run ui/features/upgrades ui/i18n ui/canonical_classes.test.ts`            | 0       | `Test Files  109 passed (109)`, `Tests  1265 passed (1265)` (second run; see Notes)                                                                                          |
| 2           | grep for names that 917 removed                                                        | not run | 917 is withdrawn, so these names stay; the check does not apply to 916                                                                                                       |
| 3           | `TBC_VERIFY_FRESH=1 pnpm -C <pair> verify`                                             | 0       | `gates: 332 ran, 0 skipped`; `fork tests check ok at fork commit bb66f5818ee6 ... Test Files  376 passed (376)`; `fork lint check ok ... fork type-check clean, oxfmt clean` |
| 4           | `pnpm -C <pair> layout-gate:check`                                                     | 0       | `layout gate: PASSED. Advanced the baseline to e650a4862f32...`, `"failed":0,"a11yFailed":0`                                                                                 |
| 5           | `GOFLAGS=-buildvcs=false pnpm -C <pair> desktop-gate:check`                            | 0       | `desktop-gate: PASS (ret PASS, mage PASS, rogue PASS, enh PASS).`, `recorded the pass in data/wowsims-fork-desktop.lock.json`                                                |
| 6           | `pnpm -C <pair> tab-review` on a scratch copy of `visual/916-total-rule/manifest.json` | 0       | `tab-review: captured cleanly.`; Total `borderTopWidth` is `0px` on the popover that opens on Total and `1px` on both ruled popovers, at 1280 and 390                        |

Verify 4 and 5 rewrote `data/wowsims-fork-layout.lock.json` and
`data/wowsims-fork-desktop.lock.json`. They are committed with the re-pin.

## Adversarial

**Clean.** The Total row gets `ruleAbove: true` only when an earlier entry
is a line (`ui/features/upgrades/utils/set_bonus_labels.ts:153`). The `dt`
and `dd` draw their top border only under the `data-rule-above:` variant
(`SetBonusPopover.tsx:49-63`). Every entry order in the plan's table
"Rule above Total" gives the expected result, and the captures confirm it
at both widths with Set potential off and on. `setBonusPopoverText` has
one caller, `SetBonusPopover.tsx:41`, so no other view changes.

## Spec

**Clean.** Each point in the ticket's Done means holds:

- The rule shows only where lines sit above Total: the Set potential off
  popover that opens on Total has no rule (`0px`), and the popovers with
  item stats, breaks or Set potential lines above Total keep it (`1px`).
- Tests cover the states with a total, Set potential off and on, in
  `set_bonus_labels.test.ts` (describe "the rule above the total") and
  `SetBonusPopover.test.tsx`. The separate-outcomes popover has no Total.
- The popover was captured at 1280 and 390 with Set potential off and on
  (`.scratch/stage-gate/916-phone-review-fixes/visual/916-total-rule/`).

The branch adds nothing the ticket did not ask for.

## Standards

**Clean.** No comments added, so the comment rule in `AGENTS.md` § The
forked tab repo holds. The new `data-rule-above` attribute and variant
follow the `data-muted` pattern already on the same elements. The lock's
`_comment` entry for 916 matches the diff. No engine file changed, so no
provenance row moves.

## Does merging need the owner

Yes. The change alters what players see: it removes a line from the
set-bonus popover. The pre-merge-review skill counts any UI change as one
the owner decides. The change does exactly what the owner's ticket asked
for and nothing more, so the owner only needs to look at the four popover
captures.

## Disposition

| ID  | Axis | Disposition | Ticket / note |
| --- | ---- | ----------- | ------------- |

## Notes

- **Test review: clean.** Keep 8, fix 0, delete 0, so the Disposition
  table has no rows. Report:
  `.scratch/agent-reports/2026-12-10-general-task-916-test-review.md`.
- **Gate locks.** Verify 4 and 5 rewrote the layout lock (baseline
  `e650a4862f32...`) and the desktop lock. They are committed with the
  re-pin, as the plan says.
- **First Verify 1 run timed out.** It failed 2 of 109 files on timeouts:
  `ui/canonical_classes.test.ts` (hook, 40 s) and
  `model/engine/meta-repair.test.ts` (5 s). Load average was 21 on 20 cores.
  Neither file is in the diff. Run alone, both passed (`Test Files  2 passed`).
  The full suite passed on the second run, and in verify.
- **The rule is drawn in two pieces.** Where the rule shows, it is two
  segments with the grid's column gap between them. The `dt` and `dd` each
  carry a border. That was true before this change and the ticket does not
  ask about it.
- **A heading straight above Total gets no rule.** The new check counts
  only lines. Reading `potentialLines` in `model/set_bonus_popover.ts:83-108`,
  the model never puts the "Set potential" heading above Total with no
  line under it. Hypothesis, untested.
