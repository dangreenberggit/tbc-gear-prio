/**
 * Set potential on the frozen Upgrades-tab recordings (ticket 502).
 *
 * fork-set-net checks the credit rule on a controlled additive sim. This suite
 * checks the shipped fork `set-potential.ts` against every row of the six real sim
 * recordings in `fixtures/tab-recordings/`, so a wrong figure on a row no
 * render captured, or one below the popover's 0.1 DPS resolution, still fails.
 * Each row's credit is checked against `referenceBonusGear`, written from plan
 * 511-512-set-credit's rule for one row, not from `set-potential.ts`.
 *
 * The recordings are frozen test data: nothing automatic re-records them, and
 * the tab's page checks no longer read them (stage tab-checks-without-sims).
 * `fixtures/tab-recordings/README.md` says how to update them when a rule
 * changes on purpose. `TAB_FIXTURE_DIR` points the suite at another folder
 * with the same file names, such as uncommitted stage recordings. Skips when
 * the fork clone is absent (`vendor/` is gitignored), like the other
 * fork-gated suites.
 */

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { forkPresent, importForkUpgrades } from "./fork-engine-harness.js";

const fixtureDir =
  process.env.TAB_FIXTURE_DIR ??
  join(dirname(fileURLToPath(import.meta.url)), "fixtures/tab-recordings");

type Break = {
  setId: number;
  setName: string;
  threshold: number;
  dps?: number;
};
type Future = {
  threshold: number;
  piecesNeeded: number;
  breaks?: Break[];
  sameGearDps?: number;
  sameGearSe?: number;
  belowNoise?: true;
  bonusGearDps?: number;
  partnerUnmeasured?: string;
};
type SetContext = {
  setId: number;
  setName: string;
  piecesWornBefore: number;
  piecesAfterSwap: number;
  crossesThreshold: boolean;
  singleDeltaDps?: number;
  singleBreaks?: Break[];
  futureBonuses?: Future[];
};
type Row = {
  itemId: number;
  name: string;
  deltaDps: number;
  seMethod: string;
  bisTags: string[];
  owned?: boolean;
  setContext?: SetContext;
};
type Cutoff = { absDps: number };
type Ranking = {
  cutoff: Cutoff;
  baseline: { dps: number };
  items: Row[];
};

type ViewMod = {
  applyView: (
    r: Ranking,
    v: {
      withSetPotential?: boolean;
    }
  ) => { rows: Row[]; shortlist: Row[] };
  rankableSetPotential: (
    item: { setContext?: SetContext },
    cutoff: Cutoff
  ) => number;
};

function load(name: string): Ranking {
  const file = JSON.parse(
    readFileSync(join(fixtureDir, `${name}.json`), "utf8")
  ) as { ranking: Ranking };
  return file.ranking;
}

/**
 * The bonus-gear rule for one row (ticket 511), from the plan's statement: a
 * future is eligible when its same-gear value clears the noise check,
 * B' > max(floor, 2·se). The row is unmeasured, and credited 0, exactly when
 * a future lacks its same-gear value and is not within the noise, or an
 * eligible future lacks its bonus gear's sim or its partner choice. Otherwise
 * walk the eligible futures in count order with c = bonusGearDps − d_r; the
 * credited bonus is a future whose c is strictly greater than the best so far, which
 * starts at 0, and the credit is the best c.
 */
function referenceBonusGear(
  ctx: SetContext | undefined,
  floor: number
): { credit: number; creditedThreshold: number; creditedTotal: number } {
  const none = { credit: 0, creditedThreshold: 0, creditedTotal: 0 };
  if (!ctx) return none;
  const futures = [...(ctx.futureBonuses ?? [])].sort(
    (a, b) => a.threshold - b.threshold
  );
  const eligible = (f: Future) =>
    !f.belowNoise &&
    f.sameGearDps !== undefined &&
    f.sameGearDps > Math.max(floor, 2 * (f.sameGearSe ?? 0));
  const unmeasured = futures.some(
    (f) =>
      (f.sameGearDps === undefined && !f.belowNoise) ||
      (eligible(f) &&
        (f.bonusGearDps === undefined || f.partnerUnmeasured !== undefined))
  );
  if (unmeasured || ctx.singleDeltaDps === undefined) return none;
  let best = none;
  for (const f of futures.filter(eligible)) {
    const c = f.bonusGearDps! - ctx.singleDeltaDps;
    if (c > best.credit)
      best = {
        credit: c,
        creditedThreshold: f.threshold,
        creditedTotal: f.bonusGearDps!,
      };
  }
  return best;
}

