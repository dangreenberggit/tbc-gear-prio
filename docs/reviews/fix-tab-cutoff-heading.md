# Pre-merge review — fix/tab-cutoff-heading

Diffed against: the fork `d64e7a1a9..44ee22f94` on fork branch
`fix/tab-cutoff-heading` (`d64e7a1a9` is the pin on `dev`; one commit),
and this repo `46c2e5ae..HEAD` (`dev`): the lock bump to `44ee22f94`, the
regenerated `data/sim-implemented-effects.json`, the reworded reason of one
existing entry in `data/wowsims-fork-a11y-baseline.json`, the advanced
`data/wowsims-fork-layout.lock.json` and this file. 2 fork files changed,
`BelowCutoffGroup.tsx` and its test; neither exists in upstream
`upstream/master` (`git cat-file -e upstream/master:<path>` failed for
both), so no upstream wowsims file changed.

What the branch is for: after `fix/tab-time-left` merged (`dev` at
`46c2e5ae`), the layout gate's a11y check warned 11 times (moderate) about
heading-order on the `<h6>` in the below-cutoff group
(`div[data-testid="upgrades-below-cutoff"] > .m-0`). The brief asked for
the level that fits the headings around it, or a plain element if that
reads better; to follow what wowsims does, with file:line; to look the same
as before; and for the gate to give no heading-order warning for it, with no
new baseline entry.

## What changed

| Where                                  | Change                                                                                                                                        |
| -------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| fork `BelowCutoffGroup.tsx:31`         | `<h6 className="m-0">` becomes `<h3 className="m-0 text-(length:--h6-font-size)">`                                                            |
| fork `BelowCutoffGroup.test.tsx`       | The last test asserts the trigger sits in a level-3 heading                                                                                   |
| `data/wowsims-fork.lock.json`          | Pin `44ee22f94` on `fix/tab-cutoff-heading`, `pushed: false`, dated `_comment` sentence                                                       |
| `data/sim-implemented-effects.json`    | Regenerated; only `forkCommit` moved                                                                                                          |
| `data/wowsims-fork-a11y-baseline.json` | The existing `content-block-title` heading-order entry's reason is rewritten; `mayNotFire` stays; no entry added (2 entries before and after) |
| `data/wowsims-fork-layout.lock.json`   | Advanced by the green layout gate run                                                                                                         |

The pattern followed: upstream
`ui/features/gear/components/GearPicker/QuickSwapList.tsx:57` is
`<h3 className="mb-0 px-2 pt-2 pb-2 text-center text-(length:--h6-font-size)">`,
a heading at the level that fits, kept at h6 size. The heading before the
group on the page is the sidebar's `<h3>` "Stats"
(`ui/features/character-stats/components/CharacterStats/CharacterStats.tsx:90`),
so an h3 after it passes axe's heading-order rule. Keeping the trigger
inside a heading follows upstream's Accordion
(`ui/ui-kit/Accordion/AccordionItem.tsx:17`, `render={<h6 />}`), cited for
the structure only, not the level. `ui/styles/base.css:77-127` gives every
heading level the same margin, weight and line height, so with the size
class the h3 renders as the h6 did.

## Checks

At `44ee22f94` with the re-pin in the main tree: `pnpm verify` rc=0,
"gates: 1552 ran, 0 skipped". `pnpm layout-gate:check` rc=0, "layout gate:
PASSED. Advanced the baseline to 39d86a181b94..."; verdict `outcome
measured, pass true, failed 0, a11yFailed 0, staleBaseline []`. Its a11y
findings are 11 heading-order (moderate, baselined) on the export panel's
title (`div[data-testid="upgrades-export"] > .ui-content-block-header…`)
and none on `upgrades-below-cutoff`; before the branch, the same gate
reported 11 heading-order findings on the group, not baselined.

Fork tests: `npx vitest run` of the BelowCutoffGroup, ResultsPane and
ResultsPanes tests, 37 passed; canonical-classes `Total: 0`. Fix check: the
test "puts its button in a level-3 heading" fails with the `d64e7a1a9`
component (`<h6>`; "Tests 1 failed | 4 passed (5)") and with the first h4
version, and passes at `44ee22f94` ("Tests 5 passed (5)"). The author ran
the fix check, not a fresh agent.

Look: a probe on the gate's harness (`serveTab`, `loadFixturePage`)
lists the visible headings as H2 toast, H3 "Stats", H3 group, H6 export
title, with axe flagging the export title only; computed styles of the
group's heading match the h6's.

## Findings

- **CR1 (code review).** The first version used `<h4>`, which puts the group
  under the sidebar's "Stats" in a screen reader's heading list, though the
  group is not part of Stats. Evidence: the probe's heading list at
  mock-balance@653, H2 toast, H3 "Stats" (`inTab: false`), H4 group. h3
  matches QuickSwapList:57 exactly and still passes heading-order.
- **CR2 (code review).** The first version dropped `mayNotFire` from the
  `content-block-title` entry. `pnpm tab-review` reads the same baseline
  (`scripts/tab-harness/test-review.mjs:435-437`) and would print
  "never fired this run -- remove it" for a capture made before a run, where
  the export panel is not on screen. Evidence: the layout gate's pre-run axe
  reports 0 warnings at all four widths.
- **T1 (test review).** The test was named "puts its button in a level-4
  heading, one below the sidebar Stats heading"; the unit render cannot see
  the sidebar, so the name claimed more than the test checks.

## Disposition

| ID  | Axis | Disposition | Ticket / note                                                                                                                |
| --- | ---- | ----------- | ---------------------------------------------------------------------------------------------------------------------------- |
| CR1 | code | fixed       | `<h3>`; the test "puts its button in a level-3 heading" failed on the h4 code (1 failed, 4 passed) and passes on `44ee22f94` |
| CR2 | code | fixed       | `"mayNotFire": true` restored; the reason says the panel shows only after a run                                              |
| T1  | test | fixed       | renamed to "puts its button in a level-3 heading"                                                                            |

## Notes

- The export panel's ContentBlock title is an upstream `<h6>`
  (`ui/ui-kit/ContentBlock/ContentBlock.tsx:46`, `header?.titleTag || 'h6'`). It now follows an h3,
  so its baselined heading-order warning fires on every capture that shows
  the panel (11 in the layout gate). It was already baselined; fixing it
  needs an edit to the upstream ContentBlock, which needs the owner's OK.
- Fork `44ee22f94` is not pushed (`pushed: false` in the lock).
- Before and after look the same: computed styles match, and the PNG crops
  of the group at 375, 653 and 1280 px for mock-balance and mock-many-rows
  are byte-identical (`cmp`).

## Merge needs the owner

Yes, as for every fork re-pin: it changes the markup players' screen
readers see, and the fork commit is not pushed yet.
