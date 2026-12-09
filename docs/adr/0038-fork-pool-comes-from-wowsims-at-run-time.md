# ADR-0038 — The fork's candidate pool comes from wowsims at run time

**Status:** accepted
**Date:** 2026-10-18
**Supersedes for the fork:** [ADR-0028](0028-pool-membership-precedence-local-universe-primary-wowsims-audits.md) § Decision ("Membership stays local"). ADR-0028 still holds for this repo's builder and CLI.
**Related:** [ADR-0029](0029-borrow-the-decision-derive-with-a-gate-or-justify-the-copy.md), [ADR-0036](0036-the-fork-follows-upstream-master-by-merge.md); tickets `.scratch/carry-forward/issues/505-fork-candidate-pool-should-use-wowsims-item-source.md` (closed by this ADR), `293-wowhead-source-attribution-backfill.md`, `676-badge-honor-holiday-items-need-a-source-input.md`, `17-phase2-plus-no-source-gap.md`, `173-nothing-detects-the-next-silently-dropped-item.md`, `686-bis-sets-are-chosen-by-preset-name.md`, `688-off-spec-tier-pieces-have-no-token-row.md`, `689-fork-item-fact-gate-checks-one-folder.md`; stage `.scratch/stage-gate/tab-wowsims-items/` (gitignored, owner's checkout)

## Context

Until this ADR the fork's Upgrades tab ranked candidates from 44 bundled
universe files (`ui/features/upgrades/model/data/<spec>-p<N>.universe.json`,
p2 to p5 for 11 DPS specs). Each file was a byte copy of this repo's
`data/universes/<spec>-p<N>.json`, which `scripts/assemble_universe.py`
builds from the wowsims item database plus AtlasLoot, Wowhead lists,
token maps and hand-written includes. The tab also read each row's source
text, BiS tags and token id from those files.

The owner ruled on this, in these words:

- 2026-09-24 (ticket 505): "items come from wherever wowsims gets items from
  as far as this fork is concerned."
- 2026-10-17: "Yes: tier-token and Sunmote exchange data is the one stated
  exception the fork may carry. Plan ticket 505 with everything else from
  wowsims only."
- 2026-10-17: "we should be especially careful not to put lots of effort
  into building a second source of truth, which is already generally a bad
  idea unless there is a specific reason it is very necessary and _also_
  isn't an actual second source of truth on a specific thing (for example,
  missing items that for some reason are needed is one thing--items that are
  on wowsims already with the info needed and then "atlasloot has different
  IDs" is immediately suspicious)"
- 2026-10-17: ""only ret or feral" is a smell. for development it makes
  sense, for the app it sounds absurd like a 2nd or even 3rd source of truth
  in one line you mentioned. yikes. if wowsims has no named source for it
  then fine. thats an issue for wowsims for another day, not our job"
- 2026-10-17, about the AtlasLoot, Wowhead and hand-written inputs: "they
  can be in tbc gear prio but not the upgrades tab repo"
- 2026-10-17: "Precisely. token items seem to be the kicker." and "no, this
  seems to also include sunmote items"

## Decision

The tab builds its pool at run time, per spec and phase, in
`vendor/tbc-new-fork/ui/features/upgrades/model/pool_source.ts`
(`buildPool`, `selectPool`). The fork bundles no universe file.

### The pool rule

For spec S at phase p, an item is a candidate when all of these hold:

1. It is in `sim.db`, `canEquipItem(item, S, undefined)` accepts it
   (`ui/sim/proto/items.ts`, the rule wowsims' gear picker uses), and its
   `item.type` maps to one of the 14 pool slots (type 13 is `weapon`).
2. It is not one of the 7 Kael'thas temporary legendaries
   (`model/engine/kael-temp.ts`) and not in wowsims' `MISSING_ITEM_EFFECTS`
   (`ui/sim/constants/missing_effects_auto_gen.ts`, 450 ids).
3. It meets the floor or is in a preset set:
   - **Floor:** `item.phase <= p`, quality epic or better, and base item
     level (`scalingOptions[0].ilvl`) 100 or more, or an "effect record
     present" (see below).
   - **Preset clause:** the item is in one of S's wowsims preset gear sets
     whose phase (see "Preset phase") is `<= p`. This brings back 383 rows
     the floor removes, such as 8345 Wolfshead Helm and 28288 Abacus of
     Violent Odds.
4. The heroic five-man switch passes it (see "Heroic five-man drops").

**The floor is an engineering decision, not an owner ruling.** The tab sims
every candidate in a loop. wowsims' gear picker as is gives 177,761 rows
over the 44 spec-phase cells, about 5.4 times the old 32,796. The rule
above gives 36,945 rows with the heroic box unticked and 38,897 with it
ticked, 1.08 to 1.32 times the old cells.

**"Effect record present"** (`hasEffectRecord`): db.json gives the item an
`itemEffects` record and `MISSING_ITEM_EFFECTS` does not name it. It is not
"simulated": the page cannot see Go's id-keyed effect registrations. Ten
old epics have a record but no registration, so they join without a
simulated effect: 16448, 16463, 16555, 16571, 17142, 18646, 22003, 23073,
23838 and 23839 (196 rows). Their records have the same fields as Mark of
the Champion (23206, 23207), which is simulated, so no db.json field tells
them apart. They stay; a hard-coded id list would be a second source of
truth.

The exemption keeps 16 of the 17 low-level epics that the old lists ranked
for their effects (both Mark of the Champion, Earthstrike, the ZG charms
and others). The one it loses is **19019 Thunderfury, Blessed Blade of the
Windseeker** (ilvl 80; db.json gives it no `itemEffects`), 20 rows. Under
the owner's 2026-10-17 ruling that is a wowsims data gap, not ours to fill.

No pre-TBC zone exclusion, no ret two-hand-only rule, no feral no-polearm
rule, and no class-restricted-sets file. No owner words set any of them;
they were agent or SME-gate decisions for the builder.

### Heroic five-man drops

`HEROIC_FIVE_MAN` in `pool_source.ts` takes `exclude`, `include` or
`include-unticked`; all three are built and tested. Its value is
`include-unticked`. An item whose every source is a heroic drop outside
Magisters' Terrace (zone 4131) is in the pool, under the Sources dialog's
"Heroic dungeon" entry, which starts unticked. So a default run ranks what
`exclude` would rank, and one tick adds 76 items (1,948 rows).

Note, 2026-12-08: the three-value setting is gone (fork commit `4f4db98bc`,
branch `feat/pr-loc-cuts`). The pool now always takes heroic five-man drops,
and `DEFAULT_OFF_SOURCE_KEYS` in the fork's `model/settings_pool.ts` starts the
"Heroic dungeon" source unticked, as `include-unticked` did.

The owner's words on heroic dungeons, both from 2026-08-03 and about the
builder:

- "magisters terrace only but we should be aware that phase 1 may include a
  broader array of dungeons when we get to it (lowest priority)"
- "obviously if a heroic dungeon drops "bis" or extremely good gear and it
  becomes available in say phase 5 that needs to be included. the wowhead
  "gap" is the hint"

Asked on 2026-10-18 to choose for the fork, the owner answered "1", the
option worded: "Add it, but leave it switched off. The heroic gear shows up
as a "Heroic dungeon" checkbox in the tab's Sources list. The box starts
unticked. By default the tab ranks exactly what it ranks today, and a player
can tick the box to include heroic gear."

**Magisters' Terrace drops of either difficulty key under the "Magisters'
Terrace" zone row,** which starts ticked. So the 19 Magisters' Terrace
heroic epics the old lists ranked (Shard of Contempt, Timbal's Focusing
Crystal, Commendation of Kael'thas, 34601 to 34616; 135 rows) stay in every
default run. Their Source cell reads "Magisters' Terrace (H)", with "H" from
upstream's `difficultyNames` (`ui/sim/proto/names.ts`), as upstream's own
source block prints it.

One item leaves ret's default run: **27484 Libram of Avengement.** Its only
db.json source is a heroic Blood Furnace drop, so it sits behind the
unticked box.

### Preset phase and BiS tags

`presetPhase(preset) = preset.phase ?? max(item.phase)` over the preset's
items. Five specs declare `phase`; for the six that do not, the newest item
decides. The BiS sets at phase p are **every** preset whose phase is the
newest preset phase `<= p`. wowsims' `PresetGear` has no BiS field, and no
preset is told apart by its name. Items of a BiS set get `bisTags: ["BiS"]`
and `bisSets`; items of any preset get `curatedSets`. The new pool tags 858
rows over the 44 cells (the old lists tagged 788).

The first build of this ADR also dropped presets whose name matched
`/pre[- ]?raid|prebis|realistic|\balt\b|bulwark/i`. The pre-merge review
flagged that as a name-reading rule (ticket 686), and the owner ruled on
2026-10-18: "i dont care if it gets a mark that says bulwark or "alt"
(usually a bis alternative that wowsims or the user thought worth noting)".
Fork `c61cc72d6` removed the rule. That adds 16 BiS rows at phases 2 to 5:
ret p3 to p5 tag 28485 Bulwark of the Ancient Kings, feral p2 tags the five
items of its "Alt 6%" and "Alt 9%" sets, and shadow p2 tags the eight items
of its pre-raid set. At phase 1 every spec's pre-raid set now counts too.
Those sets are also selected by default, so their items show the set's name
as a badge ("Bulwark", "Alt 6%", "Pre-raid").

Two more visible effects:

- Feral p4 and p5 BiS badges follow the fork's own p4 and p5 sets. The old
  feral lists used the p3 sets because the p4 and p5 files were never
  vendored.
- Shadow's "P2 Preset" counts as phase 3, because it holds 281735 Dark Iron
  Smoking Pipe, which db.json marks phase 3. So shadow p2 tags its two
  phase-1 sets (P1 Preset and Pre Raid Preset), and p3 to p5 tag both the P2
  and P3 Presets. Session ruling: follow wowsims' item phase, edit no preset
  file, read no phase from a name.

The warrior and hunter DPS pages each hold two builds' gear sets, which
wowsims' gear tab shows under two headings (the preset's `group`): Fury and
Arms, Beast Mastery and Survival. Both builds' sets are BiS sets, so with the
Arms build loaded, Fury's picks that miss the cutoff still show in the main
table (ticket 810). The owner ruled on 2026-11-06: "it should use the tags
wowsims has for that site (for example i think all dps warriors are probably
one site with two talent preset options, not different tabs)"; then, asked to
choose between a label that names the build and hiding the other build's rows
by a guess from the talents: "label". For hunter, wowsims saves no build
choice, only talents and gear. For warrior, the simple rotation settings save
a Fury or Arms choice (fork `proto/warrior.proto`, `DpsWarrior.Rotation.spec`),
but the default rotation is picked from the talents and does not read it
(fork `ui/specs/warrior/dps/spec.ts`, `autoRotation`). So on neither page does
one saved value say which build is loaded, and hiding would rest on a guess.

So on a page whose gear sets sit under more than one heading, every badge for
a gear set names that set's heading after its name, such as "BIS (Fury)" or
"DW - 6% hit (Survival)", and the pool's own "BiS" badge on a row in no
selected set names the headings of the BiS sets that hold the item, such as
"BiS (Fury)". The rows stay where they are. A badge gets its phase in front
only when another selected set of the same heading and name holds the item
("P3 BIS (Fury)"), so an item in both builds' phase-4 sets reads "BIS (Fury)"
and "BIS (Arms)". Pages with one heading or none keep their badges (fork
`settings_pool.ts`, `rowTags` and `bisHeadingIndex`; fork commit `38e0614f3`).

### Sources

`ui/features/upgrades/utils/item_sources.ts` (`sourcesOf`) builds each row's
sources from wowsims' facts: `item.sources` named through
`sim.db.getZone`/`getNpc` and upstream's `professionNames`,
`REP_FACTION_NAMES` and `REP_LEVEL_NAMES`, and `isPVPItem` for arena gear
("PvP vendor · Arena", no season: wowsims' season table is not TBC's). An
item wowsims gives no source shows "Source not recorded".

The `badge` and `world` source kinds stay in the ported `ItemSource` type
(`model/engine/pool.ts`), because `pnpm engine-port-drift:check` compares
that union member for member with `packages/core`. Nothing in the fork
builds them.

### The one exception: `tier-exchange.json`

wowsims states no tier-token or Sunmote exchange. The fork carries one
copied file, `model/data/tier-exchange.json`, written by
`scripts/generate_fork_exchange.py` from `data/two-hop/<spec>-tokens.json`,
`data/two-hop/tank-healer-tokens.json` and `data/two-hop/sunmote-pairs.json`:
306 tier piece to token rows (54 tokens) and 28 Sunmote pairs. It gives tier
pieces their token source and the export's token id, and Sunmote upgrades
their source. It holds no spec and no date.

The first build had 198 token rows, from the 11 DPS specs' maps only. The
pool offers every tier set a class can wear, as wowsims' gear picker does
(`canEquipItem` has no spec or role test), so 108 tank and healer pieces,
such as Justicar Armor (29066 to 29070), showed "Source not recorded"
(ticket 688). `scripts/generate_tier_tokens.py` now writes those sets'
pieces to `tank-healer-tokens.json` with the same AtlasLoot matcher, where it
used to skip them; every one of the 108 matches exactly one token, and no
new token id appears. `pnpm atlasloot:regen:check` compares that file, and
`pnpm fork-exchange:check` compares the union.

The first build also had 23 Sunmote pairs, not 28: it dropped the five
Kil'jaeden helm trades that lower the item level (164 to 159), so those
helms showed "Source not recorded". Yrma, the Sunmote vendor, sells all
28 AtlasLoot pairs (Wowhead `tbc/npc=25977`), and ticket 672 put the five
back.

### Effect data: wowsims' own lists, not a copy

Stub-only effects come from `MISSING_ITEM_EFFECTS` and effect records from
db.json `itemEffects`; the fork carries no copy of this repo's
`data/sim-implemented-effects.json`. The lists differ from this repo's Go
scan by three stub-only ids: 12344 Seal of Ascension and 28370 Bangle of
Endless Blessings (rare, so the floor removes them either way) and 33808
The Horseman's Helm (epic, ilvl 110, phase 1), which joins the pool.

## Consequences

- **The gate on the fork's data folder.** `scripts/sync_fork_universes.py
--check` (`pnpm fork-universes:check`) byte-compares the 20 copies
  `docs/fork-provenance/data.md` lists (19 EP-weight files and
  `tier-exchange.json`), and fails on any other JSON file in the folder.
  **It checks `ui/features/upgrades/model/data/*.json` only** (ticket 689).
  The stage brief asked that "a gate fails if any other non-wowsims item
  fact reaches the fork"; the plan (`plan.md:9`, gitignored) narrowed that to
  this folder, where the bundled universes lived and where the sync script
  writes. An item list typed into a `.ts` file, or JSON elsewhere in the tab,
  passes it. Nothing tells such a list from other numbers in code without a
  name or id-shape heuristic, the kind of rule the owner rejected on
  2026-10-17, so the narrow gate stays and review catches the rest.
- **A fork-only upstream update changes the pool directly.** The pool reads
  the fork's own `assets/database/db.json`, so a fork merge that moves
  db.json moves the pool with no sync step.
- **Phase 1 now has a pool.** The old lists started at p2; the rule applies
  to every phase. The "No candidate list" message shows only for an empty
  pool.
- **Saved preset picks.** For presets that declare no phase, the selection
  key changed from `preset::<name>` to `preset:<phase>:<name>`, so a saved
  pick of such a preset is dropped once.
- **Size against the old lists** (44 cells, box unticked): 114 rows of 20
  items leave (94 rare rows, among them ret's 4 rows of 28034 Hourglass of
  the Unraveller, and Thunderfury's 20). The Hourglass is a rare Temporus
  drop in The Black Morass, normal and heroic (db.json). The rare-quality
  floor removes it from ret's lists, whose presets lack it; feral keeps it
  because feral's presets hold it. 4,263 rows of 290 items join, among them
  2,842 crafted epic rows, 588 pre-TBC raid rows, and ret shields,
  one-handers and off-hands.
- **This repo is unchanged.** Its builder, universes, CLI, AtlasLoot and
  Wowhead inputs stay (owner, 2026-10-17: "they can be in tbc gear prio but
  not the upgrades tab repo").

Re-runnable checks:

```bash
pnpm fork-universes:check                     # 20 bundled copies byte-match
python scripts/generate_fork_exchange.py --check
pnpm fork-tests:check                         # the fork's whole unit suite, pool_source.test.ts among them; part of pnpm verify
cd vendor/tbc-new-fork && npx vitest run ui/features/upgrades/model/pool_source.test.ts
```

`pool_source.test.ts` builds all 44 cells from the fork's db.json and checks
each size against `model/pool_source.cells.fixture.json` (36,945 rows
unticked, 38,897 ticked, 858 BiS rows). The comparison with the old lists
comes from the stage script named in that fixture's `_comment`, which lives
in a gitignored folder.