// ON top 16 of the tab's view, printed at 4 decimals. Each row's credit is the
// one check 1 compares with `referenceBonusGear`, so this list pins the order
// and sums that check already holds row by row. No ret row gets Set
// potential (no ret bonus clears its same-gear check and the screen drops
// Justicar), so ret's figures are its rows' deltaDps. Shadowmaster's Boots
// and Bindings of Lightning Reflexes are outside ret's paired-replicate top 8
// (PAIRED_REPLICATE_TOP_N), where two arena weapons sit, so they show their
// single-sim figure.
const PINNED_ON_TOP16: Record<string, Array<[string, number]>> = {
  "feral-p3-nordrassil4": [
    ["Thunderheart Gauntlets", 167.2134],
    ["Thunderheart Chestguard", 167.2134],
    ["Thunderheart Leggings", 167.2134],
    ["Thunderheart Pauldrons", 167.2134],
    ["Thunderheart Cover", 89.7068],
    ["Vengeful Gladiator's Staff", 45.5645],
    ["Everbloom Idol", 39.3513],
    ["Breastplate of Malorne", 22.0466],
    ["Gauntlets of Malorne", 22.0466],
    ["Mantle of Malorne", 17.8066],
    ["Band of the Eternal Champion", 17.4232],
    ["Empty Mug of Direbrew", 16.6113],
    ["Idol of the White Stag", 15.4655],
    ["Shadowmaster's Boots", 14.6446],
    ["Vindicator's Dragonhide Bracers", 13.9207],
    ["Band of Eternity", 8.6648],
  ],
  "ret-p3-p2": [
    ["Torch of the Damned", 44.3925],
    ["Cataclysm's Edge", 26.44],
    ["Empty Mug of Direbrew", 20.5619],
    ["Cursed Vision of Sargeras", 20.2975],
    ["Bulwark of the Ancient Kings", 16.1735],
    ["Shadowmaster's Boots", 13.5214],
    ["Bindings of Lightning Reflexes", 11.4423],
    ["Band of Devastation", 10.9385],
    ["Unstoppable Aggressor's Ring", 10.2146],
    ["Vengeful Gladiator's Bonegrinder", 10.0227],
    ["Vengeful Gladiator's Greatsword", 10.0227],
    ["Bulwark of Kings", 9.1302],
    ["Vengeful Gladiator's Decapitator", 8.7474],
    ["Dreadboots of the Legion", 8.554],
    ["Swiftstrike Bracers", 8.5089],
    ["Leggings of Divine Retribution", 8.2749],
  ],
};

const FIXTURES = [
  "feral-p3-nordrassil4",
  "feral-p3-p2bis",
  "feral-p3-th-hands-legs",
  "feral-p2-malorne4",
  "ret-p3-p2",
  "feral-p5-th4pc",
];

describe.skipIf(!forkPresent)("set potential on tab fixtures (502)", () => {
  for (const name of FIXTURES) {
    it(name, async () => {
      const view = {
        ...(await importForkUpgrades<ViewMod>("engine/view.ts")),
        ...(await importForkUpgrades<ViewMod>("engine/set-potential.ts")),
      };
      const ranking = load(name);
      // A same-gear value is one sim minus another, so its check floor is the
      // item bar (ticket 623).
      const floor = ranking.cutoff.absDps;

      for (const row of ranking.items) {
        const where = `${name} row ${row.itemId} ${row.name}`;
        // 1. the shipped credit equals the bonus-gear rule's reference walk
        const ref = referenceBonusGear(row.setContext, floor);
        const credit = view.rankableSetPotential(row, ranking.cutoff);
        expect(Math.abs(credit - ref.credit), `${where} credit`).toBeLessThan(
          1e-9
        );
        // 2. a credited row that replication did not rewrite shows the sim
        // of its credited gear
        if (
          ref.creditedThreshold !== 0 &&
          row.seMethod !== "paired-replicate"
        ) {
          expect(
            Math.abs(row.deltaDps + credit - ref.creditedTotal),
            `${where} credited gear`
          ).toBeLessThanOrEqual(1e-6);
        }
      }

      // 3. the tab's ON order, and OFF sorted by deltaDps alone
      const pinned = PINNED_ON_TOP16[name];
      if (pinned) {
        const on = view.applyView(ranking, {
          withSetPotential: true,
        });
        const got = on.shortlist
          .slice(0, 16)
          .map(
            (r) =>
              [
                r.name,
                r.deltaDps + view.rankableSetPotential(r, ranking.cutoff),
              ] as const
          );
        expect(got.map((g) => g[0])).toEqual(pinned.map((p) => p[0]));
        got.forEach((g, i) =>
          expect(
            Math.abs(g[1] - pinned[i]![1]),
            `${name} ON ${g[0]}`
          ).toBeLessThanOrEqual(0.005)
        );
      }
      const off = view.applyView(ranking, {
        withSetPotential: false,
      });
      const byDelta = [...ranking.items].sort(
        (a, b) =>
          b.deltaDps - a.deltaDps ||
          b.bisTags.length - a.bisTags.length ||
          a.itemId - b.itemId
      );
      expect(off.rows.map((r) => r.itemId)).toEqual(
        byDelta.map((r) => r.itemId)
      );
    });
  }
});

