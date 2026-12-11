Status: closed
Type: feature
Origin: owner, 2026-12-10, in chat, after watching the phone clip `.scratch/pr-demo/4-mobile.mp4`: "we may need to say something on mobile, some instruction abive like tap a set dps number to see a set bonus and show some symbol or indicator on it"
Blocks: refilming the PR media (`.scratch/pr-demo/shot-list.md`)
Blocked by: none
Related: 916, 917
Plan: `.scratch/stage-gate/916-phone-review-fixes/plan-918.md` (option 2, chosen by the owner 2026-12-11)

# On a phone, nothing says a set piece's DPS can be tapped

On a phone, a tap on a set piece's DPS figure opens its set-bonus
popover (`.scratch/agent-reports/2026-12-10-general-task-film-mobile-short.md`).
Nothing on the page says so.

Today the figure has a dotted underline, with "set detail" under it, on
every screen size (`.scratch/pr-demo/set-bonus-popover.png`). The owner
asks for an instruction above the list on phones, and a symbol or
indicator on the figure.

## Done means

- On touch screens, one plain line above the list says to tap a set
  piece's DPS to see its set bonus. It shows only when the list holds
  such a figure.
- That figure carries a symbol or indicator, taken from a wowsims
  pattern where one fits (cite file:line).
- The owner approves the line's text and the indicator before the
  build.
- Desktop is unchanged unless the plan says why it should change.

## Noted, not in scope

The film report found that tapping the Set potential box on a phone
shows no tooltip, so the explanation of that view option cannot be
reached on a phone. The owner has not asked about it.

## Owner's answers, 2026-12-10

- **On the proposed line** (`Tap a DPS number marked "set detail" to see
  its set-bonus breakdown.`): "sure thats fine, if yhats the only thing
  that gets a tooltip.habe a subagent look into yhis because i have a
  feeling it might not be, which would make your understanding and
  attempt to make text potentially super stupid".
- **On the circled question mark** in front of the number, on touch
  screens only: "sure, in which case that also changes the instruction
  text". So the line points at the mark, not at "set detail".

The line and the mark wait for the inventory. If other parts of the tab
have hover content, the design changes to fit them.

## Hover inventory, 2026-12-10

The owner's guess was right. The set-bonus popover is not the only hover
content in the tab, but it is the only one a tap opens on a phone. The
Set potential label, the BiS only label, the sim-set chips, the item
name, the source link and the star and swap buttons all show something
on hover that a tap never shows. wowsims' own pages do nothing special
on touch. Source: `.scratch/agent-reports/2026-12-10-general-task-tab-hover-inventory.md`.
The first 918 build was parked, unpushed, on fork branch `hold/918-on-917`
(7d18a6349) and main-repo branch `hold/918-harness` (3d401ed8). Both were
deleted on 2026-12-11, after this ticket merged.

## Owner's choice, 2026-12-11

Asked what "BiS only" is and whether it has a tooltip, the owner said of
the proposed text `Show only items in wowsims' gear sets for {{phase}}.`:
"your proposed text is better but too wordy (they're obviously wowsims
and the sets are obviously gear sets, but sets also implies sets with set
bonuses, so just gear or items). but tapping a checkbox shouldnt make a
tooltip pop up anyway, it should check and uncheck it. maybe they can tap
the label, thats fine."

Then, to Q15 ("How far should the question mark go on a phone?"), the
owner answered "2". Option 2 as asked: "the numbers get the mark, and so
do "Set potential" and "BiS only", each with a mark after its label.
Tapping a mark opens the explanation; the box and label still just tick
and untick. A line reads `Tap a question mark on this tab to see more
detail.` The "BiS only" explanation gets the new text above." The new
text: `Show only best-in-slot gear for {{phase}}.`

Closed 2026-12-11: merged to `dev` in 0436e1ae (fork 98a2ae7c1 on
`feat/upgrades-tab-react`, pushed to origin), reviewed in
`docs/reviews/fix-918-tap-marks.md`. On touch screens a circled question
mark sits before each set-detail figure and after "Set potential" and
"BiS only", and a line reads `Tap a question mark on this tab to see more
detail.`; tapping a view-option mark opens its explanation without ticking
the box. On every screen, the "BiS only" explanation now reads `Show only
best-in-slot gear for {{phase}}.`; nothing else changed without touch. Captures at 1280 and 390, with and without
touch, are in `.scratch/stage-gate/916-phone-review-fixes/visual/918-tap-marks/`.

Verified by: tbc-new-fork@98a2ae7c1; `docs/reviews/fix-918-tap-marks.md`
