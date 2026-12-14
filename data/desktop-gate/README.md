# Desktop gate goldens

`golden-<spec>-p<phase>-cap<N>.json` is the recorded ranking output of one run
of the upgrades tab on the desktop (HTTP) transport, one file per gated spec.
The run passed checks (a)-(f); the file does not say its ranking is right (see
"Known defects of a golden" below). Check (h) of `scripts/check_desktop_tab.py`
compares each spec's run against its file. `pool-cells.json` holds each gated
spec's pool sizes, from which `GATED` derives its eligible counts
(`scripts/check_desktop_tab.py`, the comment above `GATED`).

## Which runs are gated: four specs at phase 4, cap 40

`pnpm desktop-gate:check` runs every spec in the table, one after the other, on
one build and one server; `--spec <id>` runs one. The spec ids are the fork's
(`model/engine/types.ts` `SpecId`). Each spec's page, start preset and pinned
counts, and how each count was derived or measured, are in `GATED` in
`scripts/check_desktop_tab.py` and the comments above its entries. `pnpm
desktop-gate:unit:check` fails when a gated spec lacks a golden, a golden on
disk belongs to no gated spec, or a golden's spec, phase, cap or row count
differs from its `GATED` entry.

| Spec id | Wall time of one run |
| ------- | -------------------- |
| ret     | 18 s                 |
| mage    | 15 s                 |
| rogue   | 33 s                 |
| enh     | 24 s                 |

The wall times are the gate's own per-spec lines (harness start to verdict) on
2026-11-06, fork `b603564ee`, 20 cores. The whole command, build included, took
90-91 s. Those runs were in an agent's sandbox. Then, the harness failed with
`cdp timeout` there unless `PLAYWRIGHT_BROWSERS_PATH` pointed at a pwshim
folder holding the headless shell. Since ticket 901 the harness launches the
headless shell itself, so leave `PLAYWRIGHT_BROWSERS_PATH` unset: the pwshim
has no `chromium_headless_shell-*` folder, so with the variable set the
harness finds no browser.

- **Why these specs.** Ret was the only gated spec until ticket 800. Mage is the
  caster: spell hit cap, and its start preset wears a staff, so the tab holds
  out off-hand items and one-handers for a caster (ticket 700). Rogue is a
  physical melee spec that dual-wields, on a page with no phase tabs.
  Enhancement is the hybrid: a spec whose weights value both spell damage and
  physical stats, and it dual-wields. The tab reads the weights set on the
  page; the enhancement page's default (`P3_EP_PRESET` in wowsims
  `ui/specs/shaman/enhancement/presets.ts`) has spell damage 0.48, nature
  damage 0.35 and intellect 0.1 beside attack power 1.0.
  Ret also values spell damage, but wears a two-hander. Ticket 800 has the
  evidence.
- **The rule.** A live run starts from the gear preset of the phase *before*
  the phase it ranks (owner rule, ticket 560 brief). Starting from the ranked
  phase's own best-in-slot gear would leave almost nothing to upgrade. The
  new specs use the presets the 2026-11-03 phase-4 pass chose by this rule
  (`docs/live-runs/2026-11-03-p45-dps-pass.md`).
- **Why phase 4, not phase 5.** Until ticket 560 the gate ranked phase 5 with
  no preset (`golden-ret-p5-cap40.json`). Retribution has no phase-4 preset
  (`vendor/tbc-new-fork/ui/specs/paladin/retribution/presets.ts`: `P1`, `P2`,
  `P3`, `Bulwark`, `Pre-raid`), so phase 5 has no previous-phase start gear.
  The gate moved to phase 4, whose previous phase has `P3` (session ruling
  Q-560-desktop-phase). The phase-5 golden was removed; phase 5 is not gated.
- **Earlier values of ret's pins.** Before ticket 505 ret's eligible count
  and pool cap were both 917, the entry count of the bundled ret-p4 universe
  file, which no longer exists. Ret's pool sizes (include, exclude) were 1178
  and 1121 until the 2026-10-25 wowsims catch-up to `cec2a7b68` changed the
  Hallow's End items in db.json. Ret's capped row count at 40 was 39 (one
  worn item inside the first 40, measured 2026-10-07, ticket 560 stage
  `desktop-gate.md`) until the ret-p4 pool grew from 523 to 838: ten new
  candidates entered the first 40 by EP and pushed out nine old candidates
  and that worn item. The count was then measured on the desktop binary on
  2026-10-15 (fork `2d168e74f`, readback
  `.scratch/stage-gate/tab-item-lists/readback-ret-p4-cap40.json`,
  gitignored), on 2026-10-16 after the pool grew to 917 (fork `8cd8d1c80`,
  readback `.scratch/stage-gate/tab-blocking-finish/readback-ret-p4-cap40.json`,
  gitignored) and on 2026-10-18 on the run-time pool (fork `f06772929`,
  `eligibleCount` 1121), with no change. In the 2026-10-18 run's first 40,
  Kiss of the Spider (22954, a Naxxramas epic with a wowsims effect record)
  replaced Boots of Natural Grace (30041, still in the pool); every other row
  and `baselineDps` kept its value.
- **Where the run's values are explained.** The phase-4 golden's rows and
  `baselineDps`, against the old phase-5 golden, are explained in the commit
  that writes the golden and in the ticket-560 stage's `desktop-gate.md`. For
  the mage, rogue and enhancement goldens, the latest commit that changes
  each one (`git log -1 -- data/desktop-gate/golden-<spec>-p4-cap40.json`)
  says why its values moved.

