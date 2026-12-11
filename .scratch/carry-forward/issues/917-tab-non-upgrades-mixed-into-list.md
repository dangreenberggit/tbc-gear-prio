Status: closed (withdrawn by the owner, 2026-12-10)
Type: bug (amends the owner's 528 ruling)
Origin: owner, 2026-12-10, in chat, after watching the phone clip `.scratch/pr-demo/4-mobile.mp4`: "the non-upgrades are also showing on the list with no separation or expansion, which is just clutter and confusing and wrong"
Blocks: refilming the PR media (`.scratch/pr-demo/shot-list.md`)
Blocked by: none
Related: 528, 916, 918

# BiS items that are not upgrades are mixed into the upgrades list

## Withdrawn, 2026-12-10

Asked what the new group's heading should say, the owner answered: "i
see. i didnt realize it was because they fit a selected tag. nevermind.
thats just a bad example to use as a demo". The rows stay in the main
list as they are. Nothing was built for this ticket.

The owner also said, on whether the group should start open or closed:
"obviously closed. your "october ruling" comment is not a ruling on
this and is llms playing telephone". The 528 ruling decided whether BiS
items show at all. It did not decide whether a group starts open or
closed.

The main list shows BiS-list items below the 3 DPS bar beside the real
upgrades, sorted by their gain and marked "(Not an upgrade)". Nothing
sets them apart and nothing folds them away. In the small Feral run,
rows 4 to 12 of 12 are such rows, for example "+2.7 Ring 1", "-2.8",
"-8.9 Neck" and "-12.2 Back" (`.scratch/pr-demo/4-mobile.mp4`,
`.scratch/pr-demo/set-bonus-popover.png`). In the full-list run they
are rows 15 to 17 (`.scratch/pr-demo/bottom.png`).

## History

This came from ticket 528 (closed), which records these verbatim:

- **The owner's first words, 2026-09-30:** "its interesting that a
  'bis' item (in this case the bis head, cursed vision etc) wont even
  show if its negative. maybe we should make an exception to show bis
  items."
- **The ruling, 2026-10-11:** the owner chose option A, "put BiS items
  in the main table anyway. You see them without a click."
- **The option not chosen:** B was "a small open group under the
  table".

528 asked that BiS items not be hidden inside the big "N items that
gain less than 3 DPS" fold. This ticket keeps that, and adds what the
owner now asks for: the non-upgrades sit apart from the upgrades.

## Done means

- The main list holds only rows that clear the 3 DPS bar.
- BiS-list rows below the bar appear in their own group, apart from
  the upgrades and apart from the small-gains fold. The group is
  labelled with its count. The owner approves its label and whether it
  starts open or closed before the build.
- With Set potential on, a row whose summed gain clears the bar moves
  into the main list, and moves back when it is turned off.
- The slot tabs, BiS only, Filter by source and the export behave the
  same as now for these rows. The export still leaves them out.
- Every string is true in every state: no such rows, all rows such
  rows, a slot tab open, and Set potential on.
- Tests cover which rows land in which group.
