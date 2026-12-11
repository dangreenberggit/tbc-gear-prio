Status: closed
Type: bug
Origin: owner, 2026-12-10, in chat, after watching the phone clip `.scratch/pr-demo/4-mobile.mp4`: "the tooltip in that video showed a line above total but there's nothing above it, raising the question of why the line is there"
Blocks: refilming the PR media (`.scratch/pr-demo/shot-list.md`)
Blocked by: none
Related: 917, 918

# The set-bonus popover draws a line above "Total" with nothing above it

A set piece's DPS popover opens with a "Total" row that has a rule
above it, but nothing sits above that rule. Seen with Set potential off
on Thunderheart Gauntlets (small run, Feral):

- on a phone: `.scratch/pr-demo/4-mobile.mp4`, 3.5 to 5.5 s;
- at desktop width: `.scratch/pr-demo/set-bonus-popover.png`. Two line
  segments run above "Total" and "+0.4".

## Done means

- The rule above "Total" shows only in the states where rows sit above
  it. If no state puts rows there, the rule is gone.
- A test covers the states the popover can be in, including Set
  potential off and on.
- The popover is seen at desktop and phone width, with Set potential
  off and on.

Closed 2026-12-10: merged to `dev` in d825388d (fork bb66f5818 on
`feat/upgrades-tab-react`, pushed to origin), reviewed in
`docs/reviews/fix-916-phone-review.md`. The Total row's rule now shows only
when a line sits above it; captures at 1280 and 390 with Set potential off
and on are in `.scratch/stage-gate/916-phone-review-fixes/visual/916-total-rule/`.

Verified by: tbc-new-fork@bb66f5818; `docs/reviews/fix-916-phone-review.md`