type FixtureFile = {
  spec: string;
  gear: { items: Array<{ id?: number }> };
  ranking: {
    brokenSetValues?: Break[];
    items: Array<
      Row & {
        slot: string;
        slotChoice?: string;
        removedItems?: Array<{ itemId: number; slot: string }>;
        setBonusNote?: string;
        simmed?: false;
      }
    >;
  };
};
type SwapBreaksMod = {
  ownSwapBreaks: (
    row: Record<string, unknown>,
    brokenSetValues: Break[] | undefined,
    wornItemIds: readonly number[] | undefined,
    spec: string
  ) => Break[];
};
type SlotsMod = { SIM_ORDER: readonly string[] };

/** (set name, count) for each "breaks N-piece {set} (below M)" in a note. */
function noteBreaks(note: string | undefined): Array<[string, number]> {
  if (note === undefined) return [];
  return note.split("; ").map((part) => {
    const m = /^breaks \d+-piece (.+) \(below (\d+)\)$/.exec(part);
    expect(m, `note part "${part}"`).not.toBeNull();
    return [m![1]!, Number(m![2])];
  });
}

const byNameThenCount = (a: [string, number], b: [string, number]) =>
  a[0].localeCompare(b[0]) || a[1] - b[1];

describe.skipIf(!forkPresent)("own-swap breaks on tab fixtures (536)", () => {
  it("536-X: the render-time rule reproduces the engine's breaks on every fixture row", async () => {
    const { ownSwapBreaks } = await importForkUpgrades<SwapBreaksMod>(
      "engine/set-potential.ts"
    );
    const { SIM_ORDER } = await importForkUpgrades<SlotsMod>("engine/slots.ts");

    for (const name of FIXTURES) {
      const file = JSON.parse(
        readFileSync(join(fixtureDir, `${name}.json`), "utf8")
      ) as FixtureFile;
      const { ranking, spec } = file;
      const wornItemIds = SIM_ORDER.map((_, i) => file.gear.items[i]?.id ?? 0);
      let setRows = 0;
      let nonSetBreakRows = 0;

      for (const row of ranking.items) {
        const where = `${name} row ${row.itemId} ${row.name}`;
        if (row.setContext) {
          const got = ownSwapBreaks(
            { ...row, setContext: undefined },
            ranking.brokenSetValues,
            wornItemIds,
            spec
          );
          const want = row.setContext.singleBreaks ?? [];
          expect(got, `${where} singleBreaks`).toEqual(want);
          if (want.length > 0) setRows += 1;
          continue;
        }
        const got = ownSwapBreaks(
          row,
          ranking.brokenSetValues,
          wornItemIds,
          spec
        );
        if (row.owned) {
          expect(got, `${where} owned`).toEqual([]);
          continue;
        }
        const gotPairs = got
          .map((b): [string, number] => [b.setName, b.threshold])
          .sort(byNameThenCount);
        const notePairs = noteBreaks(row.setBonusNote).sort(byNameThenCount);
        expect(gotPairs, `${where} setBonusNote`).toEqual(notePairs);
        if (got.length > 0) nonSetBreakRows += 1;
      }

      if (spec === "feral") {
        expect(setRows, `${name} set rows compared`).toBeGreaterThan(0);
        expect(nonSetBreakRows, `${name} non-set break rows`).toBeGreaterThan(
          0
        );
      }

      if (name === "feral-p2-malorne4") {
        const row = ranking.items.find((r) => r.itemId === 29995)!;
        expect(
          ownSwapBreaks(row, ranking.brokenSetValues, wornItemIds, spec)
        ).toEqual([
          {
            setId: 640,
            setName: "Malorne Harness",
            threshold: 4,
            dps: 22.55810341759934,
          },
        ]);
      }
    }
  });
});
