Status: open
Type: bug (known limit; no player report)
Origin: .scratch/agent-reports/2026-12-02-general-task-unneeded-tests-rank.md (finding B1), trimmed in .scratch/agent-reports/2026-12-02-general-task-trim-tab-tests.md
Blocks: none
Blocked by: none

# Set pieces of one two-slot type never reach their bonus

A set whose pieces share an item type that fits two slots (two rings, two
trinkets, two one-handers) gets no set credit for a bonus those pieces
must reach together. The player sees no set line for that bonus on the
pieces' rows, as if the set had no bonus in reach.

The cause is `selectAddedPieces` in
`vendor/tbc-new-fork/ui/features/upgrades/model/engine/set-value.ts`. It
keys each candidate to one sim slot (`slotIndexForPoolEntry`, the first
slot the pool slot maps to) and keeps the best candidate per slot. Two
rings both key to finger1, so only one survives and the set reaches one
piece: `insufficient-pieces`.

Example: Zanzil's Concentration, set 462, rings 19893 and 19905. With
both in the pool and a model 2pc of 40, the run has no set-bonus entry
for 462 and no bonus-gear sim. The worked case is 511-A3R in
`docs/set-bonus-fixture-derivations.md` ("known limit d").

A test pinned this limit until 2026-12-02: fork
`ui/features/upgrades/model/rank_set_bonus_gear.test.ts`, "two set rings
key to one slot, so their 2pc is out of reach". It was deleted because it
would fail on the fix, and this ticket now holds the record. The 511-A3R
`Test:` line still names it.

Which TBC sets in the tab's pool have two pieces of one two-slot type is
unverified.

## Done looks like

A failing test first: the 511-A3R scenario (both rings in the pool,
nothing worn, 2pc 40) gets a measured 2pc entry for set 462, with the
rings placed in finger1 and finger2. Then `selectAddedPieces` places a
second piece of a two-slot type in the type's other slot when that slot
holds no worn piece of the set. The 511-A3R entry in
`docs/set-bonus-fixture-derivations.md` names the new test.