## What check (h) compares

**Three fields are compared, exactly, with no tolerance:** `rows` (including
order), `aboveCutoffItems` (including order) and `baselineDps`. Everything else
in the file is provenance and is ignored by the comparison — the check is a
whitelist in code, so a field not named here is ignored whether or not this list
mentions it. Exact equality is safe because the per-candidate loop is
deterministic on one machine at fixed seeds; two cap-150 runs agreed on all 134
rows when the gate was written.

**A red gate is a finding, not a prompt to regenerate.** It means the tab's
output changed. Find out why before you touch this file.

**Without a golden the gate exits 2** ("could not run") and names the missing
path. It never passes silently and never writes one on its own. `--full` skips
(h) — an uncapped golden would cost a full-pool run per regeneration.

**`forkCommit` and `cpuCount` are recorded so a mismatch is explainable.** The
native server splits each sim over `runtime.NumCPU()`, so a different core count
moves results in the last digits; the tab's renderer rounds displayed DPS to 0.1
(`formatDps` in `vendor/tbc-new-fork/ui/features/upgrades/utils/format.ts`), so the golden is portable across machines except at a
rounding boundary. A mismatch right after a re-pin or on a different machine
should be checked against these two fields first.

The gate is never run by CI, by `pnpm verify`, or by either git hook — its only
entry point is `pnpm desktop-gate:check`. A mismatch can only surface on a
developer's own machine, on demand, with the diagnostic in front of them.

## Known defects of a golden

A golden records what the tab output, defects included. A spec not listed
here has no known defect recorded.

- **`enh`:** the golden records fork `b71e25086`'s order (re-recorded by
  the owner on 2026-11-07). That order counts weapon damage (ticket 821) and
  charges a two-hander the worn off hand (ticket 820), so the golden's top
  rows are Empty Mug of Direbrew, Berserker's Call and Madness of the
  Betrayer. Cap 40 still leaves out most of the page's real upgrades:
  measured from the order alone, its first 40 hold 4 of the page's 14 real
  upgrades and 29 weapons that lose DPS (ticket 821's comment of 2026-11-07).
  The golden before it, at fork `b603564ee`, held 40 losing main-hand
  weapons and no upgrade.

Since fork `b71e25086` a worn item takes no cap place, so every gated spec
shows 40 rows at cap 40 (measured on the owner's run of 2026-11-07). Before
it, the mage and rogue goldens held 38 and 33 rows, and the enh run at fork
`6cc79f742` showed 39, because the worn Bloodlust Brooch sat at place 29.

## Recording a run

Paste each spec's `(h)` line, which names its golden, and the command's final
`desktop-gate:` line, which gives each spec's verdict: five lines when four
specs are gated. They go in the stage's `desktop-gate.md` when the work has a stage, and
in the commit body when it has none.

A green run of every gated spec at the default phase and cap (no `--spec`,
`--full`, `--update-golden`, `--accept-last`, `--no-build` or
`--serve-args`) on a fork with no uncommitted change, whose commit did not
move during the run, also writes `data/wowsims-fork-desktop.lock.json`: the fork commit it passed at,
a digest of the goldens it passed against, and the CPU count. Commit it with
the re-pin, as the layout lock is. After a red run the gate prints that
commit and whether its pass used today's goldens, so a red run at a new pin
tells you whether the old pin passed on the same goldens without rebuilding
it.

## Regenerating a golden

**Regenerating is a deliberate act.** It is legitimate only when a change is
*meant* to alter that spec's output — a fork re-pin, a pool rule change, an
intended ranking change. For each such spec:

1. Read the diff the red run printed under each failing `(h)` line, then
   run `pnpm desktop-gate:check --accept-last --spec <id>`, where `<id>` is
   the spec id in the table above. It writes the golden from that run's
   saved readback (`.scratch/desktop-gate/last-run-<id>.json`) after
   checking (a)-(f) again, and refuses when the run was not built, used
   `--serve-args`, was at another fork commit, phase or cap, ran on a fork
   with uncommitted changes, or failed the byte check. When it refuses for one of those reasons, run
   `pnpm desktop-gate:check --spec <id> --update-golden`, which runs the
   spec again and writes from that run.

   If it refuses to write because check (e) fails on a count the change is
   meant to move, update that spec's `GATED` entry and the comment above it
   in `scripts/check_desktop_tab.py`, then run step 1 again. Derive
   `expected_eligible` and `pool_cap` from `pool-cells.json` as the comment
   above `GATED` says; never copy them from the run, which would test the
   code against itself. `capped_rows` is measured on the desktop binary: the
   refused run's (e) line prints its `rowCount`. Explain in the comment why
   each count moved.
2. Re-run the whole command, `pnpm desktop-gate:check`, and check that every
   spec passes.
3. Commit the new golden, and the `GATED` change if step 1 needed one. Put
   the reason the output changed in the commit body, and record the green
   run's lines from step 2 as "Recording a run" says.

The write is gated on checks (a)-(f) passing ((g) removed), which stops a
*broken* run (timeout, panic, wrong worker, wrong row count) from becoming a
golden. It does **not** stop a ranking regression: that preserves shape and
passes (a)-(f). The
only thing standing between a regression and a committed golden is you reading
the printed diff.
